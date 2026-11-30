/* ─── Audio helper ────────────────────────────────────────────────────────── */
function playNotificationSound() {
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = 'sine';
    osc.frequency.setValueAtTime(587.33, ctx.currentTime);
    osc.frequency.exponentialRampToValueAtTime(880, ctx.currentTime + 0.15);
    gain.gain.setValueAtTime(0.28, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.01, ctx.currentTime + 0.4);
    osc.connect(gain); gain.connect(ctx.destination);
    osc.start(); osc.stop(ctx.currentTime + 0.45);
  } catch (e) {}
}

/* ─── Helpers ────────────────────────────────────────────────────────────── */
function formatBytes(bytes, dec = 1) {
  if (!bytes || bytes === 0) return '0 B';
  const k = 1024, sizes = ['B','KB','MB','GB'];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  return parseFloat((bytes / Math.pow(k, i)).toFixed(dec)) + ' ' + sizes[i];
}

function formatRelativeTime(dateStr, timestamp) {
  if (!timestamp && dateStr) return dateStr;
  const diff = Math.floor(Date.now() / 1000) - timestamp;
  if (diff < 60) return 'Vừa xong';
  if (diff < 3600) return `${Math.floor(diff / 60)}m`;
  if (diff < 86400) return `${Math.floor(diff / 3600)}h`;
  if (diff < 172800) return 'Hôm qua';
  const d = new Date(timestamp * 1000);
  return `${d.getDate()}/${d.getMonth() + 1}`;
}

const AVATAR_COLORS = ['#4f46e5','#ef4444','#10b981','#8b5cf6','#f97316','#0284c7','#0d9488','#d97706'];
function getAvatarColor(name) {
  let h = 0;
  for (let i = 0; i < (name || '').length; i++) h = name.charCodeAt(i) + ((h << 5) - h);
  return AVATAR_COLORS[Math.abs(h) % AVATAR_COLORS.length];
}
function getAvatarInitials(name) {
  if (!name) return 'U';
  const c = name.trim();
  if (c.startsWith('【') || c.startsWith('[')) return c.slice(0, 2);
  return c.slice(0, 1).toUpperCase();
}

function showToast(msg, duration = 3500) {
  const t = document.getElementById('toast');
  t.textContent = msg;
  t.classList.remove('hidden');
  clearTimeout(t._timer);
  t._timer = setTimeout(() => t.classList.add('hidden'), duration);
}

