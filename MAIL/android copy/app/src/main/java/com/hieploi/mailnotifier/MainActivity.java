package com.hieploi.mailnotifier;

import android.app.Activity;
import android.app.AlertDialog;
import android.app.DownloadManager;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.text.Editable;
import android.text.TextWatcher;
import android.util.Log;
import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;
import android.widget.BaseAdapter;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ListView;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.IOException;
import java.util.ArrayList;
import java.util.List;

import okhttp3.Call;
import okhttp3.Callback;
import okhttp3.OkHttpClient;
import okhttp3.Request;
import okhttp3.Response;

public class MainActivity extends Activity {
    private static final String TAG = "MainActivity";

    // Top bar & Tabs
    private TextView tvBadgeStatus;
    private View tabInboxContent;
    private View tabSyncContent;
    private View tabFoldersContent;

    // Navbar items
    private LinearLayout navTabInbox, navTabSync, navTabFolders;
    private TextView navIconInbox, navLabelInbox;
    private TextView navIconSync, navLabelSync;
    private TextView navIconFolders, navLabelFolders;

    // Inbox components
    private EditText etSearchInbox;
    private Button btnRefreshMails;
    private TextView chipFilterAll, chipFilterUnread, chipFilterAtt;
    private ListView lvEmails;

    // Sync components
    private TextView tvConnectionInfo;
    private Button btnScanLan, btnTestLocalNotify, btnManualConnect;
    private EditText etManualIp;

    private final List<JSONObject> fullEmailList = new ArrayList<>();
    private final List<JSONObject> filteredEmailList = new ArrayList<>();
    private EmailAdapter emailAdapter;
    private final OkHttpClient httpClient = new OkHttpClient();
    private String currentServerIp = null;
    private String currentFilter = "all";
    private String currentSearch = "";

    private static final int[] AVATAR_COLORS = {
            Color.parseColor("#4F46E5"), // Deep Blue
            Color.parseColor("#EF4444"), // Red / Coral
            Color.parseColor("#10B981"), // Green
            Color.parseColor("#8B5CF6"), // Purple
            Color.parseColor("#F97316"), // Orange
            Color.parseColor("#0284C7"), // Cyan Blue
            Color.parseColor("#0D9488"), // Teal
            Color.parseColor("#D97706")  // Amber
    };

