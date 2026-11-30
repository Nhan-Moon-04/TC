package com.hieploi.mailnotifier;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.graphics.Color;
import android.os.Build;

public class NotificationHelper {

    // ── Channel IDs ───────────────────────────────────────────────────────────
    public static final String CHANNEL_MAIL       = "aerion_mail_new";
    public static final String CHANNEL_SERVICE    = "aerion_service";

    // ── Notification IDs ──────────────────────────────────────────────────────
    public static final int NOTIF_ID_FOREGROUND   = 1001;
    public static final int FOREGROUND_SERVICE_ID = NOTIF_ID_FOREGROUND;
    public static final int NOTIF_GROUP_SUMMARY   = 9999;
    public static final String NOTIF_GROUP_KEY    = "aerion_mail_group";

    // ── Action constants ──────────────────────────────────────────────────────
    public static final String ACTION_MARK_READ   = "com.hieploi.mailnotifier.MARK_READ";
    public static final String EXTRA_UID          = "uid";

    // Aerion orange color
    private static final int ACCENT_COLOR = Color.parseColor("#FF6B35");

    /**
     * Tạo tất cả các kênh thông báo (gọi khi khởi động)
     */
    public static void createChannels(Context ctx) {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return;
        NotificationManager nm = ctx.getSystemService(NotificationManager.class);
        if (nm == null) return;

        // Kênh mail mới — High importance (hiện trên màn hình khóa, âm thanh, rung)
        NotificationChannel mailCh = new NotificationChannel(
                CHANNEL_MAIL,
                "Email Mới",
                NotificationManager.IMPORTANCE_HIGH
        );
        mailCh.setDescription("Thông báo khi nhận email mới từ máy tính");
        mailCh.enableLights(true);
        mailCh.setLightColor(ACCENT_COLOR);
        mailCh.enableVibration(true);
        mailCh.setVibrationPattern(new long[]{0, 250, 100, 250});
        mailCh.setShowBadge(true);
        nm.createNotificationChannel(mailCh);

        // Kênh service foreground — Low importance (không hiện alert)
        NotificationChannel svcCh = new NotificationChannel(
                CHANNEL_SERVICE,
                "Dịch vụ chạy nền Aerion",
                NotificationManager.IMPORTANCE_MIN
        );
        svcCh.setDescription("Dịch vụ đồng bộ email chạy ngầm");
        svcCh.setShowBadge(false);
        nm.createNotificationChannel(svcCh);
    }

    /**
     * Tạo thông báo foreground service (icon nhỏ, không âm thanh)
     */
    public static Notification buildServiceNotification(Context ctx) {
        return buildServiceNotification(ctx, "Đang theo dõi email mới từ máy tính...");
    }

    public static Notification buildServiceNotification(Context ctx, String status) {
        Intent openIntent = new Intent(ctx, MainActivity.class);
        openIntent.setFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP);
        int flags = Build.VERSION.SDK_INT >= Build.VERSION_CODES.M
                ? PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT
                : PendingIntent.FLAG_UPDATE_CURRENT;
        PendingIntent pi = PendingIntent.getActivity(ctx, 0, openIntent, flags);

        Notification.Builder builder = new Notification.Builder(ctx, CHANNEL_SERVICE)
                .setContentTitle("Aerion Mail đang chạy")
                .setContentText(status != null && !status.isEmpty() ? status : "Đang theo dõi email mới từ máy tính...")
                .setSmallIcon(android.R.drawable.ic_dialog_email)
                .setColor(ACCENT_COLOR)
                .setContentIntent(pi)
                .setOngoing(true);

        return builder.build();
    }

    public static Notification buildForegroundNotification(Context ctx, String status) {
        return buildServiceNotification(ctx, status);
    }

    /**
     * Hiển thị thông báo email mới với BigTextStyle, action buttons, group
     */
    public static void showNewMailNotification(Context ctx, int uid, String senderName,
                                               String subject, String snippet) {
        NotificationManager nm = ctx.getSystemService(NotificationManager.class);
        if (nm == null) return;

        createChannels(ctx);

        int pendingFlags = Build.VERSION.SDK_INT >= Build.VERSION_CODES.M
                ? PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT
                : PendingIntent.FLAG_UPDATE_CURRENT;

        // Open app intent
        Intent openIntent = new Intent(ctx, MainActivity.class);
        openIntent.setFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP);
        PendingIntent openPi = PendingIntent.getActivity(ctx, uid, openIntent, pendingFlags);

        // Mark as read action intent
        Intent markReadIntent = new Intent(ACTION_MARK_READ);
        markReadIntent.setPackage(ctx.getPackageName());
        markReadIntent.putExtra(EXTRA_UID, uid);
        PendingIntent markReadPi = PendingIntent.getBroadcast(ctx, uid + 10000, markReadIntent, pendingFlags);

        // BigText style
        Notification.BigTextStyle bigStyle = new Notification.BigTextStyle()
                .bigText(snippet != null && !snippet.isEmpty() ? snippet : subject)
                .setBigContentTitle(subject)
                .setSummaryText(senderName);

        Notification.Builder builder = new Notification.Builder(ctx, CHANNEL_MAIL)
                .setContentTitle(senderName)
                .setContentText(subject)
                .setSmallIcon(android.R.drawable.ic_dialog_email)
                .setColor(ACCENT_COLOR)
                .setContentIntent(openPi)
                .setAutoCancel(true)
                .setStyle(bigStyle)
                .setGroup(NOTIF_GROUP_KEY)
                .setVibrate(new long[]{0, 250, 100, 250})
                .setPriority(Notification.PRIORITY_HIGH)
                // Action: Mở app
                .addAction(new Notification.Action.Builder(
                        android.R.drawable.ic_menu_view, "Xem",
                        openPi).build())
                // Action: Đánh dấu đã đọc
                .addAction(new Notification.Action.Builder(
                        android.R.drawable.ic_menu_send, "Đánh dấu đọc",
                        markReadPi).build());

        nm.notify(uid, builder.build());

        // Group summary notification
        showGroupSummary(ctx, nm, pendingFlags, openPi);
    }

    /**
     * Hiển thị InboxStyle summary khi có nhiều thư
     */
    private static void showGroupSummary(Context ctx, NotificationManager nm,
                                          int flags, PendingIntent openPi) {
        Notification.InboxStyle inboxStyle = new Notification.InboxStyle()
                .setSummaryText("Aerion Mail");

        Notification summary = new Notification.Builder(ctx, CHANNEL_MAIL)
                .setSmallIcon(android.R.drawable.ic_dialog_email)
                .setColor(ACCENT_COLOR)
                .setGroup(NOTIF_GROUP_KEY)
                .setGroupSummary(true)
                .setContentIntent(openPi)
                .setAutoCancel(true)
                .setStyle(inboxStyle)
                .build();

        nm.notify(NOTIF_GROUP_SUMMARY, summary);
    }
}