function escapeHtml(str) {
  if (!str) return '';
  return String(str)
    .replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')
    .replace(/"/g,'&quot;').replace(/'/g,'&#039;');
}

function htmlToPlainText(html) {
  if (!html) return '';
  const tmp = document.createElement('div');
  tmp.innerHTML = html.replace(/<style[\s\S]*?<\/style>/gi, '').replace(/<script[\s\S]*?<\/script>/gi, '');
  return (tmp.textContent || tmp.innerText || '').replace(/\n{3,}/g, '\n\n').trim();
}

/* ─── Account Presets (IMAP / SMTP auto-fill) ────────────────────────────── */
const BUILTIN_PRESETS = {
  gmail:  { imap_host:'imap.gmail.com',         imap_port:993, imap_security:'SSL/TLS', smtp_host:'smtp.gmail.com',         smtp_port:587, smtp_security:'STARTTLS', help_text:'Bật 2FA → tạo App Password tại Google Account', help_url:'https://myaccount.google.com/apppasswords' },
  m365:   { imap_host:'outlook.office365.com',  imap_port:993, imap_security:'SSL/TLS', smtp_host:'smtp.office365.com',     smtp_port:587, smtp_security:'STARTTLS', help_text:'Tạo App Password tại Microsoft Account Security',  help_url:'https://account.microsoft.com/security' },
  yahoo:  { imap_host:'imap.mail.yahoo.com',    imap_port:993, imap_security:'SSL/TLS', smtp_host:'smtp.mail.yahoo.com',    smtp_port:587, smtp_security:'STARTTLS', help_text:'Tạo App Password trong Yahoo Account Security',    help_url:'https://login.yahoo.com/myaccount/security' },
  icloud: { imap_host:'imap.mail.me.com',       imap_port:993, imap_security:'SSL/TLS', smtp_host:'smtp.mail.me.com',       smtp_port:587, smtp_security:'STARTTLS', help_text:'Tạo App-Specific Password trong Apple ID',          help_url:'https://appleid.apple.com/account/manage' },
  zoho:   { imap_host:'imap.zoho.com',          imap_port:993, imap_security:'SSL/TLS', smtp_host:'smtp.zoho.com',          smtp_port:587, smtp_security:'STARTTLS', help_text:'Tạo App Specific Password trong Zoho Security',    help_url:'https://accounts.zoho.com/home#security/appspecificpwd' },
  custom: { imap_host:'',                       imap_port:993, imap_security:'SSL/TLS', smtp_host:'',                      smtp_port:587, smtp_security:'STARTTLS', help_text:'Nhập thủ công thông tin máy chủ IMAP/SMTP',       help_url:'' }
};

/* ─── App State ──────────────────────────────────────────────────────────── */
const state = {
  currentFilter: 'all',
  searchQuery: '',
  selectedUid: null,
  currentDetail: null,
  emails: [],
  drafts: [],
  account: null,
  isSyncing: false,
  currentAccountType: 'gmail',
  theme: localStorage.getItem('aerion_theme') || 'dark',
  readerDarkMode: false, // Mặc định nền giấy trắng như Outlook để mọi mail HTML luôn rõ nét
  composeAttachments: [],
  settings: {
    theme: localStorage.getItem('aerion_theme') || 'dark',
    sound_enabled: true,
    flash_taskbar: true,
    check_interval: 20
  }
};

/* ─── DOM refs ───────────────────────────────────────────────────────────── */
const $ = id => document.getElementById(id);
const loginScreen         = $('login-screen');
const mainScreen          = $('main-screen');
const loginForm           = $('login-form');
const btnLogin            = $('btn-login');
const loginError          = $('login-error');
const inputPassword       = $('input-password');
const btnTogglePw         = $('btn-toggle-pw');

const accTypeBtns         = document.querySelectorAll('.acc-type-btn');
const helpBanner          = $('apppw-help-banner');
const helpText            = $('apppw-help-text');
const helpLink            = $('apppw-help-link');

const smtpSection         = $('smtp-section');
const smtpToggle          = $('smtp-toggle-btn');

const btnComposeSync      = $('btn-compose-sync');
const sidebarAccountEmail = $('sidebar-account-email');
const sidebarDeviceCount  = $('sidebar-device-count');
const lastSyncText        = $('last-sync-text');
const sidebarSyncIcon     = $('sidebar-sync-icon');
const badgeUnread         = $('badge-unread');
const badgeTotal          = $('badge-total');
const badgeStarred        = $('badge-starred');
const badgeDrafts         = $('badge-drafts');
const unreadCountLabel    = $('unread-count-label');
const currentFolderTitle  = $('current-folder-title');
const mailListContainer   = $('mail-list');
const detailEmpty         = $('detail-empty');
const detailContent       = $('detail-content');
const detailSubject       = $('detail-subject');
const detailSenderAvatar  = $('detail-sender-avatar');
const detailSenderName    = $('detail-sender-name');
const detailSenderEmail   = $('detail-sender-email');
const detailRecipient     = $('detail-recipient');
const detailDate          = $('detail-date');
const detailStar          = $('detail-star');
const attachmentsSection  = $('attachments-section');
const attachmentsCountTitle = $('attachments-count-title');
const attachmentsList     = $('attachments-list');
const emailBodyIframe     = $('email-body-iframe');
const androidModal        = $('android-modal');
const composeModal        = $('compose-modal');

/* ─── Theme System (Dark / Light) ────────────────────────────────────────── */
function applyTheme(theme, persist = true) {
  const t = theme === 'light' ? 'light' : 'dark';
  state.theme = t;
  state.settings.theme = t;
  document.documentElement.setAttribute('data-theme', t);
  localStorage.setItem('aerion_theme', t);

  // Update sun/moon icons on all theme toggle buttons
  document.querySelectorAll('.btn-theme-icon').forEach(btn => {
    const sun = btn.querySelector('.icon-sun');
    const moon = btn.querySelector('.icon-moon');
    if (sun && moon) {
      sun.classList.toggle('hidden', t !== 'dark');
      moon.classList.toggle('hidden', t === 'dark');
    }
  });

  // Update segmented control in settings modal
  document.querySelectorAll('.theme-seg-btn').forEach(btn => {
    btn.classList.toggle('active', btn.dataset.themeChoice === t);
  });

  if (persist && window.pywebview?.api?.save_app_settings) {
    window.pywebview.api.save_app_settings({ theme: t }).catch(() => {});
  }

  // Re-render plain-text mail if currently open
  if (state.currentDetail && !state.currentDetail.html_body) {
    renderEmailBody(state.currentDetail);
  }
}

applyTheme(state.theme, false);

$('btn-theme-toggle')?.addEventListener('click', () => {
  applyTheme(state.theme === 'dark' ? 'light' : 'dark', true);
});
$('btn-theme-login')?.addEventListener('click', () => {
  applyTheme(state.theme === 'dark' ? 'light' : 'dark', true);
});
document.querySelectorAll('.theme-seg-btn').forEach(btn => {
  btn.addEventListener('click', () => applyTheme(btn.dataset.themeChoice, true));
});

/* ─── Window Controls & Frameless Drag Protection ────────────────────────── */
document.querySelectorAll('[data-win-action]').forEach(btn => {
  btn.addEventListener('click', async e => {
    e.stopPropagation();
    const action = btn.dataset.winAction;
    if (!window.pywebview?.api) return;
    if (action === 'minimize') {
      await window.pywebview.api.window_minimize();
    } else if (action === 'maximize') {
      await window.pywebview.api.window_toggle_maximize();
    } else if (action === 'close') {
      await window.pywebview.api.minimize_to_tray();
    }
  });
});

// Ngăn vùng kéo cửa sổ (.pywebview-drag-region) cướp sự kiện chuột của nút/input
document.querySelectorAll('.pywebview-drag-region').forEach(region => {
  region.addEventListener('mousedown', e => {
    if (e.target.closest('button, input, select, textarea, a, .window-controls, .search-inline')) {
      e.stopPropagation();
    }
  }, true);

  region.addEventListener('dblclick', e => {
    if (e.target.closest('button, input, select, textarea, a, .window-controls, .search-inline')) return;
    window.pywebview?.api?.window_toggle_maximize?.();
  });
});

/* ─── Account Type Selector ──────────────────────────────────────────────── */
accTypeBtns.forEach(btn => {
  btn.addEventListener('click', () => {
    accTypeBtns.forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    const type = btn.dataset.type;
    state.currentAccountType = type;
    applyPreset(type);
  });
});

function applyPreset(type) {
  const p = BUILTIN_PRESETS[type] || BUILTIN_PRESETS.custom;
  const isCustom = type === 'custom';

  $('server-fields-wrap').style.opacity = isCustom ? '1' : '0.85';

  if (!isCustom || !$('input-host').value) {
    if (p.imap_host) $('input-host').value = p.imap_host;
    $('input-port').value = p.imap_port;
    $('input-security').value = p.imap_security;
  }

  if (!isCustom) {
    $('input-smtp-host').value = p.smtp_host;
    $('input-smtp-port').value = p.smtp_port;
    $('input-smtp-security').value = p.smtp_security;
  }

  if (!isCustom && p.help_text) {
    helpText.textContent = p.help_text;
    helpLink.dataset.url = p.help_url || '';
    helpLink.style.display = p.help_url ? 'inline' : 'none';
    helpBanner.classList.remove('hidden');
  } else {
    helpBanner.classList.add('hidden');
  }
}

helpLink?.addEventListener('click', e => {
  e.preventDefault();
  const url = helpLink.dataset.url;
  if (url && window.pywebview?.api?.open_external_url) {
    window.pywebview.api.open_external_url(url);
  }
});

btnTogglePw.addEventListener('click', () => {
  const isPass = inputPassword.type === 'password';
  inputPassword.type = isPass ? 'text' : 'password';
  btnTogglePw.innerHTML = isPass
    ? `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24"></path><line x1="1" y1="1" x2="23" y2="23"></line></svg>`
    : `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"></path><circle cx="12" cy="12" r="3"></circle></svg>`;
});

smtpToggle.addEventListener('click', () => {
  smtpSection.classList.toggle('open');
});

/* ─── Screen Management ──────────────────────────────────────────────────── */
function showScreen(name) {
  loginScreen.classList.remove('active');
  mainScreen.classList.remove('active');
  if (name === 'login') loginScreen.classList.add('active');
  else mainScreen.classList.add('active');
}

/* ─── Init (single-run guard) ────────────────────────────────────────────── */
let _appInitialized = false;
async function initApp() {
  if (_appInitialized || !window.pywebview?.api) return;
  _appInitialized = true;
  await loadAppSettings();
  await checkAutoLogin();
  setupNetworkPolling();
}

window.addEventListener('pywebviewready', initApp);
if (window.pywebview && window.pywebview.api) {
  initApp();
}
applyPreset('gmail');

async function loadAppSettings() {
  if (!window.pywebview?.api?.get_app_settings) return;
  try {
    const s = await window.pywebview.api.get_app_settings();
    state.settings = s;
    applyTheme(s.theme || 'dark', false);
    $('setting-flash-taskbar').checked = !!s.flash_taskbar;
    $('setting-sound-enabled').checked = !!s.sound_enabled;
    $('setting-check-interval').value = String(s.check_interval || 20);
  } catch (e) {}
}

async function checkAutoLogin() {
  if (!window.pywebview?.api) return;
  try {
    const saved = await window.pywebview.api.get_saved_account();
    if (saved) {
      $('input-host').value = saved.host || '';
      $('input-port').value = saved.port || 993;
      $('input-security').value = saved.security || 'SSL/TLS';
      $('input-username').value = saved.username || '';
      $('input-smtp-host').value = saved.smtp_host || '';
      $('input-smtp-port').value = saved.smtp_port || 587;
      $('input-smtp-security').value = saved.smtp_security || 'STARTTLS';
      if (saved.password) inputPassword.value = saved.password;

      const atype = saved.account_type || 'custom';
      state.currentAccountType = atype;
      accTypeBtns.forEach(b => b.classList.toggle('active', b.dataset.type === atype));
      helpBanner.classList.add('hidden');

      if (saved.auto_login && saved.password) {
        performLogin(saved.host, saved.port, saved.username, saved.password, saved.security,
                     true, atype, saved.smtp_host, saved.smtp_port, saved.smtp_security);
      }
    }
  } catch (e) { console.error('checkAutoLogin error:', e); }
}

/* ─── Login ──────────────────────────────────────────────────────────────── */
loginForm.addEventListener('submit', async e => {
  e.preventDefault();
  const host     = $('input-host').value.trim();
  const port     = parseInt($('input-port').value, 10);
  const security = $('input-security').value;
  const username = $('input-username').value.trim();
  const password = inputPassword.value;
  const remember = $('remember-me').checked;
  const smtpHost = $('input-smtp-host').value.trim();
  const smtpPort = parseInt($('input-smtp-port').value, 10);
  const smtpSec  = $('input-smtp-security').value;
  await performLogin(host, port, username, password, security, remember,
                     state.currentAccountType, smtpHost, smtpPort, smtpSec);
});

async function performLogin(host, port, username, password, security, remember,
                             accountType='custom', smtpHost='', smtpPort=587, smtpSec='STARTTLS') {
  loginError.classList.add('hidden');
  btnLogin.disabled = true;
  btnLogin.querySelector('.btn-text').textContent = 'Đang kết nối...';
  btnLogin.querySelector('.spinner').classList.remove('hidden');
  try {
    if (!window.pywebview?.api) throw new Error('pywebview chưa sẵn sàng');
    const res = await window.pywebview.api.login(
      host, port, username, password, security, remember,
      accountType, smtpHost, smtpPort, smtpSec
    );
    if (res.success) {
      state.account = { host, port, username, security, accountType, smtpHost, smtpPort, smtpSec };
      showMainScreen(username);
    } else {
      loginError.textContent = res.message || 'Đăng nhập thất bại.';
      loginError.classList.remove('hidden');
    }
  } catch (err) {
    loginError.textContent = 'Lỗi: ' + err.message;
    loginError.classList.remove('hidden');
  } finally {
    btnLogin.disabled = false;
    btnLogin.querySelector('.btn-text').textContent = 'Đăng Nhập & Đồng Bộ';
    btnLogin.querySelector('.spinner').classList.add('hidden');
  }
}

function showMainScreen(email) {
  showScreen('main');
  sidebarAccountEmail.textContent = email;
  refreshEmailsList();
  updateStats();
  updateNetworkStatus();
  refreshDrafts();
}

/* ─── Email List ─────────────────────────────────────────────────────────── */
async function refreshEmailsList() {
  if (!window.pywebview?.api) return;
  try {
    if (state.currentFilter === 'drafts') {
      await refreshDrafts(true);
      return;
    }
    const emails = await window.pywebview.api.get_emails(state.currentFilter, state.searchQuery);
    state.emails = emails || [];
    renderEmailsList();
  } catch (e) { console.error('refreshEmailsList:', e); }
}

async function refreshDrafts(renderIntoList = false) {
  if (!window.pywebview?.api) return;
  try {
    const drafts = await window.pywebview.api.get_drafts();
    state.drafts = drafts || [];
    const count = state.drafts.length;
    badgeDrafts.textContent = count;
    badgeDrafts.classList.toggle('hidden', count === 0);
    if (renderIntoList) renderDraftsList();
  } catch (e) {}
}

async function updateStats() {
  if (!window.pywebview?.api) return;
  try {
    const stats = await window.pywebview.api.get_stats();
    badgeTotal.textContent = stats.total || 0;
    badgeUnread.textContent = stats.unread || 0;
    badgeStarred.textContent = stats.starred || 0;
    unreadCountLabel.textContent = stats.unread ? `(${stats.unread} chưa đọc)` : '';
    badgeTotal.classList.toggle('hidden', !stats.total);
    badgeStarred.classList.toggle('hidden', !stats.starred);
  } catch (e) {}
}

/* ─── Render Email Cards ─────────────────────────────────────────────────── */
function renderEmailsList() {
  mailListContainer.innerHTML = '';
  if (!state.emails.length) {
    mailListContainer.innerHTML = '<div class="empty-list-notice"><p>Không có email nào.</p></div>';
    return;
  }
  const frag = document.createDocumentFragment();
  state.emails.forEach(mail => {
    const card = document.createElement('div');
    const isSelected = state.selectedUid === mail.uid;
    card.className = `aerion-mail-card ${mail.is_read ? '' : 'unread'} ${isSelected ? 'selected' : ''}`;
    card.dataset.uid = mail.uid;

    const sender = mail.sender_name || mail.sender_email;
    const avatarColor = getAvatarColor(sender);
    const initials = getAvatarInitials(sender);
    const relTime = formatRelativeTime(mail.date_str, mail.timestamp);
    const clip = mail.has_attachments
      ? `<span class="att-clip-icon" title="Có tệp đính kèm"><svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21.44 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48"/></svg></span>`
      : '';
    const starredCls = mail.is_starred ? 'starred' : '';
    const starChar = mail.is_starred ? '★' : '☆';

    card.innerHTML = `
      <div class="card-avatar-wrap">
        <div class="aerion-avatar" style="background:${avatarColor}">${escapeHtml(initials)}</div>
      </div>
      <div class="card-main-content">
        <div class="card-row-1">
          <div class="sender-name-box">
            <span class="card-sender">${escapeHtml(sender)}</span>${clip}
          </div>
          <div class="card-time-star">
            <span class="card-date">${escapeHtml(relTime)}</span>
            <span class="card-star ${starredCls}" title="Gắn sao">${starChar}</span>
          </div>
        </div>
        <div class="card-subject">${escapeHtml(mail.subject)}</div>
        <div class="card-snippet">${escapeHtml(mail.snippet || '')}</div>
      </div>`;

    card.querySelector('.card-star').addEventListener('click', e => {
      e.stopPropagation();
      toggleStarEmail(mail.uid);
    });
    card.addEventListener('click', () => selectEmail(mail.uid));
    frag.appendChild(card);
  });
  mailListContainer.appendChild(frag);
}

function renderDraftsList() {
  mailListContainer.innerHTML = '';
  if (!state.drafts.length) {
    mailListContainer.innerHTML = '<div class="empty-list-notice"><p>Chưa có thư nháp nào.</p></div>';
    return;
  }
  const frag = document.createDocumentFragment();
  state.drafts.forEach(d => {
    const card = document.createElement('div');
    card.className = 'aerion-mail-card';
    card.innerHTML = `
      <div class="card-avatar-wrap">
        <div class="aerion-avatar" style="background:#64748b"><svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 20h9"/><path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z"/></svg></div>
      </div>
      <div class="card-main-content">
        <div class="card-row-1">
          <div class="sender-name-box"><span class="card-sender">${escapeHtml(d.to_email || '(Không có người nhận)')}</span></div>
          <div class="card-time-star"><span class="card-date">${escapeHtml(d.updated_at ? d.updated_at.slice(0,10) : '')}</span></div>
        </div>
        <div class="card-subject">${escapeHtml(d.subject || '(Không có tiêu đề)')}</div>
        <div class="card-snippet">${escapeHtml(d.body_text ? d.body_text.slice(0,80) : '')}</div>
      </div>`;
    card.addEventListener('click', () => openCompose({ to: d.to_email, cc: d.cc_email, subject: d.subject, body: d.body_text, draft_id: d.id }));
    frag.appendChild(card);
  });
  mailListContainer.appendChild(frag);
}

/* ─── Email Content Rendering & Contrast Auto-Fixer ──────────────────────── */
function parseRgba(colorStr) {
  if (!colorStr) return null;
  const m = colorStr.match(/rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)(?:\s*,\s*([\d.]+))?\s*\)/i);
  if (!m) return null;
  return {
    r: parseInt(m[1], 10),
    g: parseInt(m[2], 10),
    b: parseInt(m[3], 10),
    a: m[4] !== undefined ? parseFloat(m[4]) : 1
  };
}