    private final BroadcastReceiver mailEventReceiver = new BroadcastReceiver() {
        @Override
        public void onReceive(Context context, Intent intent) {
            if (intent == null) return;
            String action = intent.getAction();
            if (MailNotificationService.ACTION_CONNECTION_CHANGED.equals(action)) {
                String status = intent.getStringExtra(MailNotificationService.EXTRA_STATUS);
                String serverIp = intent.getStringExtra(MailNotificationService.EXTRA_SERVER_IP);
                boolean isConnected = intent.getBooleanExtra(MailNotificationService.EXTRA_IS_CONNECTED, false);
                onConnectionChanged(status, serverIp, isConnected);
            } else if (MailNotificationService.ACTION_NEW_MAIL.equals(action)) {
                String mailJsonStr = intent.getStringExtra(MailNotificationService.EXTRA_MAIL_JSON);
                if (mailJsonStr != null) {
                    try {
                        JSONObject mail = new JSONObject(mailJsonStr);
                        onNewMailReceived(mail);
                    } catch (Exception ignored) {}
                }
            }
        }
    };

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_main);

        initViews();
        setupNavbar();
        setupFiltersAndSearch();
        checkPermissions();
        startService();
    }

    private void initViews() {
        tvBadgeStatus = findViewById(R.id.tv_badge_status);
        tabInboxContent = findViewById(R.id.tab_inbox_content);
        tabSyncContent = findViewById(R.id.tab_sync_content);
        tabFoldersContent = findViewById(R.id.tab_folders_content);

        navTabInbox = findViewById(R.id.nav_tab_inbox);
        navTabSync = findViewById(R.id.nav_tab_sync);
        navTabFolders = findViewById(R.id.nav_tab_folders);
        navIconInbox = findViewById(R.id.nav_icon_inbox);
        navLabelInbox = findViewById(R.id.nav_label_inbox);
        navIconSync = findViewById(R.id.nav_icon_sync);
        navLabelSync = findViewById(R.id.nav_label_sync);
        navIconFolders = findViewById(R.id.nav_icon_folders);
        navLabelFolders = findViewById(R.id.nav_label_folders);

        etSearchInbox = findViewById(R.id.et_search_inbox);
        btnRefreshMails = findViewById(R.id.btn_refresh_mails);
        chipFilterAll = findViewById(R.id.chip_filter_all);
        chipFilterUnread = findViewById(R.id.chip_filter_unread);
        chipFilterAtt = findViewById(R.id.chip_filter_att);
        lvEmails = findViewById(R.id.lv_emails);

        tvConnectionInfo = findViewById(R.id.tv_connection_info);
        btnScanLan = findViewById(R.id.btn_scan_lan);
        btnTestLocalNotify = findViewById(R.id.btn_test_local_notify);
        btnManualConnect = findViewById(R.id.btn_manual_connect);
        etManualIp = findViewById(R.id.et_manual_ip);

        emailAdapter = new EmailAdapter();
        lvEmails.setAdapter(emailAdapter);

        lvEmails.setOnItemClickListener((parent, view, position, id) -> {
            JSONObject mail = filteredEmailList.get(position);
            showMailDetailDialog(mail);
        });

        btnRefreshMails.setOnClickListener(v -> fetchEmailsFromPc());

        btnScanLan.setOnClickListener(v -> {
            Intent intent = new Intent(this, MailNotificationService.class);
            intent.putExtra("trigger_scan", true);
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                startForegroundService(intent);
            } else {
                startService(intent);
            }
            Toast.makeText(this, "Đang quét nhanh dải mạng LAN để tìm PC...", Toast.LENGTH_SHORT).show();
        });

        btnManualConnect.setOnClickListener(v -> {
            String ip = etManualIp.getText().toString().trim();
            if (!ip.isEmpty()) {
                Intent intent = new Intent(this, MailNotificationService.class);
                intent.putExtra("connect_ip", ip);
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                    startForegroundService(intent);
                } else {
                    startService(intent);
                }
                Toast.makeText(this, "Đang kết nối tới " + ip, Toast.LENGTH_SHORT).show();
            }
        });

        btnTestLocalNotify.setOnClickListener(v -> {
            NotificationHelper.showNewMailNotification(
                    this,
                    (int) System.currentTimeMillis(),
                    "HiepLoi Mail System",
                    "Thử nghiệm thông báo thành công!",
                    "Điện thoại nhận thông báo tức thì khi máy tính phát hiện email công ty mới."
            );
            Toast.makeText(this, "Đã phát thông báo chuông và rung!", Toast.LENGTH_SHORT).show();
        });
    }

    private void setupNavbar() {
        navTabInbox.setOnClickListener(v -> switchTab(0));
        navTabSync.setOnClickListener(v -> switchTab(1));
        navTabFolders.setOnClickListener(v -> switchTab(2));
    }

    private void switchTab(int index) {
        tabInboxContent.setVisibility(index == 0 ? View.VISIBLE : View.GONE);
        tabSyncContent.setVisibility(index == 1 ? View.VISIBLE : View.GONE);
        tabFoldersContent.setVisibility(index == 2 ? View.VISIBLE : View.GONE);

        int orange = Color.parseColor("#FF6B35");
        int gray = Color.parseColor("#64748B");

        navLabelInbox.setTextColor(index == 0 ? orange : gray);
        navLabelSync.setTextColor(index == 1 ? orange : gray);
        navLabelFolders.setTextColor(index == 2 ? orange : gray);
    }

    private void setupFiltersAndSearch() {
        chipFilterAll.setOnClickListener(v -> selectFilter("all"));
        chipFilterUnread.setOnClickListener(v -> selectFilter("unread"));
        chipFilterAtt.setOnClickListener(v -> selectFilter("attachments"));

        etSearchInbox.addTextChangedListener(new TextWatcher() {
            @Override
            public void beforeTextChanged(CharSequence s, int start, int count, int after) {}

            @Override
            public void onTextChanged(CharSequence s, int start, int before, int count) {
                currentSearch = s.toString().trim().toLowerCase();
                applyFilterAndSearch();
            }

            @Override
            public void afterTextChanged(Editable s) {}
        });
    }

    private void selectFilter(String filter) {
        currentFilter = filter;
        int activeBg = Color.parseColor("#FDE8DF");
        int activeText = Color.parseColor("#FF6B35");
        int normalBg = Color.parseColor("#E2E8F0");
        int normalText = Color.parseColor("#64748B");

        chipFilterAll.setBackgroundColor(filter.equals("all") ? activeBg : normalBg);
        chipFilterAll.setTextColor(filter.equals("all") ? activeText : normalText);

        chipFilterUnread.setBackgroundColor(filter.equals("unread") ? activeBg : normalBg);
        chipFilterUnread.setTextColor(filter.equals("unread") ? activeText : normalText);

        chipFilterAtt.setBackgroundColor(filter.equals("attachments") ? activeBg : normalBg);
        chipFilterAtt.setTextColor(filter.equals("attachments") ? activeText : normalText);

        applyFilterAndSearch();
    }

    private void applyFilterAndSearch() {
        filteredEmailList.clear();
        for (JSONObject m : fullEmailList) {
            boolean matchesFilter = true;
            if ("unread".equals(currentFilter)) {
                matchesFilter = m.optInt("is_read", 0) == 0;
            } else if ("attachments".equals(currentFilter)) {
                matchesFilter = m.optBoolean("has_attachments", false);
            }

            boolean matchesSearch = true;
            if (!currentSearch.isEmpty()) {
                String sub = m.optString("subject", "").toLowerCase();
                String sender = m.optString("sender_name", "").toLowerCase();
                matchesSearch = sub.contains(currentSearch) || sender.contains(currentSearch);
            }

            if (matchesFilter && matchesSearch) {
                filteredEmailList.add(m);
            }
        }
        emailAdapter.notifyDataSetChanged();
    }

    public void onConnectionChanged(String status, String serverIp, boolean isConnected) {
        runOnUiThread(() -> {
            if (status != null && tvBadgeStatus != null) {
                if (isConnected) {
                    tvBadgeStatus.setText("🟢 ĐÃ KẾT NỐI (" + serverIp + ")");
                    tvBadgeStatus.setBackgroundColor(Color.parseColor("#ECFDF5"));
                    tvBadgeStatus.setTextColor(Color.parseColor("#059669"));
                } else {
                    tvBadgeStatus.setText("🔴 " + status);
                    tvBadgeStatus.setBackgroundColor(Color.parseColor("#FEF2F2"));
                    tvBadgeStatus.setTextColor(Color.parseColor("#DC2626"));
                }
            }

            if (tvConnectionInfo != null) {
                tvConnectionInfo.setText("Trạng thái: " + (status != null ? status : "Chưa kết nối") +
                        "\nIP máy tính: " + (serverIp != null ? serverIp : "Chưa xác định"));
            }

            if (isConnected && serverIp != null) {
                currentServerIp = serverIp;
                fetchEmailsFromPc();
            }
        });
    }

    public void onNewMailReceived(JSONObject mail) {
        runOnUiThread(() -> {
            fullEmailList.add(0, mail);
            applyFilterAndSearch();
            Toast.makeText(this, "📩 Có email mới: " + mail.optString("subject"), Toast.LENGTH_SHORT).show();
        });
    }

    private void fetchEmailsFromPc() {
        if (currentServerIp == null) return;
        String url = "http://" + currentServerIp + ":8765/api/emails";
        Request request = new Request.Builder().url(url).build();

        httpClient.newCall(request).enqueue(new Callback() {
            @Override
            public void onFailure(Call call, IOException e) {
                Log.e(TAG, "Lỗi fetch email từ PC: " + e.getMessage());
            }

            @Override
            public void onResponse(Call call, Response response) throws IOException {
                if (response.isSuccessful() && response.body() != null) {
                    try {
                        String body = response.body().string();
                        JSONArray array = new JSONArray(body);
                        List<JSONObject> list = new ArrayList<>();
                        for (int i = 0; i < array.length(); i++) {
                            list.add(array.getJSONObject(i));
                        }

                        runOnUiThread(() -> {
                            fullEmailList.clear();
                            fullEmailList.addAll(list);
                            applyFilterAndSearch();
                        });
                    } catch (Exception e) {
                        Log.e(TAG, "Lỗi parse JSON: " + e.getMessage());
                    }
                }
            }
        });
    }

    // Hiển thị nội dung chi tiết email và các tệp đính kèm
    private void showMailDetailDialog(JSONObject mail) {
        String sender = mail.optString("sender_name", mail.optString("sender_email", ""));
        String email = mail.optString("sender_email", "");
        String subject = mail.optString("subject", "(Không có tiêu đề)");
        String date = mail.optString("date_str", "");
        int uid = mail.optInt("uid", 0);

        View dialogView = LayoutInflater.from(this).inflate(R.layout.dialog_mail_detail, null);

        TextView tvSubject = dialogView.findViewById(R.id.detail_tv_subject);
        TextView tvSender = dialogView.findViewById(R.id.detail_tv_sender);
        TextView tvEmail = dialogView.findViewById(R.id.detail_tv_email);
        TextView tvDate = dialogView.findViewById(R.id.detail_tv_date);
        TextView tvAvatar = dialogView.findViewById(R.id.detail_tv_avatar);
        TextView tvBody = dialogView.findViewById(R.id.detail_tv_body);
        View boxAttachments = dialogView.findViewById(R.id.detail_box_attachments);
        TextView tvAttCount = dialogView.findViewById(R.id.detail_tv_att_count);
        LinearLayout layoutAttList = dialogView.findViewById(R.id.detail_layout_att_list);

        tvSubject.setText(subject);
        tvSender.setText(sender);
        tvEmail.setText("<" + email + ">");
        tvDate.setText(date);

        // Avatar
        String initials = sender.length() > 0 ? sender.substring(0, 1).toUpperCase() : "U";
        tvAvatar.setText(initials);

        new AlertDialog.Builder(this)
                .setView(dialogView)
                .setPositiveButton("Đóng", null)
                .show();

        // Tải nội dung chi tiết từ PC
        if (currentServerIp != null && uid > 0) {
            String detailUrl = "http://" + currentServerIp + ":8765/api/emails/" + uid;
            httpClient.newCall(new Request.Builder().url(detailUrl).build()).enqueue(new Callback() {
                @Override
                public void onFailure(Call call, IOException e) {
                    runOnUiThread(() -> tvBody.setText("Không thể kết nối lấy nội dung từ PC."));
                }

                @Override
                public void onResponse(Call call, Response response) throws IOException {
                    if (response.isSuccessful() && response.body() != null) {
                        try {
                            JSONObject detail = new JSONObject(response.body().string());
                            String textBody = detail.optString("text_body", "");
                            if (textBody.isEmpty()) {
                                textBody = detail.optString("snippet", "(Không có nội dung văn bản)");
                            }
                            final String finalBody = textBody;
                            final JSONArray attachments = detail.optJSONArray("attachments");

                            runOnUiThread(() -> {
                                tvBody.setText(finalBody);

                                if (attachments != null && attachments.length() > 0) {
                                    boxAttachments.setVisibility(View.VISIBLE);
                                    tvAttCount.setText("📎 " + attachments.length() + " Tệp đính kèm:");
                                    layoutAttList.removeAllViews();

                                    for (int i = 0; i < attachments.length(); i++) {
                                        JSONObject att = attachments.optJSONObject(i);
                                        if (att != null) {
                                            String fileName = att.optString("filename", "attachment.bin");
                                            long size = att.optLong("size", 0);

                                            // Tạo chip file
                                            LinearLayout row = new LinearLayout(MainActivity.this);
                                            row.setOrientation(LinearLayout.HORIZONTAL);
                                            row.setPadding(0, 8, 0, 8);
                                            row.setGravity(android.view.Gravity.CENTER_VERTICAL);

                                            TextView tvFile = new TextView(MainActivity.this);
                                            tvFile.setLayoutParams(new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
                                            tvFile.setText("📄 " + fileName + " (" + formatBytes(size) + ")");
                                            tvFile.setTextColor(Color.parseColor("#0F172A"));
                                            tvFile.setTextSize(12.5f);
                                            row.addView(tvFile);

                                            Button btnDl = new Button(MainActivity.this);
                                            btnDl.setText("Tải về / Mở");
                                            btnDl.setTextSize(11f);
                                            btnDl.setTextColor(Color.WHITE);
                                            btnDl.setBackgroundColor(Color.parseColor("#FF6B35"));
                                            btnDl.setPadding(16, 0, 16, 0);

                                            btnDl.setOnClickListener(v -> downloadFileToPhone(uid, fileName));
                                            row.addView(btnDl);

                                            layoutAttList.addView(row);
                                        }
                                    }
                                }
                            });
                        } catch (Exception ignored) {}
                    }
                }
            });
        }
    }

    private void downloadFileToPhone(int uid, String fileName) {
        if (currentServerIp == null) return;
        try {
            String downloadUrl = "http://" + currentServerIp + ":8765/api/download/" + uid + "/" + Uri.encode(fileName);
            DownloadManager.Request request = new DownloadManager.Request(Uri.parse(downloadUrl));
            request.setTitle(fileName);
            request.setDescription("Đang tải tệp từ email...");
            request.setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
            request.setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, fileName);

            DownloadManager dm = (DownloadManager) getSystemService(Context.DOWNLOAD_SERVICE);
            if (dm != null) {
                dm.enqueue(request);
                Toast.makeText(this, "Đang tải: " + fileName + " vào thư mục Downloads", Toast.LENGTH_SHORT).show();
            }
        } catch (Exception e) {
            Toast.makeText(this, "Lỗi tải file: " + e.getMessage(), Toast.LENGTH_SHORT).show();
        }
    }

    private static String formatBytes(long bytes) {
        if (bytes <= 0) return "0 B";
        if (bytes < 1024) return bytes + " B";
        if (bytes < 1024 * 1024) return (bytes / 1024) + " KB";
        return (bytes / (1024 * 1024)) + " MB";
    }

    private void checkPermissions() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            if (checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
                requestPermissions(new String[]{android.Manifest.permission.POST_NOTIFICATIONS}, 101);
            }
        }
    }

    private void startService() {
        Intent intent = new Intent(this, MailNotificationService.class);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            startForegroundService(intent);
        } else {
            startService(intent);
        }
    }

    @Override
    protected void onResume() {
        super.onResume();

        IntentFilter filter = new IntentFilter();
        filter.addAction(MailNotificationService.ACTION_CONNECTION_CHANGED);
        filter.addAction(MailNotificationService.ACTION_NEW_MAIL);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            registerReceiver(mailEventReceiver, filter, Context.RECEIVER_NOT_EXPORTED);
        } else {
            registerReceiver(mailEventReceiver, filter);
        }

        // Đọc ngay trạng thái mới nhất từ SharedPreferences để hiển thị tức thì không độ trễ
        SharedPreferences prefs = getSharedPreferences(MailNotificationService.PREF_NAME, MODE_PRIVATE);
        String lastStatus = prefs.getString(MailNotificationService.KEY_LAST_STATUS, "Chưa kết nối máy tính");
        String lastIp = prefs.getString(MailNotificationService.KEY_LAST_IP, null);
        boolean lastConnected = prefs.getBoolean(MailNotificationService.KEY_LAST_CONNECTED, false);
        onConnectionChanged(lastStatus, lastIp, lastConnected);

        // Gửi lệnh hỏi trạng thái thời gian thực từ Background Service (:service process)
        Intent reqIntent = new Intent(MailNotificationService.ACTION_REQUEST_STATUS);
        reqIntent.setPackage(getPackageName());
        sendBroadcast(reqIntent);
    }

    @Override
    protected void onPause() {
        super.onPause();
        try {
            unregisterReceiver(mailEventReceiver);
        } catch (Exception ignored) {}
    }

    // Custom Adapter chuẩn Aerion UI
    private class EmailAdapter extends BaseAdapter {
        @Override
        public int getCount() { return filteredEmailList.size(); }

        @Override
        public JSONObject getItem(int position) { return filteredEmailList.get(position); }

        @Override
        public long getItemId(int position) { return position; }

        @Override
        public View getView(int position, View convertView, ViewGroup parent) {
            if (convertView == null) {
                convertView = LayoutInflater.from(MainActivity.this).inflate(R.layout.item_email, parent, false);
            }

            JSONObject mail = filteredEmailList.get(position);

            TextView tvAvatar = convertView.findViewById(R.id.tv_item_avatar);
            TextView tvSender = convertView.findViewById(R.id.tv_item_sender);
            TextView tvTime = convertView.findViewById(R.id.tv_item_date);
            TextView tvSubject = convertView.findViewById(R.id.tv_item_subject);
            TextView tvSnippet = convertView.findViewById(R.id.tv_item_snippet);
            TextView iconAtt = convertView.findViewById(R.id.tv_item_clip);

            String sender = mail.optString("sender_name", mail.optString("sender_email", "HiepLoi"));
            String subject = mail.optString("subject", "(Không có tiêu đề)");
            String snippet = mail.optString("snippet", "");
            String dateStr = mail.optString("date_str", "");
            boolean hasAtt = mail.optBoolean("has_attachments", false);

            tvSender.setText(sender);
            tvSubject.setText(subject);
            tvSnippet.setText(snippet);
            tvTime.setText(formatShortTime(dateStr));
            iconAtt.setVisibility(hasAtt ? View.VISIBLE : View.GONE);

            // Circular Avatar với màu đa dạng
            String firstChar = sender.length() > 0 ? sender.substring(0, 1).toUpperCase() : "U";
            tvAvatar.setText(firstChar);

            int colorIndex = Math.abs(sender.hashCode()) % AVATAR_COLORS.length;
            int avatarColor = AVATAR_COLORS[colorIndex];

            GradientDrawable shape = new GradientDrawable();
            shape.setShape(GradientDrawable.OVAL);
            shape.setColor(avatarColor);
            tvAvatar.setBackground(shape);

            return convertView;
        }

        private String formatShortTime(String dateStr) {
            if (dateStr == null || dateStr.isEmpty()) return "";
            if (dateStr.length() > 16) {
                return dateStr.substring(0, 16);
            }
            return dateStr;
        }
    }
}
