package com.hieploi.mailnotifier;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.graphics.Color;
import android.media.AudioAttributes;
import android.media.RingtoneManager;
import android.net.Uri;
import android.os.Build;
import android.os.PowerManager;

public class NotificationHelper {
    public static final String CHANNEL_SERVICE_ID = "hieploi_service_silent";
    public static final String CHANNEL_SERVICE_NAME = "Trạng Thái Dịch Vụ Ngầm";

    public static final String CHANNEL_MAIL_ID = "hieploi_mail_alerts";
    public static final String CHANNEL_MAIL_NAME = "Thông Báo Email Mới";

    public static final int FOREGROUND_SERVICE_ID = 1001;

    public static void createNotificationChannel(Context context) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            NotificationManager manager = context.getSystemService(NotificationManager.class);
            if (manager == null) return;

            // 1. Kênh trạng thái chạy ngầm (Hoàn toàn IM LẶNG, KHÔNG RUNG, KHÔNG PHIỀN)
            NotificationChannel serviceChannel = new NotificationChannel(
                    CHANNEL_SERVICE_ID,
                    CHANNEL_SERVICE_NAME,
                    NotificationManager.IMPORTANCE_LOW
            );
            serviceChannel.setDescription("Hiển thị trạng thái kết nối ngầm giữa điện thoại và máy tính");
            serviceChannel.enableLights(false);
            serviceChannel.enableVibration(false);
            serviceChannel.setSound(null, null);
            serviceChannel.setShowBadge(false);
            manager.createNotificationChannel(serviceChannel);

            // 2. Kênh thông báo email mới (Ưu tiên cao nhất, CÓ CHUÔNG, CÓ RUNG)
            NotificationChannel mailChannel = new NotificationChannel(
                    CHANNEL_MAIL_ID,
                    CHANNEL_MAIL_NAME,
                    NotificationManager.IMPORTANCE_HIGH
            );
            mailChannel.setDescription("Phát âm thanh và rung khi có email công ty mới gửi đến");
            mailChannel.enableLights(true);
            mailChannel.setLightColor(Color.parseColor("#FF6B35"));
            mailChannel.enableVibration(true);
            mailChannel.setVibrationPattern(new long[]{0, 300, 200, 300});

            Uri defaultSound = RingtoneManager.getDefaultUri(RingtoneManager.TYPE_NOTIFICATION);
            AudioAttributes audioAttributes = new AudioAttributes.Builder()
                    .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
                    .setUsage(AudioAttributes.USAGE_NOTIFICATION)
                    .build();
            mailChannel.setSound(defaultSound, audioAttributes);
            manager.createNotificationChannel(mailChannel);
        }
    }

    public static Notification buildForegroundNotification(Context context, String statusText) {
        Intent notificationIntent = new Intent(context, MainActivity.class);
        PendingIntent pendingIntent = PendingIntent.getActivity(
                context, 0, notificationIntent,
                Build.VERSION.SDK_INT >= Build.VERSION_CODES.M ? PendingIntent.FLAG_IMMUTABLE : 0
        );

        Notification.Builder builder;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            builder = new Notification.Builder(context, CHANNEL_SERVICE_ID);
        } else {
            builder = new Notification.Builder(context);
        }

        return builder.setContentTitle("Aerion HiepLoi")
                .setContentText(statusText)
                .setSmallIcon(android.R.drawable.sym_action_email)
                .setContentIntent(pendingIntent)
                .setOngoing(true)
                .setOnlyAlertOnce(true) // Chỉ cảnh báo 1 lần, không spam
                .build();
    }

    public static void showNewMailNotification(Context context, int notificationId, String sender, String subject, String snippet) {
        // Đánh thức CPU và màn hình để phát âm thanh & rung ngay cả khi máy tắt màn hình
        try {
            PowerManager pm = (PowerManager) context.getSystemService(Context.POWER_SERVICE);
            if (pm != null) {
                PowerManager.WakeLock alertLock = pm.newWakeLock(
                        PowerManager.PARTIAL_WAKE_LOCK | PowerManager.ACQUIRE_CAUSES_WAKEUP,
                        "HiepLoi:MailAlertWakeLock"
                );
                alertLock.acquire(3000);
            }
        } catch (Exception ignored) {}

        Intent notificationIntent = new Intent(context, MainActivity.class);
        notificationIntent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        PendingIntent pendingIntent = PendingIntent.getActivity(
                context, notificationId, notificationIntent,
                Build.VERSION.SDK_INT >= Build.VERSION_CODES.M ? PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE : PendingIntent.FLAG_UPDATE_CURRENT
        );

        Notification.Builder builder;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            builder = new Notification.Builder(context, CHANNEL_MAIL_ID);
        } else {
            builder = new Notification.Builder(context);
        }

        builder.setContentTitle("📬 Email Mới: " + sender)
                .setContentText(subject)
                .setSmallIcon(android.R.drawable.sym_action_email)
                .setContentIntent(pendingIntent)
                .setAutoCancel(true)
                .setPriority(Notification.PRIORITY_MAX)
                .setDefaults(Notification.DEFAULT_ALL);

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.LOLLIPOP) {
            builder.setCategory(Notification.CATEGORY_MESSAGE);
            builder.setVisibility(Notification.VISIBILITY_PUBLIC);
        }

        if (snippet != null && !snippet.isEmpty()) {
            Notification.BigTextStyle bigStyle = new Notification.BigTextStyle();
            bigStyle.setBigContentTitle("📬 Email Mới: " + sender);
            bigStyle.bigText(subject + "\n" + snippet);
            builder.setStyle(bigStyle);
        }

        NotificationManager manager = (NotificationManager) context.getSystemService(Context.NOTIFICATION_SERVICE);
        if (manager != null) {
            manager.notify(notificationId, builder.build());
        }
    }
}