function relativeLuminance(rgb) {
  const ch = [rgb.r, rgb.g, rgb.b].map(v => {
    const s = v / 255;
    return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
  });
  return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2];
}

function contrastRatio(l1, l2) {
  const hi = Math.max(l1, l2), lo = Math.min(l1, l2);
  return (hi + 0.05) / (lo + 0.05);
}

function getEffectiveBackground(el, fallbackRgb) {
  let cur = el;
  const layers = [];
  while (cur && cur.nodeType === 1) {
    const bg = parseRgba(cur.ownerDocument.defaultView.getComputedStyle(cur).backgroundColor);
    if (bg && bg.a > 0.02) {
      layers.push(bg);
      if (bg.a >= 0.98) break;
    }
    cur = cur.parentElement;
  }
  let res = { ...fallbackRgb };
  for (let i = layers.length - 1; i >= 0; i--) {
    const fg = layers[i];
    const a = fg.a;
    res = {
      r: Math.round(fg.r * a + res.r * (1 - a)),
      g: Math.round(fg.g * a + res.g * (1 - a)),
      b: Math.round(fg.b * a + res.b * (1 - a)),
      a: 1
    };
  }
  return res;
}

function fixIframeContrastAndLinks(doc, isDarkCanvas) {
  if (!doc || !doc.body) return;
  const win = doc.defaultView;
  const fallbackRgb = isDarkCanvas ? { r: 15, g: 23, b: 42, a: 1 } : { r: 255, g: 255, b: 255, a: 1 };

  // 1. Sửa tương phản màu chữ vs màu nền thực tế (tránh chữ trắng trên nền trắng hoặc chữ đen trên nền đen)
  const walker = doc.createTreeWalker(doc.body, NodeFilter.SHOW_TEXT, null);
  const touched = new Set();
  let node;
  while ((node = walker.nextNode())) {
    if (!node.nodeValue || !node.nodeValue.trim()) continue;
    const el = node.parentElement;
    if (!el || touched.has(el)) continue;
    touched.add(el);

    const tag = el.tagName;
    if (tag === 'STYLE' || tag === 'SCRIPT' || tag === 'NOSCRIPT') continue;

    const cs = win.getComputedStyle(el);
    const fg = parseRgba(cs.color);
    if (!fg) continue;
    const bg = getEffectiveBackground(el, fallbackRgb);

    const fgLum = relativeLuminance(fg);
    const bgLum = relativeLuminance(bg);
    const ratio = contrastRatio(fgLum, bgLum);

    if (ratio < 2.8) {
      const isBgLight = bgLum > 0.42;
      const isLink = !!el.closest('a');
      const safeColor = isLink
        ? (isBgLight ? '#1d4ed8' : '#93c5fd')
        : (isBgLight ? '#1e293b' : '#f1f5f9');
      el.style.setProperty('color', safeColor, 'important');
    }
  }

  // 2. Mở link trong trình duyệt hệ thống thay vì điều hướng trong iframe
  doc.querySelectorAll('a[href]').forEach(a => {
    a.addEventListener('click', e => {
      e.preventDefault();
      const href = a.getAttribute('href') || '';
      if (href.startsWith('mailto:')) {
        openCompose({ to: href.slice(7).split('?')[0] });
      } else if (href.startsWith('http://') || href.startsWith('https://')) {
        window.pywebview?.api?.open_external_url?.(href);
      }
    });
  });
}

