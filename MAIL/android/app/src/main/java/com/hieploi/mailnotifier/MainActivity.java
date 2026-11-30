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
import android.webkit.WebSettings;
import android.webkit.WebView;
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
import okhttp3.MediaType;
import okhttp3.OkHttpClient;
import okhttp3.Request;
import okhttp3.RequestBody;
import okhttp3.Response;

public class MainActivity extends Activity {
    private static final String TAG = "AerionMail";

    // ── Views ─────────────────────────────────────────────────────────────────
    private TextView tvBadgeStatus;
    private View tabInboxContent, tabSyncContent, tabFoldersContent;
    private LinearLayout navTabInbox, navTabSync, navTabFolders;
    private TextView navLabelInbox, navLabelSync, navLabelFolders;

    // Inbox
    private EditText etSearchInbox;
    private Button btnRefreshMails;
    private TextView chipFilterAll, chipFilterUnread, chipFilterAtt;
    private ListView lvEmails;

    // Sync
    private TextView tvConnectionInfo;
    private Button btnScanLan, btnTestLocalNotify, btnManualConnect;
    private EditText etManualIp;

    // Folders
    private LinearLayout folderInbox, folderUnread, folderAttachments, folderDrafts, folderStarred;
    private TextView tvFolderInboxCount, tvFolderUnreadCount;

    // ── Data ──────────────────────────────────────────────────────────────────
    private final List<JSONObject> fullEmailList     = new ArrayList<>();
    private final List<JSONObject> filteredEmailList = new ArrayList<>();
    private EmailAdapter emailAdapter;
    private final OkHttpClient httpClient = new OkHttpClient();
    private String currentServerIp  = null;
    private String currentFilter    = "all";
    private String currentSearch    = "";
    private int    totalEmails      = 0;
    private int    unreadEmails     = 0;

    private static final int[] AVATAR_COLORS = {
            Color.parseColor("#4F46E5"), Color.parseColor("#EF4444"),
            Color.parseColor("#10B981"), Color.parseColor("#8B5CF6"),
            Color.parseColor("#F97316"), Color.parseColor("#0284C7"),
            Color.parseColor("#0D9488"), Color.parseColor("#D97706")
    };

