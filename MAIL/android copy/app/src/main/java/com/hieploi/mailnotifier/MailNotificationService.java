package com.hieploi.mailnotifier;

import android.app.AlarmManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.SharedPreferences;
import android.net.ConnectivityManager;
import android.net.LinkAddress;
import android.net.LinkProperties;
import android.net.Network;
import android.net.wifi.WifiManager;
import android.os.Binder;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.PowerManager;
import android.util.Log;

import org.json.JSONObject;

import java.io.IOException;
import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;

import okhttp3.Call;
import okhttp3.Callback;
import okhttp3.OkHttpClient;
import okhttp3.Request;
import okhttp3.Response;
import okhttp3.WebSocket;
import okhttp3.WebSocketListener;

public class MailNotificationService extends Service {
    private static final String TAG = "HiepLoiService";
    public static final int UDP_PORT = 45454;
    public static final int DEFAULT_HTTP_PORT = 8765;
    public static final String PREF_NAME = "hieploi_prefs";
    public static final String KEY_LAST_IP = "last_server_ip";
    public static final String KEY_LAST_STATUS = "last_status";
    public static final String KEY_LAST_CONNECTED = "last_is_connected";

    public static final String ACTION_CONNECTION_CHANGED = "com.hieploi.mailnotifier.CONNECTION_CHANGED";
    public static final String ACTION_NEW_MAIL = "com.hieploi.mailnotifier.NEW_MAIL";
    public static final String ACTION_REQUEST_STATUS = "com.hieploi.mailnotifier.REQUEST_STATUS";

    public static final String EXTRA_STATUS = "status";
    public static final String EXTRA_SERVER_IP = "server_ip";
    public static final String EXTRA_IS_CONNECTED = "is_connected";
    public static final String EXTRA_MAIL_JSON = "mail_json";

    private final IBinder binder = new LocalBinder();
    private boolean isRunning = false;
    private String currentStatus = "Chưa kết nối máy tính";
    private String currentServerIp = null;
    private boolean isConnected = false;

    private DatagramSocket udpSocket = null;
    private WifiManager.MulticastLock multicastLock = null;
    private WifiManager.WifiLock wifiLock = null;
    private PowerManager.WakeLock wakeLock = null;

    private Thread udpListenerThread = null;
    private Thread autoScannerThread = null;

    private OkHttpClient okHttpClient;
    private OkHttpClient fastScanClient;
    private WebSocket activeWebSocket = null;
    private Handler mainHandler;
    private final AtomicBoolean isScanningSubnet = new AtomicBoolean(false);
    private final ScheduledExecutorService reconnectScheduler = Executors.newSingleThreadScheduledExecutor();

    public class LocalBinder extends Binder {
        public MailNotificationService getService() {
            return MailNotificationService.this;
        }
    }

    private final BroadcastReceiver commandReceiver = new BroadcastReceiver() {
        @Override
        public void onReceive(Context context, Intent intent) {
            if (intent == null) return;
            String action = intent.getAction();
            if (ACTION_REQUEST_STATUS.equals(action)) {
                broadcastCurrentStatus();
            }
        }
    };