function updateReaderBgButton() {
  const icon = $('reader-bg-icon');
  const label = $('reader-bg-label');
  if (!icon || !label) return;
  icon.classList.toggle('is-dark', !!state.readerDarkMode);
  label.textContent = state.readerDarkMode ? 'Nền tối' : 'Nền sáng';
}

function renderEmailBody(detail) {
  updateReaderBgButton();
  if (!detail) return;

  if (detail.html_body) {
    const isDark = state.readerDarkMode;
    emailBodyIframe.classList.toggle('reader-dark', isDark);
    const baseStyle = isDark
      ? `<style>
          html, body { background-color: #0f172a; color: #e2e8f0; color-scheme: dark; margin: 0; padding: 20px 24px; font-family: 'Inter','Segoe UI',Arial,sans-serif; font-size: 14px; line-height: 1.6; word-break: break-word; overflow-wrap: anywhere; }
          a { color: #60a5fa; }
          img { max-width: 100%; height: auto; }
          table { max-width: 100%; }
          pre { white-space: pre-wrap; word-break: break-word; }
         </style>`
      : `<style>
          html, body { background-color: #ffffff; color: #1e293b; color-scheme: light; margin: 0; padding: 20px 24px; font-family: 'Inter','Segoe UI',Arial,sans-serif; font-size: 14px; line-height: 1.6; word-break: break-word; overflow-wrap: anywhere; }
          a { color: #2563eb; }
          img { max-width: 100%; height: auto; }
          table { max-width: 100%; }
          pre { white-space: pre-wrap; word-break: break-word; }
         </style>`;

    emailBodyIframe.onload = () => {
      try {
        fixIframeContrastAndLinks(emailBodyIframe.contentDocument, isDark);
      } catch (e) {}
    };
    emailBodyIframe.srcdoc = `<!DOCTYPE html><html><head><meta charset="utf-8">${baseStyle}</head><body>${detail.html_body}</body></html>`;
  } else if (detail.text_body) {
    const isDark = state.readerDarkMode || state.theme === 'dark';
    emailBodyIframe.classList.toggle('reader-dark', isDark);
    emailBodyIframe.onload = null;
    const bg = isDark ? '#0f172a' : '#ffffff';
    const fg = isDark ? '#e2e8f0' : '#1e293b';
    emailBodyIframe.srcdoc = `<!DOCTYPE html><html><head><meta charset="utf-8"></head><body style="margin:0;background:${bg};color:${fg}"><pre style="font-family:'Inter','Segoe UI',sans-serif;white-space:pre-wrap;word-break:break-word;padding:22px 24px;font-size:14px;line-height:1.7;margin:0">${escapeHtml(detail.text_body)}</pre></body></html>`;
  } else {
    const isDark = state.theme === 'dark';
    emailBodyIframe.classList.toggle('reader-dark', isDark);
    emailBodyIframe.onload = null;
    emailBodyIframe.srcdoc = `<div style="color:#64748b;padding:30px;font-family:sans-serif">Không có nội dung.</div>`;
  }
}