    // ── Broadcast Receiver ────────────────────────────────────────────────────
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
                String mailJson = intent.getStringExtra(MailNotificationService.EXTRA_MAIL_JSON);
                if (mailJson != null) {
                    try { onNewMailReceived(new JSONObject(mailJson)); } catch (Exception ignored) {}
                }
            } else if (NotificationHelper.ACTION_MARK_READ.equals(action)) {
                int uid = intent.getIntExtra(NotificationHelper.EXTRA_UID, -1);
                if (uid > 0 && currentServerIp != null) markEmailReadOnServer(uid);
            }
        }
    };

    // ══ Lifecycle ══════════════════════════════════════════════════════════════
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_main);

        NotificationHelper.createChannels(this);
        initViews();
        setupNavbar();
        setupFiltersAndSearch();
        setupFolders();
        checkPermissions();
        startNotificationService();
    }

    private void initViews() {
        tvBadgeStatus     = findViewById(R.id.tv_badge_status);
        tabInboxContent   = findViewById(R.id.tab_inbox_content);
        tabSyncContent    = findViewById(R.id.tab_sync_content);
        tabFoldersContent = findViewById(R.id.tab_folders_content);

        navTabInbox    = findViewById(R.id.nav_tab_inbox);
        navTabSync     = findViewById(R.id.nav_tab_sync);
        navTabFolders  = findViewById(R.id.nav_tab_folders);
        navLabelInbox  = findViewById(R.id.nav_label_inbox);
        navLabelSync   = findViewById(R.id.nav_label_sync);
        navLabelFolders= findViewById(R.id.nav_label_folders);

        etSearchInbox     = findViewById(R.id.et_search_inbox);
        btnRefreshMails   = findViewById(R.id.btn_refresh_mails);
        chipFilterAll     = findViewById(R.id.chip_filter_all);
        chipFilterUnread  = findViewById(R.id.chip_filter_unread);
        chipFilterAtt     = findViewById(R.id.chip_filter_att);
        lvEmails          = findViewById(R.id.lv_emails);

        tvConnectionInfo  = findViewById(R.id.tv_connection_info);
        btnScanLan        = findViewById(R.id.btn_scan_lan);
        btnTestLocalNotify= findViewById(R.id.btn_test_local_notify);
        btnManualConnect  = findViewById(R.id.btn_manual_connect);
        etManualIp        = findViewById(R.id.et_manual_ip);

        folderInbox       = findViewById(R.id.folder_inbox);
        folderUnread      = findViewById(R.id.folder_unread);
        folderAttachments = findViewById(R.id.folder_attachments);
        folderDrafts      = findViewById(R.id.folder_drafts);
        folderStarred     = findViewById(R.id.folder_starred);
        tvFolderInboxCount  = findViewById(R.id.tv_folder_inbox_count);
        tvFolderUnreadCount = findViewById(R.id.tv_folder_unread_count);

        emailAdapter = new EmailAdapter();
        lvEmails.setAdapter(emailAdapter);

        // Compose FAB button
        TextView btnComposeFab = findViewById(R.id.btn_compose_fab);
        if (btnComposeFab != null) btnComposeFab.setOnClickListener(v -> showComposeDialog(null, null));

        // Settings button
        TextView btnSettings = findViewById(R.id.btn_open_settings);
        if (btnSettings != null) btnSettings.setOnClickListener(v -> showSettingsDialog());

        lvEmails.setOnItemClickListener((parent, view, position, id) ->
                showMailDetailDialog(filteredEmailList.get(position)));

        lvEmails.setOnItemLongClickListener((parent, view, position, id) -> {
            showEmailContextMenu(filteredEmailList.get(position));
            return true;
        });

        btnRefreshMails.setOnClickListener(v -> fetchEmailsFromPc(currentFilter));

        btnScanLan.setOnClickListener(v -> {
            triggerServiceAction("trigger_scan");
            Toast.makeText(this, "🔍 Đang quét mạng LAN...", Toast.LENGTH_SHORT).show();
        });

        btnManualConnect.setOnClickListener(v -> {
            String ip = etManualIp.getText().toString().trim();
            if (!ip.isEmpty()) {
                Intent intent = new Intent(this, MailNotificationService.class);
                intent.putExtra("connect_ip", ip);
                startServiceCompat(intent);
                Toast.makeText(this, "Đang kết nối tới " + ip, Toast.LENGTH_SHORT).show();
            }
        });

        btnTestLocalNotify.setOnClickListener(v -> {
            NotificationHelper.showNewMailNotification(this,
                    (int) System.currentTimeMillis(),
                    "Aerion Mail Test",
                    "🔔 Thử nghiệm thông báo thành công!",
                    "Điện thoại nhận thông báo tức thì khi email mới đến máy tính.");
            Toast.makeText(this, "✅ Đã phát thông báo!", Toast.LENGTH_SHORT).show();
        });
    }

    // ── Navigation ─────────────────────────────────────────────────────────────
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
        int gray   = Color.parseColor("#64748B");
        navLabelInbox.setTextColor(index == 0 ? orange : gray);
        navLabelSync.setTextColor(index == 1 ? orange : gray);
        navLabelFolders.setTextColor(index == 2 ? orange : gray);
    }

    // ── Filter & Search ────────────────────────────────────────────────────────
    private void setupFiltersAndSearch() {
        chipFilterAll.setOnClickListener(v -> selectFilter("all"));
        chipFilterUnread.setOnClickListener(v -> selectFilter("unread"));
        chipFilterAtt.setOnClickListener(v -> selectFilter("attachments"));

        etSearchInbox.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int st, int c, int a) {}
            @Override public void onTextChanged(CharSequence s, int st, int b, int c) {
                currentSearch = s.toString().trim().toLowerCase();
                applyFilterAndSearch();
            }
            @Override public void afterTextChanged(Editable s) {}
        });
    }

    private void selectFilter(String filter) {
        if (!filter.equals(currentFilter)) {
            currentFilter = filter;
            fetchEmailsFromPc(filter);
        }
        int activeText = Color.parseColor("#EA5E28");
        int normalText = Color.parseColor("#9CA3B0");

        chipFilterAll.setBackgroundResource("all".equals(filter) ? R.drawable.shape_chip_active : R.drawable.shape_chip_normal);
        chipFilterAll.setTextColor("all".equals(filter) ? activeText : normalText);
        chipFilterUnread.setBackgroundResource("unread".equals(filter) ? R.drawable.shape_chip_active : R.drawable.shape_chip_normal);
        chipFilterUnread.setTextColor("unread".equals(filter) ? activeText : normalText);
        chipFilterAtt.setBackgroundResource("attachments".equals(filter) ? R.drawable.shape_chip_active : R.drawable.shape_chip_normal);
        chipFilterAtt.setTextColor("attachments".equals(filter) ? activeText : normalText);
    }

    private void applyFilterAndSearch() {
        filteredEmailList.clear();
        for (JSONObject m : fullEmailList) {
            boolean matchFilter = true;
            if ("unread".equals(currentFilter))       matchFilter = m.optInt("is_read", 0) == 0;
            else if ("attachments".equals(currentFilter)) matchFilter = m.optBoolean("has_attachments", false);
            else if ("starred".equals(currentFilter)) matchFilter = m.optInt("is_starred", 0) == 1;

            boolean matchSearch = true;
            if (!currentSearch.isEmpty()) {
                String sub    = m.optString("subject", "").toLowerCase();
                String sender = m.optString("sender_name", "").toLowerCase();
                matchSearch = sub.contains(currentSearch) || sender.contains(currentSearch);
            }
            if (matchFilter && matchSearch) filteredEmailList.add(m);
        }
        emailAdapter.notifyDataSetChanged();
    }

    // ── Folders Tab ─────────────────────────────────────────────────────────────
    private void setupFolders() {
        if (folderInbox != null) folderInbox.setOnClickListener(v -> { switchTab(0); selectFilter("all"); });
        if (folderUnread != null) folderUnread.setOnClickListener(v -> { switchTab(0); selectFilter("unread"); });
        if (folderAttachments != null) folderAttachments.setOnClickListener(v -> { switchTab(0); selectFilter("attachments"); });
        if (folderStarred != null) folderStarred.setOnClickListener(v -> { switchTab(0); selectFilter("starred"); });
        if (folderDrafts != null) folderDrafts.setOnClickListener(v ->
                Toast.makeText(this, "Thư nháp xem trên máy tính (EXE)", Toast.LENGTH_SHORT).show());
    }

    private void updateFolderCounts() {
        if (tvFolderInboxCount != null) tvFolderInboxCount.setText(totalEmails + " thư");
        if (tvFolderUnreadCount != null) tvFolderUnreadCount.setText(unreadEmails + " chưa đọc");
    }

    // ── Connection ─────────────────────────────────────────────────────────────
    public void onConnectionChanged(String status, String serverIp, boolean isConnected) {
        runOnUiThread(() -> {
            if (tvBadgeStatus != null) {
                if (isConnected) {
                    tvBadgeStatus.setText("🟢 Đã kết nối (" + serverIp + ")");
                    tvBadgeStatus.setTextColor(Color.parseColor("#10B981"));
                } else {
                    tvBadgeStatus.setText("🔴 " + (status != null ? status : "Chưa kết nối"));
                    tvBadgeStatus.setTextColor(Color.parseColor("#64748B"));
                }
            }
            if (tvConnectionInfo != null) {
                tvConnectionInfo.setText(
                        "Trạng thái: " + (status != null ? status : "Chưa kết nối")
                        + "\nIP máy tính: " + (serverIp != null ? serverIp : "Chưa xác định"));
            }
            if (isConnected && serverIp != null) {
                currentServerIp = serverIp;
                fetchEmailsFromPc("all");
                fetchServerStatus();
            }
        });
    }

    public void onNewMailReceived(JSONObject mail) {
        runOnUiThread(() -> {
            fullEmailList.add(0, mail);
            applyFilterAndSearch();
            unreadEmails++;
            updateFolderCounts();
        });
    }

    // ── Fetch emails ────────────────────────────────────────────────────────────
    private void fetchEmailsFromPc(String filter) {
        if (currentServerIp == null) return;
        String url = "http://" + currentServerIp + ":8765/api/emails?filter=" + filter + "&limit=80";
        httpClient.newCall(new Request.Builder().url(url).build()).enqueue(new Callback() {
            @Override public void onFailure(Call call, IOException e) {
                Log.e(TAG, "fetchEmails error: " + e.getMessage());
            }
            @Override public void onResponse(Call call, Response response) throws IOException {
                if (!response.isSuccessful() || response.body() == null) return;
                try {
                    JSONArray arr = new JSONArray(response.body().string());
                    List<JSONObject> list = new ArrayList<>();
                    int unread = 0;
                    for (int i = 0; i < arr.length(); i++) {
                        JSONObject m = arr.getJSONObject(i);
                        list.add(m);
                        if (m.optInt("is_read", 0) == 0) unread++;
                    }
                    final int finalUnread = unread;
                    runOnUiThread(() -> {
                        fullEmailList.clear();
                        fullEmailList.addAll(list);
                        totalEmails  = list.size();
                        unreadEmails = finalUnread;
                        applyFilterAndSearch();
                        updateFolderCounts();
                    });
                } catch (Exception e) { Log.e(TAG, "parse error: " + e.getMessage()); }
            }
        });
    }

    private void fetchServerStatus() {
        if (currentServerIp == null) return;
        String url = "http://" + currentServerIp + ":8765/api/status";
        httpClient.newCall(new Request.Builder().url(url).build()).enqueue(new Callback() {
            @Override public void onFailure(Call call, IOException e) {}
            @Override public void onResponse(Call call, Response response) throws IOException {
                if (!response.isSuccessful() || response.body() == null) return;
                try {
                    JSONObject status = new JSONObject(response.body().string());
                    int total  = status.optInt("total_emails", 0);
                    int unread = status.optInt("unread_emails", 0);
                    runOnUiThread(() -> {
                        totalEmails  = total;
                        unreadEmails = unread;
                        updateFolderCounts();
                    });
                } catch (Exception ignored) {}
            }
        });
    }

    private void markEmailReadOnServer(int uid) {
        if (currentServerIp == null) return;
        String url = "http://" + currentServerIp + ":8765/api/mark-read/" + uid;
        RequestBody body = RequestBody.create("", MediaType.parse("application/json"));
        httpClient.newCall(new Request.Builder().url(url).post(body).build()).enqueue(new Callback() {
            @Override public void onFailure(Call call, IOException e) {}
            @Override public void onResponse(Call call, Response response) {}
        });
    }

    // ── Email Detail Dialog ─────────────────────────────────────────────────────
    private void showMailDetailDialog(JSONObject mail) {
        String sender  = mail.optString("sender_name", mail.optString("sender_email", ""));
        String emailAd = mail.optString("sender_email", "");
        String subject = mail.optString("subject", "(Không có tiêu đề)");
        String date    = mail.optString("date_str", "");
        int    uid     = mail.optInt("uid", 0);

        View dialogView = LayoutInflater.from(this).inflate(R.layout.dialog_mail_detail, null);

        TextView tvSubject = dialogView.findViewById(R.id.detail_tv_subject);
        TextView tvSender  = dialogView.findViewById(R.id.detail_tv_sender);
        TextView tvEmail   = dialogView.findViewById(R.id.detail_tv_email);
        TextView tvDate    = dialogView.findViewById(R.id.detail_tv_date);
        TextView tvAvatar  = dialogView.findViewById(R.id.detail_tv_avatar);
        WebView  wvBody    = dialogView.findViewById(R.id.detail_webview_body);
        TextView tvBody    = dialogView.findViewById(R.id.detail_tv_body);
        View boxAtt        = dialogView.findViewById(R.id.detail_box_attachments);
        TextView tvAttCount= dialogView.findViewById(R.id.detail_tv_att_count);
        LinearLayout layoutAttList = dialogView.findViewById(R.id.detail_layout_att_list);
        Button btnReply    = dialogView.findViewById(R.id.detail_btn_reply);
        Button btnFwd      = dialogView.findViewById(R.id.detail_btn_forward);

        if (wvBody != null) {
            WebSettings ws = wvBody.getSettings();
            ws.setJavaScriptEnabled(false);
            ws.setLoadWithOverviewMode(true);
            ws.setUseWideViewPort(false);
            wvBody.setBackgroundColor(Color.WHITE);
        }

        tvSubject.setText(subject);
        tvSender.setText(sender);
        tvEmail.setText("<" + emailAd + ">");
        tvDate.setText(date);

        String initial = sender.length() > 0 ? sender.substring(0, 1).toUpperCase() : "U";
        tvAvatar.setText(initial);
        int colorIdx = Math.abs(sender.hashCode()) % AVATAR_COLORS.length;
        GradientDrawable avatarBg = new GradientDrawable();
        avatarBg.setShape(GradientDrawable.OVAL);
        avatarBg.setColor(AVATAR_COLORS[colorIdx]);
        tvAvatar.setBackground(avatarBg);

        AlertDialog dialog = new AlertDialog.Builder(this)
                .setView(dialogView)
                .setPositiveButton("Đóng", null)
                .create();
        dialog.show();

        // Cập nhật trạng thái đã đọc ngay trên UI Android
        if (mail.optInt("is_read", 0) == 0) {
            try { mail.put("is_read", 1); } catch (Exception ignored) {}
            if (unreadEmails > 0) unreadEmails--;
            applyFilterAndSearch();
            updateFolderCounts();
        }

        // Reply & Forward
        if (btnReply != null) btnReply.setOnClickListener(v -> {
            dialog.dismiss();
            showComposeDialog("Re: " + subject, emailAd);
        });
        if (btnFwd != null) btnFwd.setOnClickListener(v -> {
            dialog.dismiss();
            showComposeDialog("Fwd: " + subject, "");
        });

        // Load detail
        if (currentServerIp != null && uid > 0) {
            markEmailReadOnServer(uid);
            String detailUrl = "http://" + currentServerIp + ":8765/api/emails/" + uid;
            httpClient.newCall(new Request.Builder().url(detailUrl).build()).enqueue(new Callback() {
                @Override public void onFailure(Call call, IOException e) {
                    runOnUiThread(() -> tvBody.setText("Không thể lấy nội dung từ PC."));
                }
                @Override public void onResponse(Call call, Response response) throws IOException {
                    if (!response.isSuccessful() || response.body() == null) return;
                    try {
                        JSONObject detail = new JSONObject(response.body().string());
                        String html = detail.optString("html_body", "");
                        String text = detail.optString("text_body", "");
                        if (text.isEmpty()) text = detail.optString("snippet", "(Không có nội dung)");
                        final String finalHtml = html;
                        final String finalBody = text;
                        final JSONArray atts = detail.optJSONArray("attachments");
                        runOnUiThread(() -> {
                            if (wvBody != null && !finalHtml.isEmpty()) {
                                wvBody.setVisibility(View.VISIBLE);
                                tvBody.setVisibility(View.GONE);
                                String styledHtml = "<!DOCTYPE html><html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
                                        + "<style>body{background:#ffffff;color:#1e293b;margin:0;padding:14px;font-family:sans-serif;font-size:14px;line-height:1.55;word-wrap:break-word}img{max-width:100%;height:auto}table{max-width:100%!important}</style>"
                                        + "</head><body>" + finalHtml + "</body></html>";
                                wvBody.loadDataWithBaseURL(null, styledHtml, "text/html", "UTF-8", null);
                            } else {
                                if (wvBody != null) wvBody.setVisibility(View.GONE);
                                tvBody.setVisibility(View.VISIBLE);
                                tvBody.setText(finalBody);
                            }
                            if (atts != null && atts.length() > 0) {
                                boxAtt.setVisibility(View.VISIBLE);
                                tvAttCount.setText("Tệp đính kèm (" + atts.length() + "):");
                                layoutAttList.removeAllViews();
                                for (int i = 0; i < atts.length(); i++) {
                                    JSONObject att = atts.optJSONObject(i);
                                    if (att == null) continue;
                                    String fname = att.optString("filename", "file.bin");
                                    long size = att.optLong("size", 0);
                                    LinearLayout row = new LinearLayout(MainActivity.this);
                                    row.setOrientation(LinearLayout.HORIZONTAL);
                                    row.setPadding(0, 8, 0, 8);
                                    row.setGravity(android.view.Gravity.CENTER_VERTICAL);

                                    TextView tvFile = new TextView(MainActivity.this);
                                    tvFile.setLayoutParams(new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
                                    tvFile.setText(fname + " (" + formatBytes(size) + ")");
                                    tvFile.setTextColor(Color.parseColor("#ECEEF2"));
                                    tvFile.setTextSize(12f);
                                    row.addView(tvFile);

                                    Button btnDl = new Button(MainActivity.this);
                                    btnDl.setText("Tải về");
                                    btnDl.setTextSize(11f);
                                    btnDl.setTextColor(Color.WHITE);
                                    btnDl.setBackgroundResource(R.drawable.shape_btn_primary);
                                    btnDl.setPadding(20, 0, 20, 0);
                                    btnDl.setOnClickListener(vv -> downloadFile(uid, fname));
                                    row.addView(btnDl);
                                    layoutAttList.addView(row);
                                }
                            }
                        });
                    } catch (Exception ignored) {}
                }
            });
        }
    }

    // ── Context Menu (long press) ────────────────────────────────────────────────
    private void showEmailContextMenu(JSONObject mail) {
        int uid = mail.optInt("uid", 0);
        String subject = mail.optString("subject", "Email");
        boolean isRead = mail.optInt("is_read", 0) == 1;

        String[] options = {
                isRead ? "Đánh dấu chưa đọc" : "Đánh dấu đã đọc",
                "Trả lời",
                "Chuyển tiếp"
        };
        new AlertDialog.Builder(this)
                .setTitle(subject.length() > 50 ? subject.substring(0, 50) + "…" : subject)
                .setItems(options, (dialog, which) -> {
                    switch (which) {
                        case 0:
                            if (uid > 0) markEmailReadOnServer(uid);
                            break;
                        case 1:
                            showComposeDialog("Re: " + subject, mail.optString("sender_email", ""));
                            break;
                        case 2:
                            showComposeDialog("Fwd: " + subject, "");
                            break;
                    }
                })
                .show();
    }

    // ── Compose Dialog ─────────────────────────────────────────────────────────
    private void showComposeDialog(String prefillSubject, String prefillTo) {
        if (currentServerIp == null) {
            Toast.makeText(this, "Cần kết nối với máy tính trước", Toast.LENGTH_SHORT).show();
            return;
        }
        AlertDialog.Builder builder = new AlertDialog.Builder(this);
        builder.setTitle("✉️ Soạn thư mới");

        LinearLayout layout = new LinearLayout(this);
        layout.setOrientation(LinearLayout.VERTICAL);
        layout.setPadding(32, 16, 32, 16);
        layout.setBackgroundColor(Color.parseColor("#1E293B"));

        EditText etTo = createEditText("Đến: email@domain.com");
        EditText etCc = createEditText("CC (tùy chọn)");
        EditText etSubject = createEditText("Tiêu đề");
        EditText etBody = new EditText(this);
        etBody.setHint("Nội dung email...");
        etBody.setTextColor(Color.parseColor("#F1F5F9"));
        etBody.setHintTextColor(Color.parseColor("#475569"));
        etBody.setBackgroundColor(Color.TRANSPARENT);
        etBody.setMinLines(6);
        etBody.setPadding(0, 8, 0, 8);
        etBody.setTextSize(13f);

        if (prefillTo != null && !prefillTo.isEmpty()) etTo.setText(prefillTo);
        if (prefillSubject != null && !prefillSubject.isEmpty()) etSubject.setText(prefillSubject);

        layout.addView(etTo);
        layout.addView(createDivider());
        layout.addView(etCc);
        layout.addView(createDivider());
        layout.addView(etSubject);
        layout.addView(createDivider());
        layout.addView(etBody);

        builder.setView(layout);
        builder.setPositiveButton("📤 Gửi", (dialog, which) -> {
            String to      = etTo.getText().toString().trim();
            String cc      = etCc.getText().toString().trim();
            String subject = etSubject.getText().toString().trim();
            String body    = etBody.getText().toString();
            if (to.isEmpty() || subject.isEmpty()) {
                Toast.makeText(this, "Vui lòng điền đầy đủ người nhận và tiêu đề", Toast.LENGTH_SHORT).show();
                return;
            }
            sendEmailViaServer(to, cc, subject, body);
        });
        builder.setNegativeButton("Hủy", null);
        builder.create().show();
    }

    private EditText createEditText(String hint) {
        EditText et = new EditText(this);
        et.setHint(hint);
        et.setTextColor(Color.parseColor("#F1F5F9"));
        et.setHintTextColor(Color.parseColor("#475569"));
        et.setBackgroundColor(Color.TRANSPARENT);
        et.setSingleLine(true);
        et.setPadding(0, 10, 0, 10);
        et.setTextSize(13f);
        return et;
    }

    private View createDivider() {
        View v = new View(this);
        v.setLayoutParams(new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 1));
        v.setBackgroundColor(Color.parseColor("#334155"));
        return v;
    }

    private void sendEmailViaServer(String to, String cc, String subject, String body) {
        if (currentServerIp == null) return;
        String url = "http://" + currentServerIp + ":8765/api/send-email";
        try {
            JSONObject payload = new JSONObject();
            payload.put("to_email", to);
            payload.put("cc_email", cc);
            payload.put("subject", subject);
            payload.put("body_text", body);
            RequestBody rb = RequestBody.create(
                    payload.toString(), MediaType.parse("application/json; charset=utf-8"));
            httpClient.newCall(new Request.Builder().url(url).post(rb).build()).enqueue(new Callback() {
                @Override public void onFailure(Call call, IOException e) {
                    runOnUiThread(() -> Toast.makeText(MainActivity.this, "Lỗi gửi mail: " + e.getMessage(), Toast.LENGTH_LONG).show());
                }
                @Override public void onResponse(Call call, Response response) throws IOException {
                    if (response.body() == null) return;
                    try {
                        JSONObject res = new JSONObject(response.body().string());
                        boolean ok = res.optBoolean("success", false);
                        String msg = res.optString("message", "");
                        runOnUiThread(() -> Toast.makeText(MainActivity.this,
                                ok ? "✅ " + msg : "❌ " + msg, Toast.LENGTH_LONG).show());
                    } catch (Exception ignored) {}
                }
            });
        } catch (Exception e) {
            Toast.makeText(this, "Lỗi: " + e.getMessage(), Toast.LENGTH_SHORT).show();
        }
    }

    // ── Settings Dialog ─────────────────────────────────────────────────────────
    private void showSettingsDialog() {
        SharedPreferences prefs = getSharedPreferences(MailNotificationService.PREF_NAME, MODE_PRIVATE);
        String lastIp = prefs.getString(MailNotificationService.KEY_LAST_IP, "Chưa kết nối");
        boolean connected = prefs.getBoolean(MailNotificationService.KEY_LAST_CONNECTED, false);

        new AlertDialog.Builder(this)
                .setTitle("⚙️ Aerion Mail - Cài đặt")
                .setMessage("Trạng thái: " + (connected ? "🟢 Đã kết nối" : "🔴 Chưa kết nối")
                        + "\nMáy tính: " + lastIp
                        + "\n\nPhiên bản: Aerion Mail 2.0\nDeveloper: HiepLoi")
                .setPositiveButton("OK", null)
                .setNeutralButton("🔍 Quét lại", (d, w) -> {
                    triggerServiceAction("trigger_scan");
                    Toast.makeText(this, "Đang quét mạng...", Toast.LENGTH_SHORT).show();
                })
                .show();
    }

    // ── Download Attachment ─────────────────────────────────────────────────────
    private void downloadFile(int uid, String fileName) {
        if (currentServerIp == null) return;
        try {
            String downloadUrl = "http://" + currentServerIp + ":8765/api/download/" + uid + "/" + Uri.encode(fileName);
            DownloadManager.Request req = new DownloadManager.Request(Uri.parse(downloadUrl));
            req.setTitle(fileName);
            req.setDescription("Đang tải từ Aerion Mail...");
            req.setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
            req.setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, fileName);
            DownloadManager dm = (DownloadManager) getSystemService(Context.DOWNLOAD_SERVICE);
            if (dm != null) {
                dm.enqueue(req);
                Toast.makeText(this, "📥 Đang tải: " + fileName, Toast.LENGTH_SHORT).show();
            }
        } catch (Exception e) {
            Toast.makeText(this, "Lỗi: " + e.getMessage(), Toast.LENGTH_SHORT).show();
        }
    }

    // ── Helpers ─────────────────────────────────────────────────────────────────
    private void triggerServiceAction(String action) {
        Intent intent = new Intent(this, MailNotificationService.class);
        intent.putExtra(action, true);
        startServiceCompat(intent);
    }

    private void startServiceCompat(Intent intent) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            startForegroundService(intent);
        } else {
            startService(intent);
        }
    }

    private static String formatBytes(long bytes) {
        if (bytes <= 0) return "0 B";
        if (bytes < 1024) return bytes + " B";
        if (bytes < 1048576) return (bytes / 1024) + " KB";
        return String.format("%.1f MB", bytes / 1048576.0);
    }

    private void checkPermissions() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            if (checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
                requestPermissions(new String[]{android.Manifest.permission.POST_NOTIFICATIONS}, 101);
            }
        }
    }

    private void startNotificationService() {
        Intent intent = new Intent(this, MailNotificationService.class);
        startServiceCompat(intent);
    }

    // ── Lifecycle ───────────────────────────────────────────────────────────────
    @Override
    protected void onResume() {
        super.onResume();
        IntentFilter filter = new IntentFilter();
        filter.addAction(MailNotificationService.ACTION_CONNECTION_CHANGED);
        filter.addAction(MailNotificationService.ACTION_NEW_MAIL);
        filter.addAction(NotificationHelper.ACTION_MARK_READ);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            registerReceiver(mailEventReceiver, filter, Context.RECEIVER_NOT_EXPORTED);
        } else {
            registerReceiver(mailEventReceiver, filter);
        }

        SharedPreferences prefs = getSharedPreferences(MailNotificationService.PREF_NAME, MODE_PRIVATE);
        String lastStatus    = prefs.getString(MailNotificationService.KEY_LAST_STATUS, "Chưa kết nối");
        String lastIp        = prefs.getString(MailNotificationService.KEY_LAST_IP, null);
        boolean lastConnected= prefs.getBoolean(MailNotificationService.KEY_LAST_CONNECTED, false);
        onConnectionChanged(lastStatus, lastIp, lastConnected);

        Intent req = new Intent(MailNotificationService.ACTION_REQUEST_STATUS);
        req.setPackage(getPackageName());
        sendBroadcast(req);
    }

    @Override
    protected void onPause() {
        super.onPause();
        try { unregisterReceiver(mailEventReceiver); } catch (Exception ignored) {}
    }

    // ── EmailAdapter ────────────────────────────────────────────────────────────
    private class EmailAdapter extends BaseAdapter {
        @Override public int getCount() { return filteredEmailList.size(); }
        @Override public JSONObject getItem(int pos) { return filteredEmailList.get(pos); }
        @Override public long getItemId(int pos) { return pos; }

        @Override
        public View getView(int position, View convertView, ViewGroup parent) {
            if (convertView == null) {
                convertView = LayoutInflater.from(MainActivity.this).inflate(R.layout.item_email, parent, false);
            }
            JSONObject mail = filteredEmailList.get(position);

            TextView tvAvatar   = convertView.findViewById(R.id.tv_item_avatar);
            TextView tvSender   = convertView.findViewById(R.id.tv_item_sender);
            TextView tvTime     = convertView.findViewById(R.id.tv_item_date);
            TextView tvSubject  = convertView.findViewById(R.id.tv_item_subject);
            TextView tvSnippet  = convertView.findViewById(R.id.tv_item_snippet);
            TextView tvClip     = convertView.findViewById(R.id.tv_item_clip);
            View     dotUnread  = convertView.findViewById(R.id.view_unread_dot);

            String sender  = mail.optString("sender_name", mail.optString("sender_email", "?"));
            String subject = mail.optString("subject", "(Không có tiêu đề)");
            String snippet = mail.optString("snippet", "");
            String dateStr = mail.optString("date_str", "");
            boolean hasAtt = mail.optBoolean("has_attachments", false);
            boolean isUnread = mail.optInt("is_read", 0) == 0;

            tvSender.setText(sender);
            tvSender.setTextColor(isUnread ? Color.parseColor("#ECEEF2") : Color.parseColor("#9CA3B0"));
            tvSender.setTypeface(null, isUnread ? android.graphics.Typeface.BOLD : android.graphics.Typeface.NORMAL);
            tvSubject.setText(subject);
            tvSubject.setTextColor(isUnread ? Color.parseColor("#ECEEF2") : Color.parseColor("#6B7280"));
            tvSnippet.setText(snippet);
            tvTime.setText(dateStr.length() > 5 ? dateStr.substring(dateStr.length() - 5) : dateStr);
            tvClip.setVisibility(hasAtt ? View.VISIBLE : View.GONE);
            dotUnread.setVisibility(isUnread ? View.VISIBLE : View.GONE);

            // Avatar
            String firstChar = sender.length() > 0 ? sender.substring(0, 1).toUpperCase() : "U";
            tvAvatar.setText(firstChar);
            int colorIdx = Math.abs(sender.hashCode()) % AVATAR_COLORS.length;
            GradientDrawable bg = new GradientDrawable();
            bg.setShape(GradientDrawable.OVAL);
            bg.setColor(AVATAR_COLORS[colorIdx]);
            tvAvatar.setBackground(bg);

            // Row bg
            convertView.setBackgroundColor(isUnread ? Color.parseColor("#181B22") : Color.parseColor("#111318"));

            return convertView;
        }
    }
}