    @Override
    public void onCreate() {
        super.onCreate();
        mainHandler = new Handler(Looper.getMainLooper());
        NotificationHelper.createNotificationChannel(this);

        // Giữ Partial WakeLock và WifiLock để kết nối ngầm 24/7 ổn định khi tắt màn hình
        try {
            PowerManager pm = (PowerManager) getSystemService(Context.POWER_SERVICE);
            if (pm != null) {
                wakeLock = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "HiepLoi:ServiceWakeLock");
                wakeLock.setReferenceCounted(false);
                wakeLock.acquire();
            }

            WifiManager wm = (WifiManager) getApplicationContext().getSystemService(Context.WIFI_SERVICE);
            if (wm != null) {
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                    wifiLock = wm.createWifiLock(WifiManager.WIFI_MODE_FULL_LOW_LATENCY, "HiepLoi:ServiceWifiLock");
                } else {
                    wifiLock = wm.createWifiLock(WifiManager.WIFI_MODE_FULL_HIGH_PERF, "HiepLoi:ServiceWifiLock");
                }
                wifiLock.setReferenceCounted(false);
                wifiLock.acquire();
            }
        } catch (Exception e) {
            Log.w(TAG, "Lỗi tạo Lock: " + e.getMessage());
        }

        okHttpClient = new OkHttpClient.Builder()
                .pingInterval(10, TimeUnit.SECONDS)
                .retryOnConnectionFailure(true)
                .build();

        fastScanClient = new OkHttpClient.Builder()
                .connectTimeout(350, TimeUnit.MILLISECONDS)
                .readTimeout(350, TimeUnit.MILLISECONDS)
                .build();

        // Đọc IP lưu từ lần trước
        SharedPreferences prefs = getSharedPreferences(PREF_NAME, MODE_PRIVATE);
        currentServerIp = prefs.getString(KEY_LAST_IP, null);

        // Đăng ký nhận lệnh hỏi trạng thái từ giao diện
        IntentFilter filter = new IntentFilter();
        filter.addAction(ACTION_REQUEST_STATUS);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            registerReceiver(commandReceiver, filter, Context.RECEIVER_NOT_EXPORTED);
        } else {
            registerReceiver(commandReceiver, filter);
        }
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        if (!isRunning) {
            isRunning = true;
            // Khởi động foreground với thông báo im lặng duy nhất
            startForeground(NotificationHelper.FOREGROUND_SERVICE_ID,
                    NotificationHelper.buildForegroundNotification(this, currentStatus));
            startUdpBeaconListener();
            startPeriodicLanScan();

            // Tự động thử kết nối ngay với IP đã lưu trước đó nếu có
            if (currentServerIp != null && !currentServerIp.isEmpty() && !isConnected) {
                connectToWebSocket(currentServerIp, DEFAULT_HTTP_PORT);
            }
        }

        if (intent != null) {
            if (intent.hasExtra("connect_ip")) {
                String manualIp = intent.getStringExtra("connect_ip");
                if (manualIp != null && !manualIp.trim().isEmpty()) {
                    connectToWebSocket(manualIp.trim(), DEFAULT_HTTP_PORT);
                }
            } else if (intent.getBooleanExtra("trigger_scan", false)) {
                scanLocalSubnetNow();
            }
        }

        return START_STICKY;
    }

    private void updateStatus(String status, boolean connected) {
        currentStatus = status;
        isConnected = connected;

        // Lưu trạng thái vào SharedPreferences
        try {
            getSharedPreferences(PREF_NAME, MODE_PRIVATE).edit()
                    .putString(KEY_LAST_STATUS, currentStatus)
                    .putString(KEY_LAST_IP, currentServerIp)
                    .putBoolean(KEY_LAST_CONNECTED, isConnected)
                    .apply();
        } catch (Exception ignored) {}

        // Cập nhật thông báo foreground im lặng
        try {
            android.app.NotificationManager nm = (android.app.NotificationManager) getSystemService(Context.NOTIFICATION_SERVICE);
            if (nm != null) {
                nm.notify(NotificationHelper.FOREGROUND_SERVICE_ID,
                        NotificationHelper.buildForegroundNotification(this, currentStatus));
            }
        } catch (Exception ignored) {}

        broadcastCurrentStatus();
    }

    private void broadcastCurrentStatus() {
        Intent intent = new Intent(ACTION_CONNECTION_CHANGED);
        intent.setPackage(getPackageName());
        intent.putExtra(EXTRA_STATUS, currentStatus);
        intent.putExtra(EXTRA_SERVER_IP, currentServerIp);
        intent.putExtra(EXTRA_IS_CONNECTED, isConnected);
        sendBroadcast(intent);
    }

    public void scanLocalSubnetNow() {
        if (isConnected) return;
        if (!isScanningSubnet.compareAndSet(false, true)) return;

        ExecutorService scanPool = Executors.newFixedThreadPool(32);
        String myIp = getDeviceWifiIp();
        if (myIp == null || !myIp.contains(".")) {
            isScanningSubnet.set(false);
            return;
        }

        String subnet = myIp.substring(0, myIp.lastIndexOf('.') + 1);

        for (int i = 1; i < 255; i++) {
            final String targetIp = subnet + i;
            scanPool.submit(() -> {
                if (isConnected) return;
                String testUrl = "http://" + targetIp + ":" + DEFAULT_HTTP_PORT + "/api/status";
                Request req = new Request.Builder().url(testUrl).build();
                try (Response res = fastScanClient.newCall(req).execute()) {
                    if (res.isSuccessful() && res.body() != null) {
                        String body = res.body().string();
                        if (body.contains("hieploi") || body.contains("total_emails")) {
                            Log.i(TAG, "Đã quét thấy server PC: " + targetIp);
                            connectToWebSocket(targetIp, DEFAULT_HTTP_PORT);
                        }
                    }
                } catch (Exception ignored) {}
            });
        }

        scanPool.shutdown();
        new Thread(() -> {
            try {
                scanPool.awaitTermination(6, TimeUnit.SECONDS);
            } catch (InterruptedException ignored) {}
            isScanningSubnet.set(false);
        }).start();
    }

    private void startPeriodicLanScan() {
        autoScannerThread = new Thread(() -> {
            while (isRunning) {
                if (!isConnected) {
                    if (currentServerIp != null && !currentServerIp.isEmpty()) {
                        // Thử kết nối IP cũ trước
                        connectToWebSocket(currentServerIp, DEFAULT_HTTP_PORT);
                    } else {
                        scanLocalSubnetNow();
                    }
                }
                try {
                    Thread.sleep(10000);
                } catch (InterruptedException e) {
                    break;
                }
            }
        }, "Periodic_Lan_Scan");
        autoScannerThread.start();
    }

    private void startUdpBeaconListener() {
        if (udpListenerThread != null && udpListenerThread.isAlive()) return;

        udpListenerThread = new Thread(() -> {
            try {
                WifiManager wifi = (WifiManager) getApplicationContext().getSystemService(Context.WIFI_SERVICE);
                if (wifi != null) {
                    multicastLock = wifi.createMulticastLock("HiepLoiUdpLock");
                    multicastLock.setReferenceCounted(false);
                    multicastLock.acquire();
                }

                udpSocket = new DatagramSocket(null);
                udpSocket.setReuseAddress(true);
                udpSocket.setBroadcast(true);
                udpSocket.bind(new InetSocketAddress(UDP_PORT));

                byte[] buffer = new byte[2048];
                while (isRunning) {
                    DatagramPacket packet = new DatagramPacket(buffer, buffer.length);
                    udpSocket.receive(packet);

                    String message = new String(packet.getData(), 0, packet.getLength(), "UTF-8");
                    try {
                        JSONObject json = new JSONObject(message);
                        if ("HIEPLOI_MAIL_SYNC".equals(json.optString("app"))) {
                            String discoveredIp = json.optString("server_ip");
                            int port = json.optInt("port", DEFAULT_HTTP_PORT);

                            if (!isConnected || !discoveredIp.equals(currentServerIp)) {
                                connectToWebSocket(discoveredIp, port);
                            }
                        }
                    } catch (Exception ignored) {}
                }
            } catch (Exception ignored) {
            } finally {
                if (multicastLock != null && multicastLock.isHeld()) {
                    multicastLock.release();
                }
                if (udpSocket != null && !udpSocket.isClosed()) {
                    udpSocket.close();
                }
            }
        }, "UDP_Beacon_Listener");

        udpListenerThread.start();
    }

    public synchronized void connectToWebSocket(String ip, int port) {
        if (isConnected && activeWebSocket != null && ip.equals(currentServerIp)) {
            return;
        }

        if (activeWebSocket != null) {
            try {
                activeWebSocket.close(1000, "Reconnecting");
            } catch (Exception ignored) {}
            activeWebSocket = null;
        }

        currentServerIp = ip;
        updateStatus("Đang kết nối tới " + ip + "...", false);

        String wsUrl = "ws://" + ip + ":" + port + "/ws";
        Request request = new Request.Builder().url(wsUrl).build();

        activeWebSocket = okHttpClient.newWebSocket(request, new WebSocketListener() {
            @Override
            public void onOpen(WebSocket webSocket, Response response) {
                Log.i(TAG, "WebSocket kết nối thành công: " + wsUrl);

                getSharedPreferences(PREF_NAME, MODE_PRIVATE)
                        .edit()
                        .putString(KEY_LAST_IP, currentServerIp)
                        .apply();

                updateStatus("Đã kết nối PC (" + currentServerIp + ")", true);
            }

            @Override
            public void onMessage(WebSocket webSocket, String text) {
                Log.d(TAG, "WebSocket message nhận được: " + text);
                try {
                    JSONObject json = new JSONObject(text);
                    String event = json.optString("event");

                    if ("NEW_MAIL".equals(event)) {
                        JSONObject mail = json.optJSONObject("mail");
                        if (mail != null) {
                            String sender = mail.optString("sender_name", mail.optString("sender_email", "HiepLoi"));
                            String subject = mail.optString("subject", "(Không có tiêu đề)");
                            String snippet = mail.optString("snippet", "");
                            int uid = mail.optInt("uid", (int) System.currentTimeMillis());

                            // 1. Luôn phát thông báo chuông và rung ưu tiên tối đa
                            NotificationHelper.showNewMailNotification(
                                    getApplicationContext(),
                                    uid,
                                    sender,
                                    subject,
                                    snippet
                            );

                            // 2. Bắn Broadcast để MainActivity (nếu đang mở) cập nhật ngay
                            Intent mailIntent = new Intent(ACTION_NEW_MAIL);
                            mailIntent.setPackage(getPackageName());
                            mailIntent.putExtra(EXTRA_MAIL_JSON, mail.toString());
                            sendBroadcast(mailIntent);
                        }
                    }
                } catch (Exception e) {
                    Log.e(TAG, "Lỗi xử lý message: " + e.getMessage());
                }
            }

            @Override
            public void onClosed(WebSocket webSocket, int code, String reason) {
                Log.w(TAG, "WebSocket đóng: " + reason);
                activeWebSocket = null;
                updateStatus("Mất kết nối PC. Đang thử lại...", false);
                scheduleReconnect();
            }

            @Override
            public void onFailure(WebSocket webSocket, Throwable t, Response response) {
                Log.w(TAG, "WebSocket lỗi: " + t.getMessage());
                activeWebSocket = null;
                updateStatus("Mất kết nối PC. Đang thử lại...", false);
                scheduleReconnect();
            }
        });
    }

    private void scheduleReconnect() {
        if (currentServerIp != null && !isConnected) {
            reconnectScheduler.schedule(() -> {
                if (!isConnected && currentServerIp != null) {
                    connectToWebSocket(currentServerIp, DEFAULT_HTTP_PORT);
                }
            }, 3, TimeUnit.SECONDS);
        }
    }

    private String getDeviceWifiIp() {
        try {
            ConnectivityManager cm = (ConnectivityManager) getSystemService(Context.CONNECTIVITY_SERVICE);
            if (cm != null) {
                Network activeNetwork = cm.getActiveNetwork();
                if (activeNetwork != null) {
                    LinkProperties lp = cm.getLinkProperties(activeNetwork);
                    if (lp != null) {
                        for (LinkAddress la : lp.getLinkAddresses()) {
                            InetAddress addr = la.getAddress();
                            if (!addr.isLoopbackAddress() && addr.getHostAddress().contains(".")) {
                                return addr.getHostAddress();
                            }
                        }
                    }
                }
            }
        } catch (Exception ignored) {}
        return null;
    }

    @Override
    public void onTaskRemoved(Intent rootIntent) {
        // Khi người dùng vuốt tắt Task UI trên danh sách đa nhiệm:
        // Do Service chạy ở process riêng (:service) với stopWithTask=false,
        // tiến trình dịch vụ vẫn TIẾP TỤC CHẠY 24/7 như Zalo.
        Log.i(TAG, "onTaskRemoved: Giao diện bị vuốt tắt, Dịch vụ ngầm vẫn duy trì kết nối 24/7...");
        if (!isConnected && currentServerIp != null) {
            connectToWebSocket(currentServerIp, DEFAULT_HTTP_PORT);
        }
        super.onTaskRemoved(rootIntent);
    }

    @Override
    public void onDestroy() {
        Log.w(TAG, "Service onDestroy: Hệ thống thu hồi bộ nhớ, kích hoạt hồi sinh qua AlarmManager...");
        try {
            unregisterReceiver(commandReceiver);
        } catch (Exception ignored) {}

        // Đặt lịch hồi sinh dịch vụ phòng trường hợp bị hệ điều hành Android thu hồi
        try {
            Intent restartIntent = new Intent(getApplicationContext(), RestartReceiver.class);
            restartIntent.setAction("com.hieploi.mailnotifier.RESTART_SERVICE");
            PendingIntent pi = PendingIntent.getBroadcast(
                    getApplicationContext(),
                    99,
                    restartIntent,
                    PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M ? PendingIntent.FLAG_IMMUTABLE : 0)
            );
            AlarmManager am = (AlarmManager) getSystemService(Context.ALARM_SERVICE);
            if (am != null) {
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
                    am.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, System.currentTimeMillis() + 1000, pi);
                } else {
                    am.set(AlarmManager.RTC_WAKEUP, System.currentTimeMillis() + 1000, pi);
                }
            }
        } catch (Exception e) {
            Log.e(TAG, "Lỗi đặt lịch restart: " + e.getMessage());
        }

        if (wakeLock != null && wakeLock.isHeld()) {
            wakeLock.release();
        }
        if (wifiLock != null && wifiLock.isHeld()) {
            wifiLock.release();
        }

        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return binder;
    }
}