$('btn-reader-bg-toggle')?.addEventListener('click', () => {
  state.readerDarkMode = !state.readerDarkMode;
  if (state.currentDetail) renderEmailBody(state.currentDetail);
  else updateReaderBgButton();
});

/* ─── Select Email & Star / Read State ───────────────────────────────────── */
async function selectEmail(uid) {
  state.selectedUid = uid;
  document.querySelectorAll('.aerion-mail-card').forEach(c =>
    c.classList.toggle('selected', parseInt(c.dataset.uid, 10) === uid));

  detailEmpty.classList.add('hidden');
  detailContent.classList.remove('hidden');
  detailSubject.textContent = 'Đang tải...';
  emailBodyIframe.onload = null;
  emailBodyIframe.srcdoc = `<div style="padding:20px;color:#64748b;font-family:sans-serif">Đang tải nội dung...</div>`;
  attachmentsSection.classList.add('hidden');

  try {
    const detail = await window.pywebview.api.get_email_detail(uid);
    if (!detail) { detailSubject.textContent = '(Không tìm thấy)'; return; }

    state.currentDetail = detail;
    const senderName = detail.sender_name || detail.sender_email;
    detailSubject.textContent = detail.subject || '(Không có tiêu đề)';
    detailSenderName.textContent = senderName;
    detailSenderEmail.textContent = `<${detail.sender_email}>`;
    detailSenderAvatar.textContent = getAvatarInitials(senderName);
    detailSenderAvatar.style.backgroundColor = getAvatarColor(senderName);
    detailRecipient.textContent = detail.recipient || 'Tôi';
    detailDate.textContent = detail.date_str;

    // Star UI
    const mailItem = state.emails.find(m => m.uid === uid);
    const isStarred = !!(detail.is_starred || mailItem?.is_starred);
    detailStar.textContent = isStarred ? '★' : '☆';
    detailStar.classList.toggle('starred', isStarred);

    // Attachments
    const atts = detail.attachments || [];
    if (atts.length) {
      attachmentsSection.classList.remove('hidden');
      attachmentsCountTitle.textContent = atts.length;
      attachmentsList.innerHTML = '';
      atts.forEach(att => {
        const chip = document.createElement('div');
        chip.className = 'att-chip-item';
        chip.innerHTML = `<span class="att-clip-icon"><svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21.44 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48"/></svg></span><span class="att-chip-name" title="${escapeHtml(att.filename)}">${escapeHtml(att.filename)}</span><span class="att-chip-size">${formatBytes(att.size)}</span><button class="btn-att-dl">Tải về</button>`;
        chip.querySelector('.btn-att-dl').addEventListener('click', () => downloadAttachment(uid, att.filename));
        attachmentsList.appendChild(chip);
      });
    } else {
      attachmentsSection.classList.add('hidden');
    }

    // Body
    renderEmailBody(detail);

    // Cập nhật trạng thái đã đọc ngay cả trong bộ nhớ state.emails và DOM
    if (mailItem) mailItem.is_read = 1;
    const card = document.querySelector(`.aerion-mail-card[data-uid="${uid}"]`);
    if (card?.classList.contains('unread')) {
      card.classList.remove('unread');
    }
    updateStats();
  } catch (e) { console.error('selectEmail error:', e); }
}

async function toggleStarEmail(uid) {
  if (!window.pywebview?.api?.toggle_star) return;
  try {
    const res = await window.pywebview.api.toggle_star(uid);
    const starred = !!res.is_starred;
    const mail = state.emails.find(m => m.uid === uid);
    if (mail) mail.is_starred = starred ? 1 : 0;
    if (state.currentDetail && state.currentDetail.uid === uid) {
      state.currentDetail.is_starred = starred ? 1 : 0;
      detailStar.textContent = starred ? '★' : '☆';
      detailStar.classList.toggle('starred', starred);
    }
    const cardStar = document.querySelector(`.aerion-mail-card[data-uid="${uid}"] .card-star`);
    if (cardStar) {
      cardStar.textContent = starred ? '★' : '☆';
      cardStar.classList.toggle('starred', starred);
    }
    updateStats();
    if (state.currentFilter === 'starred' && !starred) {
      refreshEmailsList();
    }
  } catch (e) {}
}

detailStar?.addEventListener('click', () => {
  if (state.selectedUid) toggleStarEmail(state.selectedUid);
});

/* ─── Download Attachment ────────────────────────────────────────────────── */
async function downloadAttachment(uid, filename) {
  showToast(`📥 Đang tải "${filename}"...`);
  try {
    const res = await window.pywebview.api.download_attachment(uid, filename);
    if (res.success) showToast(`✅ Đã lưu: ${res.path}`, 6000);
    else showToast(`❌ Lỗi: ${res.message}`);
  } catch (e) { showToast(`❌ Lỗi: ${e.message}`); }
}

/* ─── Sync ───────────────────────────────────────────────────────────────── */
async function triggerSync() {
  if (state.isSyncing) return;
  state.isSyncing = true;
  sidebarSyncIcon.classList.add('spin-icon');
  btnComposeSync.disabled = true;
  try {
    const res = await window.pywebview.api.sync_now();
    if (res.status === 'ok') {
      showToast(`🔄 Đồng bộ xong! ${res.new_count} thư mới.`);
      await refreshEmailsList();
      await updateStats();
      lastSyncText.textContent = `Đồng bộ lúc ${new Date().toLocaleTimeString()}`;
    } else {
      showToast(`ℹ️ ${res.message}`);
    }
  } catch (e) { showToast(`Lỗi: ${e.message}`); }
  finally {
    state.isSyncing = false;
    sidebarSyncIcon.classList.remove('spin-icon');
    btnComposeSync.disabled = false;
  }
}

btnComposeSync.addEventListener('click', triggerSync);
$('tb-refresh').addEventListener('click', triggerSync);
$('topbar-search').addEventListener('input', e => {
  state.searchQuery = e.target.value.trim();
  const listSearch = $('mail-search-input');
  if (listSearch && listSearch.value !== e.target.value) listSearch.value = e.target.value;
  refreshEmailsList();
});

/* ─── Folder navigation ──────────────────────────────────────────────────── */
const folderTitles = {
  all: 'Hộp thư đến',
  unread: 'Chưa đọc',
  starred: 'Đã gắn sao',
  attachments: 'Tệp đính kèm',
  drafts: 'Thư nháp'
};
document.querySelectorAll('.folder-item').forEach(el => {
  el.addEventListener('click', () => {
    document.querySelectorAll('.folder-item').forEach(f => f.classList.remove('active'));
    el.classList.add('active');
    state.currentFilter = el.dataset.filter;
    currentFolderTitle.textContent = folderTitles[state.currentFilter] || state.currentFilter;
    refreshEmailsList();
  });
});

/* ─── Search bar (list panel) ────────────────────────────────────────────── */
$('tb-search-toggle').addEventListener('click', () => {
  const bar = $('search-bar-row');
  bar.classList.toggle('hidden');
  if (!bar.classList.contains('hidden')) $('mail-search-input').focus();
});
$('mail-search-input').addEventListener('input', e => {
  state.searchQuery = e.target.value.trim();
  const topSearch = $('topbar-search');
  if (topSearch && topSearch.value !== e.target.value) topSearch.value = e.target.value;
  refreshEmailsList();
});
$('btn-clear-search').addEventListener('click', () => {
  $('mail-search-input').value = '';
  $('topbar-search').value = '';
  state.searchQuery = '';
  $('search-bar-row').classList.add('hidden');
  refreshEmailsList();
});

/* ─── Reader Actions ─────────────────────────────────────────────────────── */
function buildQuotedBody(detail) {
  if (!detail) return '';
  const bodyTxt = detail.text_body || htmlToPlainText(detail.html_body || '');
  const trimmed = bodyTxt.slice(0, 4000);
  return `\n\n--- Thư gốc ---\nTừ: ${detail.sender_name || ''} <${detail.sender_email || ''}>\nNgày: ${detail.date_str || ''}\nTiêu đề: ${detail.subject || ''}\n\n${trimmed}`;
}

$('btn-reader-reply').addEventListener('click', () => {
  if (!state.selectedUid) return;
  const mail = state.currentDetail || state.emails.find(m => m.uid === state.selectedUid);
  if (mail) {
    const subj = /^re:/i.test(mail.subject || '') ? mail.subject : `Re: ${mail.subject || ''}`;
    openCompose({
      to: mail.sender_email,
      subject: subj,
      body: buildQuotedBody(state.currentDetail)
    });
  }
});

$('btn-reader-forward').addEventListener('click', () => {
  if (!state.selectedUid) return;
  const mail = state.currentDetail || state.emails.find(m => m.uid === state.selectedUid);
  if (mail) {
    const subj = /^fwd:/i.test(mail.subject || '') ? mail.subject : `Fwd: ${mail.subject || ''}`;
    openCompose({
      subject: subj,
      body: buildQuotedBody(state.currentDetail)
    });
  }
});

$('btn-reader-unread')?.addEventListener('click', async () => {
  if (!state.selectedUid) return;
  const uid = state.selectedUid;
  try {
    await window.pywebview.api.mark_email_read(uid, false);
    const mail = state.emails.find(m => m.uid === uid);
    if (mail) mail.is_read = 0;
    const card = document.querySelector(`.aerion-mail-card[data-uid="${uid}"]`);
    if (card) card.classList.add('unread');
    updateStats();
    showToast('📩 Đã đánh dấu là chưa đọc.');
  } catch (e) { showToast('Lỗi: ' + e.message); }
});

$('btn-reader-delete').addEventListener('click', async () => {
  if (!state.selectedUid) return;
  if (!confirm('Xóa email này khỏi danh sách cục bộ?')) return;
  try {
    await window.pywebview.api.delete_email(state.selectedUid);
    state.emails = state.emails.filter(m => m.uid !== state.selectedUid);
    state.selectedUid = null;
    state.currentDetail = null;
    detailContent.classList.add('hidden');
    detailEmpty.classList.remove('hidden');
    renderEmailsList();
    updateStats();
    showToast('🗑️ Đã xóa email.');
  } catch(e) { showToast('Lỗi xóa: ' + e.message); }
});

$('tb-mark-all-read').addEventListener('click', async () => {
  try {
    await window.pywebview.api.mark_all_read();
    state.emails.forEach(m => { m.is_read = 1; });
    renderEmailsList();
    await updateStats();
    showToast('✅ Đã đánh dấu tất cả là đã đọc.');
  } catch(e) { showToast('Lỗi: ' + e.message); }
});

/* ─── Android / Settings Modal ───────────────────────────────────────────── */
function openAndroidModal(defaultTab = 'android') {
  androidModal.classList.remove('hidden');
  document.querySelectorAll('.modal-tab').forEach(t => t.classList.toggle('active', t.dataset.tab === defaultTab));
  document.querySelectorAll('.modal-tab-content').forEach(c => c.classList.toggle('active', c.id === `modal-tab-${defaultTab}`));
  updateNetworkStatus();
  updateAccountInfo();
  loadAppSettings();
}
$('btn-open-android-modal').addEventListener('click', () => openAndroidModal('android'));
$('btn-open-settings').addEventListener('click', () => openAndroidModal('general'));
$('btn-close-modal').addEventListener('click', () => androidModal.classList.add('hidden'));
androidModal.addEventListener('click', e => { if (e.target === androidModal) androidModal.classList.add('hidden'); });

document.querySelectorAll('.modal-tab').forEach(tab => {
  tab.addEventListener('click', () => {
    const target = tab.dataset.tab;
    document.querySelectorAll('.modal-tab').forEach(t => t.classList.remove('active'));
    document.querySelectorAll('.modal-tab-content').forEach(c => c.classList.remove('active'));
    tab.classList.add('active');
    $(`modal-tab-${target}`)?.classList.add('active');
  });
});

// Settings controls
$('setting-flash-taskbar')?.addEventListener('change', async e => {
  const val = e.target.checked;
  state.settings.flash_taskbar = val;
  await window.pywebview?.api?.save_app_settings?.({ flash_taskbar: val });
  showToast(val ? '🔦 Đã bật chớp icon Taskbar khi có thư mới' : 'Đã tắt chớp icon Taskbar');
});

$('setting-sound-enabled')?.addEventListener('change', async e => {
  const val = e.target.checked;
  state.settings.sound_enabled = val;
  await window.pywebview?.api?.save_app_settings?.({ sound_enabled: val });
  showToast(val ? '🔔 Đã bật âm thanh thông báo' : '🔕 Đã tắt âm thanh thông báo');
});

$('setting-check-interval')?.addEventListener('change', async e => {
  const sec = parseInt(e.target.value, 10);
  state.settings.check_interval = sec;
  await window.pywebview?.api?.save_app_settings?.({ check_interval: sec });
  showToast(`⏱️ Chu kỳ kiểm tra thư mới: ${sec} giây`);
});

$('btn-quit-app')?.addEventListener('click', async () => {
  if (confirm('Thoát hoàn toàn ứng dụng? (Bạn sẽ không nhận được thông báo mail chạy ngầm)')) {
    await window.pywebview?.api?.quit_app?.();
  }
});

$('btn-copy-ip').addEventListener('click', () => {
  const ip = $('modal-lan-ip').textContent;
  navigator.clipboard?.writeText(ip);
  showToast('📋 Đã sao chép IP!');
});
$('btn-test-notify').addEventListener('click', async () => {
  try {
    const res = await window.pywebview.api.test_notify_android();
    showToast(`🔔 Đã gửi tới ${res.notified_clients} điện thoại!`);
  } catch (e) { showToast('Lỗi: ' + e.message); }
});
$('btn-logout').addEventListener('click', async () => {
  if (confirm('Đăng xuất tài khoản khỏi máy tính này?')) {
    await window.pywebview.api.logout();
    androidModal.classList.add('hidden');
    state.selectedUid = null;
    state.currentDetail = null;
    state.emails = [];
    showScreen('login');
  }
});

async function updateNetworkStatus() {
  if (!window.pywebview?.api) return;
  try {
    const info = await window.pywebview.api.get_network_info();
    if (info) {
      $('modal-lan-ip').textContent = info.local_ip || '127.0.0.1';
      $('modal-pc-name').textContent = info.pc_name || 'PC';
      $('modal-clients-count').textContent = `${info.connected_devices || 0} thiết bị kết nối`;
      sidebarDeviceCount.textContent = `${info.connected_devices || 0} thiết bị`;
    }
  } catch (e) {}
}

async function updateAccountInfo() {
  if (!window.pywebview?.api) return;
  try {
    const acc = await window.pywebview.api.get_saved_account();
    if (acc) {
      const typeLabels = { gmail:'Gmail', m365:'Microsoft 365', yahoo:'Yahoo', icloud:'iCloud', zoho:'Zoho', custom:'Custom IMAP' };
      $('acc-info-type').textContent = typeLabels[acc.account_type] || acc.account_type || '—';
      $('acc-info-email').textContent = acc.username || '—';
      $('acc-info-imap').textContent = acc.host ? `${acc.host}:${acc.port} (${acc.security})` : '—';
      $('acc-info-smtp').textContent = acc.smtp_host ? `${acc.smtp_host}:${acc.smtp_port} (${acc.smtp_security})` : '(Chưa cấu hình)';
    }
  } catch (e) {}
}

let _pollingTimer = null;
function setupNetworkPolling() {
  if (_pollingTimer) return;
  _pollingTimer = setInterval(updateNetworkStatus, 4000);
}

/* ─── Compose Modal & Attachments ────────────────────────────────────────── */
let _currentDraftId = null;

function renderComposeAttachments() {
  const bar = $('compose-attachments-bar');
  if (!state.composeAttachments.length) {
    bar.classList.add('hidden');
    bar.innerHTML = '';
    return;
  }
  bar.classList.remove('hidden');
  bar.innerHTML = '';
  state.composeAttachments.forEach((f, idx) => {
    const chip = document.createElement('div');
    chip.className = 'compose-att-chip';
    chip.innerHTML = `<span class="att-clip-icon"><svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21.44 11.05l-9.19 9.19a6 6 0 0 1-8.49-8.49l9.19-9.19a4 4 0 0 1 5.66 5.66l-9.2 9.19a2 2 0 0 1-2.83-2.83l8.49-8.48"/></svg></span><span>${escapeHtml(f.name)}</span><span style="color:var(--ink-muted)">(${formatBytes(f.size)})</span><button type="button" class="compose-att-remove" title="Gỡ bỏ">×</button>`;
    chip.querySelector('.compose-att-remove').addEventListener('click', () => {
      state.composeAttachments.splice(idx, 1);
      renderComposeAttachments();
    });
    bar.appendChild(chip);
  });
}

function openCompose(prefill = {}) {
  $('compose-to').value      = prefill.to      || '';
  $('compose-cc').value      = prefill.cc      || '';
  $('compose-subject').value = prefill.subject || '';
  $('compose-body').value    = prefill.body    || '';
  _currentDraftId            = prefill.draft_id || null;
  state.composeAttachments   = [];
  renderComposeAttachments();
  $('compose-title').textContent = _currentDraftId ? 'Chỉnh sửa thư nháp' : 'Soạn thư mới';
  $('compose-error').classList.add('hidden');
  composeModal.classList.remove('hidden');
  if (prefill.to) $('compose-body').focus();
  else $('compose-to').focus();
}

$('btn-compose-top').addEventListener('click', () => openCompose());
$('tb-compose').addEventListener('click', () => openCompose());
$('btn-close-compose').addEventListener('click', () => composeModal.classList.add('hidden'));
composeModal.addEventListener('click', e => { if (e.target === composeModal) composeModal.classList.add('hidden'); });

$('btn-compose-attach')?.addEventListener('click', async () => {
  if (!window.pywebview?.api?.pick_attachments) return;
  try {
    const res = await window.pywebview.api.pick_attachments();
    if (res.success && res.files?.length) {
      res.files.forEach(f => {
        if (!state.composeAttachments.some(existing => existing.path === f.path)) {
          state.composeAttachments.push(f);
        }
      });
      renderComposeAttachments();
    }
  } catch (e) { showToast('Lỗi chọn tệp: ' + e.message); }
});

$('btn-save-draft').addEventListener('click', async () => {
  const to      = $('compose-to').value.trim();
  const cc      = $('compose-cc').value.trim();
  const subject = $('compose-subject').value.trim();
  const body    = $('compose-body').value;
  try {
    const res = await window.pywebview.api.save_draft(to, subject, body, cc, _currentDraftId);
    _currentDraftId = res.id;
    showToast('💾 Đã lưu nháp!');
    refreshDrafts();
  } catch (e) { showToast('Lỗi lưu nháp: ' + e.message); }
});

$('btn-send-email').addEventListener('click', async () => {
  const to      = $('compose-to').value.trim();
  const subject = $('compose-subject').value.trim();
  const body    = $('compose-body').value;
  const cc      = $('compose-cc').value.trim();
  const errDiv  = $('compose-error');
  const btnSend = $('btn-send-email');

  if (!to) { errDiv.textContent = 'Vui lòng nhập địa chỉ người nhận.'; errDiv.classList.remove('hidden'); return; }
  if (!subject) { errDiv.textContent = 'Vui lòng nhập tiêu đề email.'; errDiv.classList.remove('hidden'); return; }

  errDiv.classList.add('hidden');
  btnSend.disabled = true;
  btnSend.querySelector('.btn-text').textContent = 'Đang gửi...';
  btnSend.querySelector('.spinner').classList.remove('hidden');

  try {
    const attPaths = state.composeAttachments.map(f => f.path);
    const res = await window.pywebview.api.send_email(to, subject, body, cc, '', attPaths);
    if (res.success) {
      showToast('✅ ' + res.message, 5000);
      if (_currentDraftId) {
        await window.pywebview.api.delete_draft(_currentDraftId);
        refreshDrafts();
      }
      composeModal.classList.add('hidden');
    } else {
      errDiv.textContent = res.message;
      errDiv.classList.remove('hidden');
    }
  } catch (e) {
    errDiv.textContent = 'Lỗi: ' + e.message;
    errDiv.classList.remove('hidden');
  } finally {
    btnSend.disabled = false;
    btnSend.querySelector('.btn-text').textContent = 'Gửi email';
    btnSend.querySelector('.spinner').classList.add('hidden');
  }
});

/* ─── Keyboard Shortcuts ─────────────────────────────────────────────────── */
document.addEventListener('keydown', e => {
  if (e.key === 'Escape') {
    if (!composeModal.classList.contains('hidden')) composeModal.classList.add('hidden');
    else if (!androidModal.classList.contains('hidden')) androidModal.classList.add('hidden');
    return;
  }
  if (!mainScreen.classList.contains('active')) return;
  const inInput = ['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement?.tagName);
  if (e.key === '/' && !inInput && !e.ctrlKey && !e.metaKey && !e.altKey) {
    e.preventDefault();
    $('topbar-search')?.focus();
  } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'n') {
    e.preventDefault();
    openCompose();
  } else if (((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'r') || e.key === 'F5') {
    e.preventDefault();
    triggerSync();
  }
});

/* ─── New Mail Callback (from Python) ───────────────────────────────────── */
window.onNewMailsReceived = function(newMails) {
  if (newMails?.length) {
    if (state.settings.sound_enabled) playNotificationSound();
    const fromName = newMails[0].sender_name || newMails[0].sender_email || 'Người gửi';
    showToast(`🔔 Có ${newMails.length} email mới từ ${fromName}!`, 6000);
  }
  refreshEmailsList();
  updateStats();
  lastSyncText.textContent = `Đồng bộ lúc ${new Date().toLocaleTimeString()}`;
};
