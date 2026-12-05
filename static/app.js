// ── State ───────────────────────────────────────────────────────────────────
let USER = null;
let charts = {};
let notifOpen = false;

// ── API helper ───────────────────────────────────────────────────────────────
async function api(url, opts = {}) {
  try {
    const r = await fetch(url, { headers: { 'Content-Type': 'application/json' }, ...opts });
    return r.json();
  } catch (e) { return { ok: false, error: 'Network error' }; }
}
const apiGet = url => api(url);
const apiPost = (url, body) => api(url, { method: 'POST', body: JSON.stringify(body) });
const apiPut = (url, body) => api(url, { method: 'PUT', body: JSON.stringify(body) });

// ── Toast ────────────────────────────────────────────────────────────────────
function toast(msg, type = 'ok') {
  const c = document.getElementById('toast-c');
  const t = document.createElement('div');
  t.className = `toast ${type}`;
  t.textContent = (type === 'ok' ? '✓ ' : type === 'err' ? '✕ ' : 'ℹ ') + msg;
  c.appendChild(t);
  setTimeout(() => t.remove(), 4000);
}

// ── Helpers ──────────────────────────────────────────────────────────────────
const fmtAmt = n => '₹' + Number(n || 0).toLocaleString('en-IN', { minimumFractionDigits: 2 });
const fmtTime = s => s ? new Date(s).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' }) : '—';
const riskColor = r => r >= 0.7 ? 'var(--red)' : r >= 0.45 ? 'var(--amber)' : 'var(--green)';
const decBadge = d => `<span class="badge badge-${(d || 'allow').toLowerCase()}">${d || '?'}</span>`;
const statusBadge = s => `<span class="badge badge-${s}">${s}</span>`;

function el(id) { return document.getElementById(id); }
function html(id, h) { const e = el(id); if (e) e.innerHTML = h; }

function destroyChart(key) {
  if (charts[key]) { try { charts[key].destroy(); } catch (e) { } delete charts[key]; }
}

// ── Auth ─────────────────────────────────────────────────────────────────────
async function init() {
  const me = await apiGet('/api/me');
  if (me.logged_in) { USER = me; showApp(); } else { showAuth(); }
}

function showAuth() {
  el('auth-screen').style.display = 'flex';
  el('app-shell').classList.remove('visible');
}

function showApp() {
  el('auth-screen').style.display = 'none';
  el('app-shell').classList.add('visible');
  buildNav();
  updateHeader();
  navigateTo(defaultPage());
  pollNotifs();
}

function defaultPage() {
  const m = { customer: 'pay', fraud_analyst: 'alerts', bank_admin: 'admin-dash', sys_admin: 'model' };
  return m[USER.role] || 'pay';
}

async function doLogin() {
  const u = el('l-user').value.trim(), p = el('l-pass').value;
  if (!u || !p) { toast('Enter username and password', 'err'); return; }
  el('btn-login').disabled = true;
  const r = await apiPost('/api/login', { username: u, password: p });
  el('btn-login').disabled = false;
  if (r.ok) { USER = r; showApp(); } else { toast(r.error, 'err'); }
}

async function doRegister() {
  const n = el('r-name').value.trim(), u = el('r-user').value.trim(),
    e = el('r-email').value.trim(), p = el('r-pass').value,
    role = el('r-role').value, ph = el('r-phone').value.trim();
  if (!n || !u || !e || !p) { toast('All fields required', 'err'); return; }
  el('btn-reg').disabled = true;
  const r = await apiPost('/api/register', { name: n, username: u, email: e, password: p, role, phone: ph });
  el('btn-reg').disabled = false;
  if (r.ok) { USER = r; showApp(); } else { toast(r.error, 'err'); }
}

async function doLogout() {
  await apiPost('/api/logout', {});
  USER = null; location.reload();
}

function showLogoutModal() {
  html('modal-body', `
    <div style="text-align:center;padding:8px 0 4px">
      <div style="width:56px;height:56px;border-radius:50%;background:linear-gradient(135deg,var(--accent),var(--accent2));display:flex;align-items:center;justify-content:center;font-size:22px;font-weight:700;margin:0 auto 12px">${(USER.name||'U')[0].toUpperCase()}</div>
      <div style="font-size:16px;font-weight:700;margin-bottom:2px">${USER.name || USER.username}</div>
      <div style="font-size:11px;color:var(--muted);margin-bottom:20px">${USER.username} · <span style="text-transform:capitalize">${(USER.role||'').replace('_',' ')}</span></div>
      <div style="font-size:14px;color:var(--text2);margin-bottom:24px">Are you sure you want to log out?</div>
      <div style="display:flex;gap:10px;justify-content:center">
        <button class="btn btn-secondary" style="width:130px;justify-content:center" onclick="closeModal()">Cancel</button>
        <button class="btn btn-danger" style="width:130px;justify-content:center" onclick="doLogout()">↩ Log Out</button>
      </div>
    </div>`);
  el('modal-overlay').classList.add('open');
}

function switchAuthTab(t) {
  document.querySelectorAll('.auth-tab').forEach(x => x.classList.toggle('active', x.dataset.t === t));
  document.querySelectorAll('.auth-form').forEach(x => x.classList.toggle('active', x.id === `af-${t}`));
}

// ── Navigation ────────────────────────────────────────────────────────────────
const navItems = {
  customer: [
    { id: 'cust-dash', icon: '🏠', label: 'Dashboard' },
    { id: 'pay', icon: '💳', label: 'Make Payment' },
    { id: 'history', icon: '📋', label: 'My Transactions' },
    { id: 'notifs', icon: '🔔', label: 'Notifications' },
  ],
  fraud_analyst: [
    { id: 'alerts', icon: '🚨', label: 'Fraud Alerts' },
    { id: 'txn-monitor', icon: '📡', label: 'Transaction Monitor' },
    { id: 'analytics', icon: '📊', label: 'Analytics' },
    { id: 'arch', icon: '🏛️', label: 'Architecture' },
  ],
  bank_admin: [
    { id: 'admin-dash', icon: '🏠', label: 'Dashboard' },
    { id: 'users', icon: '👥', label: 'User Management' },
    { id: 'all-alerts', icon: '🚨', label: 'Fraud Records' },
    { id: 'reports', icon: '📄', label: 'Reports & Export' },
    { id: 'analytics', icon: '📊', label: 'Analytics' },
  ],
  sys_admin: [
    { id: 'model', icon: '🤖', label: 'Model Monitoring' },
    { id: 'federated', icon: '🔐', label: 'Federated Learning' },
    { id: 'arch', icon: '🏛️', label: 'Architecture' },
    { id: 'compliance', icon: '⚖️', label: 'Compliance' },
  ],
};

function buildNav() {
  const items = navItems[USER.role] || navItems.customer;
  html('sidebar', items.map(n => `
    <div class="nav-item" id="nav-${n.id}" onclick="navigateTo('${n.id}')">
      <span class="nav-icon">${n.icon}</span>${n.label}
    </div>`).join(''));
}

function updateHeader() {
  html('tb-user-name', USER.name || USER.username);
  html('tb-avatar', (USER.name || 'U')[0].toUpperCase());
  html('tb-role-badge', `<span class="role-badge rb-${USER.role}">${USER.role.replace('_', ' ')}</span>`);
}

function navigateTo(page) {
  document.querySelectorAll('.nav-item').forEach(x => x.classList.remove('active'));
  const nav = el(`nav-${page}`); if (nav) nav.classList.add('active');
  const pages = {
    'pay': pagePay, 'history': pageHistory, 'notifs': pageNotifs,
    'cust-dash': pageCustDash,
    'alerts': pageAlerts, 'txn-monitor': pageTxnMonitor,
    'admin-dash': pageAdminDash, 'users': pageUsers,
    'all-alerts': pageAlerts, 'reports': pageReports,
    'analytics': pageAnalytics, 'model': pageModel,
    'federated': pageFederated, 'arch': pageArch, 'compliance': pageCompliance,
  };
  const fn = pages[page];
  if (fn) fn(); else html('main-content', '<div class="empty">Page not found</div>');
}

// ── Notification polling ──────────────────────────────────────────────────────
async function pollNotifs() {
  const r = await apiGet('/api/me');
  if (r.logged_in) {
    const cnt = r.unread || 0;
    const badge = el('notif-badge');
    if (badge) { badge.textContent = cnt; badge.style.display = cnt ? '' : 'none'; }
  }
  setTimeout(pollNotifs, 30000);
}

async function toggleNotifs() {
  const panel = el('notif-panel');
  notifOpen = !notifOpen;
  panel.classList.toggle('open', notifOpen);
  if (notifOpen) loadNotifPanel();
}

async function loadNotifPanel() {
  const r = await apiGet('/api/notifications');
  const notifs = r.notifications || [];
  if (!notifs.length) { html('notif-panel', '<div class="empty" style="padding:20px">No notifications</div>'); return; }
  html('notif-panel', notifs.map(n => `
    <div class="notif-item ${n.is_read ? '' : 'unread'}" onclick="openNotif(${n.id},${n.txn_id || 0},${n.alert_id || 0},'${n.action || ''}')">
      <div class="ni-title">${n.title}</div>
      <div class="ni-msg">${n.message}</div>
      <div class="ni-time">${fmtTime(n.created_at)}</div>
    </div>`).join(''));
  pollNotifs();
}

async function openNotif(nid, txnId, alertId, action) {
  await apiPost(`/api/notifications/${nid}/read`, {});
  toggleNotifs();
  if (action === 'confirm_or_reject' && txnId) showConfirmModal(nid, txnId);
}

function showConfirmModal(nid, txnId) {
  html('modal-body', `
    <h3 style="margin-bottom:8px">⚠️ Suspicious Transaction</h3>
    <p style="color:var(--text2);font-size:13px;margin-bottom:20px">
      A suspicious transaction has been detected on your account. Was this you?</p>
    <div style="display:flex;gap:10px">
      <button class="btn btn-success" onclick="confirmTxn(${nid})">✓ Yes, it was me</button>
      <button class="btn btn-danger" onclick="rejectTxn(${nid})">✕ Report Fraud</button>
    </div>`);
  el('modal-overlay').classList.add('open');
}

async function confirmTxn(nid) {
  const r = await apiPost(`/api/notifications/${nid}/confirm`, {});
  closeModal(); toast(r.message || 'Transaction confirmed', 'ok');
}
async function rejectTxn(nid) {
  const r = await apiPost(`/api/notifications/${nid}/reject`, {});
  closeModal(); toast(r.message || 'Fraud reported', 'info');
}
async function markRead(nid) {
  const r = await apiPost(`/api/notifications/${nid}/read`, {});
  if (r.ok !== false) { toast('Notification marked as read', 'ok'); pageNotifs(); pollNotifs(); }
  else toast(r.error || 'Failed to mark read', 'err');
}
function closeModal() { el('modal-overlay').classList.remove('open'); }

// ── Customer: Dashboard ───────────────────────────────────────────────────────
async function pageCustDash() {
  html('main-content', '<div class="page-title">🏠 My Dashboard</div><div class="page-sub">Your fraud protection overview</div><div id="cust-stats" class="stat-grid"></div><div class="g2"><div class="card"><div class="card-head"><div class="card-title">📈 Transaction Trends</div></div><div class="card-body"><div class="cc"><canvas id="ch-cust-trend"></canvas></div></div></div><div class="card"><div class="card-head"><div class="card-title">🥧 Decision Breakdown</div></div><div class="card-body"><div class="cc"><canvas id="ch-cust-pie"></canvas></div></div></div></div><div class="card"><div class="card-head"><div class="card-title">📋 Recent Transactions</div></div><div class="card-body"><div class="tbl-wrap"><table class="tbl"><thead><tr><th>Date</th><th>Merchant</th><th>Amount</th><th>Mode</th><th>Risk</th><th>Decision</th></tr></thead><tbody id="cust-txn-body"></tbody></table></div></div></div>');
  const [s, h] = await Promise.all([apiGet('/api/stats'), apiGet('/api/history?limit=10')]);
  html('cust-stats', `
    <div class="stat"><div class="lb">Total Transactions</div><div class="vl">${s.total || 0}</div></div>
    <div class="stat"><div class="lb">Total Spent</div><div class="vl" style="font-size:18px">${fmtAmt(s.total_amount)}</div></div>
    <div class="stat"><div class="lb">Flagged</div><div class="vl" style="color:var(--amber)">${s.flagged || 0}</div></div>
    <div class="stat"><div class="lb">Blocked</div><div class="vl" style="color:var(--red)">${s.blocked || 0}</div></div>
    <div class="stat"><div class="lb">Avg Risk Score</div><div class="vl" style="color:${riskColor(s.avg_risk)}">${(s.avg_risk || 0).toFixed(2)}</div></div>`);
  const txns = h.transactions || [];
  html('cust-txn-body', txns.length ? txns.map(t => `<tr><td>${fmtTime(t.created_at)}</td><td>${t.merchant}</td><td>${fmtAmt(t.amount)}</td><td>${t.pay_mode}</td><td><span style="color:${riskColor(t.risk_score)}">${(t.risk_score || 0).toFixed(2)}</span></td><td>${decBadge(t.decision)}</td></tr>`).join('') : '<tr><td colspan=6 class="empty">No transactions yet</td></tr>');
  renderTrendChart('ch-cust-trend', txns);
  renderPieChart('ch-cust-pie', s);
}

// ── Customer: Payment ─────────────────────────────────────────────────────────
let curPM = 'card';
const payModeFields = {

  card: `
    <div class="form-row">
      <div class="form-group full"><label>Card Number</label>
        <input id="p-card-num" placeholder="1234  5678  9012  3456" maxlength="19"
               oninput="this.value=this.value.replace(/[^0-9 ]/g,'').replace(/(\\d{4})/g,'$1 ').trim()">
      </div>
    </div>
    <div class="form-row">
      <div class="form-group"><label>Cardholder Name</label><input id="p-card-name" placeholder="ALICE JOHNSON" style="text-transform:uppercase"></div>
      <div class="form-group"><label>Expiry (MM/YY)</label><input id="p-card-exp" placeholder="08/28" maxlength="5"></div>
      <div class="form-group"><label>CVV</label><input id="p-card-cvv" type="password" placeholder="•••" maxlength="4" style="letter-spacing:3px"></div>
    </div>
    <div class="form-row">
      <div class="form-group"><label>Card Type</label>
        <select id="p-card-type"><option>Visa</option><option>Mastercard</option><option>RuPay</option><option>Amex</option></select>
      </div>
      <div class="form-group"><label>Recipient Account No.</label><input id="p-rec" placeholder="Beneficiary account number"></div>
    </div>`,

  upi: `
    <div class="form-row">
      <div class="form-group"><label>UPI ID</label><input id="p-upi-id" placeholder="alice@okicici or 9999999999@paytm"></div>
      <div class="form-group"><label>UPI App</label>
        <select id="p-upi-app"><option value="GooglePay">Google Pay</option><option value="PhonePe">PhonePe</option><option value="Paytm">Paytm</option><option value="BHIM">BHIM</option><option value="AmazonPay">Amazon Pay</option></select>
      </div>
    </div>
    <div class="form-row">
      <div class="form-group"><label>Your Name</label><input id="p-upi-name" placeholder="Your display name"></div>
      <div class="form-group"><label>Recipient UPI ID</label><input id="p-rec" placeholder="merchant@upi"></div>
    </div>`,

  netbanking: `
    <div class="form-row">
      <div class="form-group"><label>Bank</label>
        <select id="p-bank"><option value="SBI">State Bank of India</option><option value="HDFC">HDFC Bank</option><option value="ICICI">ICICI Bank</option><option value="Axis">Axis Bank</option><option value="Kotak">Kotak Mahindra</option><option value="PNB">Punjab National Bank</option><option value="Other">Other</option></select>
      </div>
      <div class="form-group"><label>Your Account Number</label><input id="p-bank-acc" placeholder="Your account number"></div>
    </div>
    <div class="form-row">
      <div class="form-group"><label>IFSC Code</label><input id="p-bank-ifsc" placeholder="SBIN0001234" maxlength="11" oninput="this.value=this.value.toUpperCase()"></div>
      <div class="form-group"><label>Recipient Account No.</label><input id="p-rec" placeholder="Beneficiary account"></div>
    </div>`,

  wallet: `
    <div class="form-row">
      <div class="form-group"><label>Wallet Provider</label>
        <select id="p-wallet-type"><option value="Paytm">Paytm</option><option value="PhonePe">PhonePe</option><option value="AmazonPay">Amazon Pay</option><option value="MobiKwik">MobiKwik</option><option value="Freecharge">Freecharge</option><option value="Ola Money">Ola Money</option></select>
      </div>
      <div class="form-group"><label>Your Registered Phone</label><input id="p-wallet-phone" placeholder="+91 9999999999" type="tel"></div>
    </div>
    <div class="form-row">
      <div class="form-group"><label>Wallet Balance ₹ (optional)</label><input id="p-wallet-bal" type="number" placeholder="Optional"></div>
      <div class="form-group"><label>Recipient Phone / Wallet ID</label><input id="p-rec" placeholder="Recipient wallet phone"></div>
    </div>`,

  crypto: `
    <div class="form-row">
      <div class="form-group"><label>Cryptocurrency</label>
        <select id="p-crypto-coin"><option value="Bitcoin (BTC)">Bitcoin (BTC)</option><option value="Ethereum (ETH)">Ethereum (ETH)</option><option value="USDT (TRC-20)">USDT (TRC-20)</option><option value="USDC">USDC</option><option value="Solana (SOL)">Solana (SOL)</option></select>
      </div>
      <div class="form-group"><label>Network / Chain</label>
        <select id="p-crypto-net"><option value="Bitcoin Mainnet">Bitcoin Mainnet</option><option value="Ethereum Mainnet">Ethereum Mainnet</option><option value="Tron (TRC-20)">Tron (TRC-20)</option><option value="Solana Mainnet">Solana Mainnet</option><option value="BSC (BEP-20)">BSC (BEP-20)</option></select>
      </div>
    </div>
    <div class="form-row">
      <div class="form-group full"><label>Destination Wallet Address</label>
        <input id="p-rec" placeholder="0x... or bc1... address" style="font-family:monospace;font-size:12px">
      </div>
    </div>
    <div style="font-size:11px;color:var(--red);margin-bottom:10px;padding:8px 12px;background:rgba(239,68,68,.08);border-radius:8px;border:1px solid rgba(239,68,68,.2)">
      ⚠️ Crypto transactions are <b>irreversible</b>. High-value crypto transfers are subject to enhanced fraud screening.
    </div>`,
};

function pagePay() {
  curPM = 'card'; // reset to card every time page opens
  html('main-content', `
<div class="page-title">💳 Make Payment</div>
<div class="page-sub">Submit a transaction for real-time fraud analysis</div>
<div class="card fw">
  <div class="card-head"><div class="card-title">💰 Payment Details</div></div>
  <div class="card-body">
    <div class="pay-mode-tabs">
      <div class="pmt active" onclick="setPM('card',this)">💳 Card</div>
      <div class="pmt" onclick="setPM('upi',this)">📱 UPI</div>
      <div class="pmt" onclick="setPM('netbanking',this)">🏦 Net Banking</div>
      <div class="pmt" onclick="setPM('wallet',this)">👜 Wallet</div>
      <div class="pmt" onclick="setPM('crypto',this)">₿ Crypto</div>
    </div>
    <input type="hidden" id="pay-mode" value="card">
    <div class="form-row">
      <div class="form-group"><label>Amount (₹)</label><input id="p-amt" type="number" placeholder="1000" min="1"></div>
      <div class="form-group"><label>Merchant / Payee Name</label><input id="p-mer" placeholder="e.g. Amazon, BigBasket"></div>
    </div>
    <div id="pay-mode-specific-fields">${payModeFields.card}</div>
    <div class="form-row">
      <div class="form-group"><label>Location (optional)</label><input id="p-loc" placeholder="e.g. Mumbai, Online"></div>
      <div class="form-group"><label>Narration (optional)</label><input id="p-nar" placeholder="Payment description"></div>
    </div>
    <button class="btn btn-primary" id="btn-pay" onclick="submitPay()"><span id="pay-spin"></span>🚀 Analyze &amp; Submit</button>
    <div id="pay-result"></div>
  </div>
</div>`);
}

function setPM(m, el_) {
  curPM = m;
  document.querySelectorAll('.pmt').forEach(x => x.classList.remove('active'));
  el_.classList.add('active');
  el('pay-mode').value = m;
  html('pay-mode-specific-fields', payModeFields[m]);
}

async function submitPay() {
  const amt = parseFloat(el('p-amt').value);
  const mer = el('p-mer').value.trim();
  const recEl = el('p-rec');
  const rec = recEl ? recEl.value.trim() : '';
  const narEl = el('p-nar'); const locEl = el('p-loc');
  const narration = narEl ? narEl.value : '';
  const location = locEl ? locEl.value : '';

  if (!amt || !mer) { toast('Amount and Merchant are required', 'err'); return; }
  if (!rec) { toast('Recipient / Account field is required', 'err'); return; }

  // Build extra context tag appended to narration so analysts can see payment method details
  let methodTag = '';
  if (curPM === 'card') {
    const ct = el('p-card-type'); methodTag = ct ? ct.value : 'Card';
  } else if (curPM === 'upi') {
    const ua = el('p-upi-app'); methodTag = ua ? ua.value : 'UPI';
  } else if (curPM === 'netbanking') {
    const bk = el('p-bank'); methodTag = bk ? bk.value + ' NetBanking' : 'NetBanking';
  } else if (curPM === 'wallet') {
    const wt = el('p-wallet-type'); methodTag = wt ? wt.value + ' Wallet' : 'Wallet';
  } else if (curPM === 'crypto') {
    const cc = el('p-crypto-coin'); const cn = el('p-crypto-net');
    methodTag = (cc ? cc.value : 'Crypto') + (cn ? ' via ' + cn.value : '');
  }

  const payload = {
    amount: amt, merchant: mer, recipient: rec, pay_mode: curPM,
    narration: narration + (methodTag ? ` [${methodTag}]` : ''),
    location
  };

  const btn = el('btn-pay'); btn.disabled = true;
  html('pay-spin', '<span class="spinner"></span> ');
  const r = await apiPost('/api/payment', payload);
  btn.disabled = false; html('pay-spin', '');
  if (!r.ok) { toast(r.error, 'err'); return; }
  const res = r.result, dec = (res.decision || 'ALLOW');
  const col = dec === 'BLOCK' ? 'var(--red)' : dec === 'FLAG' ? 'var(--amber)' : 'var(--green)';
  const factors = (res.top_factors || []).slice(0, 6).map(f => {
    const name = f.feature || f[0] || f.name || 'factor';
    const val  = f.importance !== undefined ? f.importance : (f[1] !== undefined ? f[1] : (f.value || 0));
    return `
    <div class="frow"><span class="fn">${name}</span>
    <div class="fb"><div class="ff" style="width:${Math.min(100, Math.abs(val * 100))}%;background:${val > 0 ? 'var(--red)' : 'var(--green)'}"></div></div>
    <span class="fv">${(+val).toFixed(3)}</span></div>`;
  }).join('');
  html('pay-result', `
    <div class="result-box ${dec.toLowerCase()}">
      <div style="display:flex;align-items:center;gap:16px;flex-wrap:wrap">
        <div><div class="result-score" style="color:${col}">${(res.risk_score || 0).toFixed(2)}</div>
        <div class="result-label">${dec} &bull; Confidence ${((res.confidence || 0) * 100).toFixed(0)}%</div></div>
        <div style="flex:1">${decBadge(dec)}</div>
        <div style="font-size:11px;color:var(--muted)">Latency: ${r.latency_ms}ms</div>
      </div>
      <div class="result-explain">${res.explanation || 'No explanation available.'}</div>
      ${factors ? `<div style="margin-top:14px"><div class="section-title">Top Risk Factors</div>${factors}</div>` : ''}
    </div>`);
  if (dec !== 'ALLOW') toast(dec === 'BLOCK' ? 'Transaction blocked — suspicious activity detected' : 'Transaction flagged for review', dec === 'BLOCK' ? 'err' : 'info');
  else toast('Transaction approved', 'ok');
}

// ── Customer: History ─────────────────────────────────────────────────────────
async function pageHistory() {
  html('main-content', '<div class="page-title">📋 My Transactions</div><div class="page-sub">Your complete transaction history with fraud analysis</div><div class="search-bar"><input id="h-search" placeholder="Search merchant..." oninput="filterHistory()"><select id="h-dec" onchange="filterHistory()"><option value="">All Decisions</option><option>ALLOW</option><option>FLAG</option><option>BLOCK</option></select></div><div class="card"><div class="card-body"><div class="tbl-wrap"><table class="tbl"><thead><tr><th>#</th><th>Date</th><th>Merchant</th><th>Amount</th><th>Mode</th><th>Recipient</th><th>Risk</th><th>Decision</th><th>Latency</th></tr></thead><tbody id="hist-body"></tbody></table></div></div></div>');
  const r = await apiGet('/api/history?limit=100');
  window._histData = r.transactions || [];
  renderHistTable(window._histData);
}
function filterHistory() {
  const s = (el('h-search') || {}).value?.toLowerCase() || '';
  const d = (el('h-dec') || {}).value || '';
  renderHistTable((window._histData || []).filter(t => (!s || t.merchant.toLowerCase().includes(s)) && (!d || t.decision === d)));
}
function renderHistTable(rows) {
  html('hist-body', rows.length ? rows.map((t, i) => `<tr><td>${rows.length - i}</td><td>${fmtTime(t.created_at)}</td><td><b>${t.merchant}</b></td><td>${fmtAmt(t.amount)}</td><td>${t.pay_mode}</td><td>${t.recipient || '—'}</td><td><span style="color:${riskColor(t.risk_score)}">${(t.risk_score || 0).toFixed(2)}</span><span class="rbar" style="margin-left:4px"><span class="rbar-f" style="width:${(t.risk_score || 0) * 100}%;background:${riskColor(t.risk_score)}"></span></span></td><td>${decBadge(t.decision)}</td><td>${t.latency_ms || '—'}ms</td></tr>`).join('') : '<tr><td colspan=9 class="empty">No transactions</td></tr>');
}

// ── Customer: Notifications ───────────────────────────────────────────────────
async function pageNotifs() {
  html('main-content', '<div class="page-title">🔔 Notifications</div><div class="page-sub">Fraud alerts and transaction confirmations</div><div id="notif-list"></div>');
  const r = await apiGet('/api/notifications');
  const notifs = r.notifications || [];
  html('notif-list', notifs.length ? notifs.map(n => `
    <div class="alert-card ${n.is_read ? '' : 'open'}" style="margin-bottom:10px">
      <div style="display:flex;align-items:flex-start;justify-content:space-between;gap:12px">
        <div><div style="font-size:14px;font-weight:600;margin-bottom:4px">${n.title}</div>
        <div style="font-size:12px;color:var(--text2);line-height:1.6">${n.message}</div>
        <div style="font-size:10px;color:var(--muted);margin-top:6px">${fmtTime(n.created_at)}</div></div>
        <div style="display:flex;gap:6px;flex-shrink:0">
        ${n.action === 'confirm_or_reject' ? `<button class="btn btn-success btn-sm" onclick="confirmTxn(${n.id})">✓ OK</button><button class="btn btn-danger btn-sm" onclick="rejectTxn(${n.id})">Report</button>` : `<button class="btn btn-secondary btn-sm" onclick="markRead(${n.id})">Mark read</button>`}
        </div>
      </div>
    </div>`).join('') : '<div class="empty">No notifications</div>');
}

// ── Analyst: Fraud Alerts ─────────────────────────────────────────────────────
async function pageAlerts() {
  html('main-content', `<div class="page-title">🚨 Fraud Alerts</div><div class="page-sub">Real-time fraud detection alerts with XAI explanations</div>
<div class="filter-row">
  <select id="al-status" onchange="loadAlerts()"><option value="">All Statuses</option><option value="open">Open</option><option value="investigating">Investigating</option><option value="resolved">Resolved</option><option value="false_positive">False Positive</option></select>
  <button class="btn btn-secondary btn-sm" onclick="loadAlerts()">🔄 Refresh</button>
</div><div id="alerts-list"><div class="empty">Loading...</div></div>`);
  loadAlerts();
}

async function loadAlerts() {
  const status = (el('al-status') || {}).value || '';
  const r = await apiGet(`/api/fraud-alerts?limit=100${status ? '&status=' + status : ''}`);
  const alerts = r.alerts || [];
  html('alerts-list', alerts.length ? alerts.map(a => `
    <div class="alert-card ${a.status}">
      <div style="display:flex;align-items:flex-start;justify-content:space-between;gap:12px;flex-wrap:wrap">
        <div style="flex:1">
          <div style="display:flex;align-items:center;gap:8px;margin-bottom:6px">
            ${decBadge(a.decision)} ${statusBadge(a.status)}
            <span style="font-size:11px;color:var(--muted)">#${a.id}</span>
          </div>
          <div style="font-size:14px;font-weight:600">${a.merchant || '?'} — ${fmtAmt(a.amount)}</div>
          <div style="font-size:12px;color:var(--text2);margin-top:2px">
            User: <b>${a.user_name || a.username || '?'}</b> &bull; ${a.pay_mode || '?'} &bull; ${fmtTime(a.txn_time)}
          </div>
          <div style="font-size:11px;color:var(--muted);margin-top:4px">Risk: <span style="color:${riskColor(a.risk_score)}">${(a.risk_score || 0).toFixed(3)}</span></div>
          ${a.notes ? `<div style="font-size:11px;color:var(--text2);margin-top:4px">📝 ${a.notes}</div>` : ''}
        </div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;flex-shrink:0">
          <button class="btn btn-secondary btn-sm" onclick="showXAI(${a.id})">🔍 XAI</button>
          <button class="btn btn-primary btn-sm" onclick="investigateAlert(${a.id})">🔎 Investigate</button>
          <button class="btn btn-success btn-sm" onclick="resolveAlert(${a.id},'resolved')">✓ Resolve</button>
          <button class="btn btn-secondary btn-sm" onclick="resolveAlert(${a.id},'false_positive')">FP</button>
        </div>
      </div>
    </div>`).join('') : '<div class="empty">No alerts found</div>');
}

window._alertsData = {};
async function showXAI(aid) {
  const r = await apiGet(`/api/fraud-alerts?limit=200`);
  const a = (r.alerts || []).find(x => x.id === aid);
  if (!a) { toast('Alert not found', 'err'); return; }
  const factors = (a.top_factors || []).slice(0, 8).map(f => {
    const name = f.feature || f[0] || f.name || 'factor';
    const val  = f.importance !== undefined ? f.importance : (f[1] !== undefined ? f[1] : (f.value || 0));
    return `
    <div class="frow"><span class="fn">${name}</span>
    <div class="fb"><div class="ff" style="width:${Math.min(100, Math.abs(val * 100))}%;background:${val > 0 ? 'var(--red)' : 'var(--green)'}"></div></div>
    <span class="fv">${(+val).toFixed(3)}</span></div>`;
  }).join('');
  html('modal-body', `
    <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:16px">
      <h3>🔍 XAI — Alert #${aid}</h3>
      <button class="modal-close" onclick="closeModal()">✕</button>
    </div>
    <div class="xai-section">
      <h4>Decision Summary</h4>
      <div style="display:flex;gap:8px;align-items:center;margin-bottom:8px">
        ${decBadge(a.decision)} <span style="color:${riskColor(a.risk_score)};font-size:18px;font-weight:700">${(a.risk_score || 0).toFixed(3)}</span>
      </div>
      <div style="font-size:12px;color:var(--text2);line-height:1.7;background:rgba(0,0,0,.2);padding:12px;border-radius:8px">${a.explanation || 'No explanation available.'}</div>
    </div>
    ${factors ? `<div class="xai-section"><h4>Feature Importance (SHAP)</h4>${factors}</div>` : ''}
    <div class="xai-section">
      <h4>Transaction Details</h4>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:6px;font-size:12px">
        <div style="color:var(--muted)">Merchant</div><div>${a.merchant || '?'}</div>
        <div style="color:var(--muted)">Amount</div><div>${fmtAmt(a.amount)}</div>
        <div style="color:var(--muted)">User</div><div>${a.user_name || '?'}</div>
        <div style="color:var(--muted)">Pay Mode</div><div>${a.pay_mode || '?'}</div>
        <div style="color:var(--muted)">Recipient</div><div>${a.recipient || '?'}</div>
        <div style="color:var(--muted)">Date</div><div>${fmtTime(a.txn_time)}</div>
      </div>
    </div>`);
  el('modal-overlay').classList.add('open');
}

async function investigateAlert(aid) {
  html('modal-body', `
    <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:16px">
      <h3 style="display:flex;align-items:center;gap:8px">🔎 Investigate Alert <span style="font-size:13px;color:var(--muted);font-weight:400">#${aid}</span></h3>
      <button class="modal-close" onclick="closeModal()">✕</button>
    </div>
    <p style="font-size:13px;color:var(--text2);margin-bottom:14px">Add investigation notes before marking this alert as <b>Investigating</b>.</p>
    <div class="form-group full" style="margin-bottom:18px">
      <label>Investigation Notes <span style="color:var(--muted);font-weight:400">(optional)</span></label>
      <textarea id="inv-notes" rows="4" placeholder="Describe your findings, suspicious patterns, next steps..." style="width:100%;resize:vertical;min-height:90px;background:var(--surface2);border:1px solid var(--border);border-radius:8px;padding:10px 12px;color:var(--text);font-size:13px;font-family:inherit;box-sizing:border-box"></textarea>
    </div>
    <div style="display:flex;gap:10px;justify-content:flex-end">
      <button class="btn btn-secondary" onclick="closeModal()">Cancel</button>
      <button class="btn btn-primary" onclick="submitInvestigate(${aid})">🔎 Mark Investigating</button>
    </div>`);
  el('modal-overlay').classList.add('open');
}

async function submitInvestigate(aid) {
  const notes = (el('inv-notes') || {}).value || '';
  const r = await apiPut(`/api/fraud-alerts/${aid}/status`, { status: 'investigating', notes });
  closeModal();
  if (r.ok) { toast('Alert marked as Investigating', 'ok'); loadAlerts(); } else toast(r.error, 'err');
}
async function resolveAlert(aid, status) {
  const r = await apiPut(`/api/fraud-alerts/${aid}/status`, { status, notes: '' });
  if (r.ok) { toast(`Alert marked as ${status}`, 'ok'); loadAlerts(); } else toast(r.error, 'err');
}

// ── Analyst: Transaction Monitor ──────────────────────────────────────────────
async function pageTxnMonitor() {
  html('main-content', `<div class="page-title">📡 Transaction Monitor</div><div class="page-sub">All transactions across the system</div>
<div class="search-bar">
  <input id="tm-q" placeholder="Search merchant / user..." oninput="loadTxnMonitor()">
  <select id="tm-dec" onchange="loadTxnMonitor()"><option value="">All</option><option>ALLOW</option><option>FLAG</option><option>BLOCK</option></select>
  <button class="btn btn-secondary btn-sm" onclick="loadTxnMonitor()">🔄</button>
</div>
<div class="card"><div class="card-body"><div class="tbl-wrap"><table class="tbl"><thead><tr><th>#</th><th>Date</th><th>User</th><th>Merchant</th><th>Amount</th><th>Mode</th><th>Risk</th><th>Decision</th></tr></thead><tbody id="tm-body"></tbody></table></div></div></div>`);
  loadTxnMonitor();
}
async function loadTxnMonitor() {
  const q = (el('tm-q') || {}).value || '', d = (el('tm-dec') || {}).value || '';
  const url = `/api/transactions/all?limit=200${d ? '&decision=' + d : ''}${q ? '&search=' + encodeURIComponent(q) : ''}`;
  const r = await apiGet(url);
  const rows = r.transactions || [];
  html('tm-body', rows.length ? rows.map(t => `<tr><td>${t.id}</td><td>${fmtTime(t.created_at)}</td><td>${t.user_name || '?'}</td><td>${t.merchant}</td><td>${fmtAmt(t.amount)}</td><td>${t.pay_mode}</td><td><span style="color:${riskColor(t.risk_score)}">${(t.risk_score || 0).toFixed(2)}</span></td><td>${decBadge(t.decision)}</td></tr>`).join('') : '<tr><td colspan=8 class="empty">No data</td></tr>');
}

// ── Admin: Dashboard ──────────────────────────────────────────────────────────
async function pageAdminDash() {
  html('main-content', '<div class="page-title">🏠 Admin Dashboard</div><div class="page-sub">System-wide fraud detection overview</div><div class="stat-grid" id="adm-stats"></div><div class="g2"><div class="card"><div class="card-head"><div class="card-title">📈 Fraud Trends</div></div><div class="card-body"><div class="cc"><canvas id="ch-adm-trend"></canvas></div></div></div><div class="card"><div class="card-head"><div class="card-title">🥧 Decision Breakdown</div></div><div class="card-body"><div class="cc"><canvas id="ch-adm-pie"></canvas></div></div></div></div><div class="card"><div class="card-head"><div class="card-title">🚨 Recent Alerts</div></div><div class="card-body"><div id="adm-alerts-mini"></div></div></div>');
  const [s, al] = await Promise.all([apiGet('/api/admin/stats'), apiGet('/api/fraud-alerts?limit=5')]);
  html('adm-stats', `
    <div class="stat"><div class="lb">Total Transactions</div><div class="vl">${s.total || 0}</div></div>
    <div class="stat"><div class="lb">Total Users</div><div class="vl">${s.total_users || 0}</div></div>
    <div class="stat"><div class="lb">Open Alerts</div><div class="vl" style="color:var(--red)">${s.open_alerts || 0}</div></div>
    <div class="stat"><div class="lb">Blocked</div><div class="vl" style="color:var(--red)">${s.blocked || 0}</div></div>
    <div class="stat"><div class="lb">Flagged</div><div class="vl" style="color:var(--amber)">${s.flagged || 0}</div></div>
    <div class="stat"><div class="lb">Avg Risk</div><div class="vl" style="color:${riskColor(s.avg_risk)}">${(s.avg_risk || 0).toFixed(2)}</div></div>
    <div class="stat"><div class="lb">Fed Rounds</div><div class="vl">${s.federated_rounds || 0}</div></div>
    <div class="stat"><div class="lb">Total Volume</div><div class="vl" style="font-size:16px">${fmtAmt(s.total_amount)}</div></div>`);
  const alerts = al.alerts || [];
  html('adm-alerts-mini', alerts.length ? alerts.map(a => `<div style="display:flex;align-items:center;justify-content:space-between;padding:8px 0;border-bottom:1px solid rgba(99,102,241,.06)"><div><div style="font-size:12px;font-weight:600">${a.merchant} — ${fmtAmt(a.amount)}</div><div style="font-size:11px;color:var(--muted)">${a.user_name} &bull; ${fmtTime(a.txn_time)}</div></div>${decBadge(a.decision)}</div>`).join('') : '<div class="empty">No recent alerts</div>');
  renderPieChart('ch-adm-pie', s);
  const r = await apiGet('/api/transactions/all?limit=50');
  renderTrendChart('ch-adm-trend', r.transactions || []);
}

// ── Admin: Users ──────────────────────────────────────────────────────────────
async function pageUsers() {
  html('main-content', '<div class="page-title">👥 User Management</div><div class="page-sub">Manage accounts and roles</div><div class="card"><div class="card-body"><div class="tbl-wrap"><table class="tbl"><thead><tr><th>#</th><th>Name</th><th>Username</th><th>Email</th><th>Role</th><th>Active</th><th>Created</th><th>Actions</th></tr></thead><tbody id="users-body"></tbody></table></div></div></div>');
  const r = await apiGet('/api/users');
  const users = r.users || [];
  html('users-body', users.map(u => `<tr>
    <td>${u.id}</td><td><b>${u.name}</b></td><td>${u.username}</td><td>${u.email}</td>
    <td><select class="role-select" style="padding:4px 8px;font-size:11px" onchange="changeRole(${u.id},this.value)">
      ${['customer', 'fraud_analyst', 'bank_admin', 'sys_admin'].map(r => `<option ${r === u.role ? 'selected' : ''}>${r}</option>`).join('')}
    </select></td>
    <td><span style="color:${u.is_active ? 'var(--green)' : 'var(--red)'}">●</span> ${u.is_active ? 'Active' : 'Inactive'}</td>
    <td>${fmtTime(u.created)}</td>
    <td><button class="btn btn-sm ${u.is_active ? 'btn-danger' : 'btn-success'}" onclick="toggleActive(${u.id},${!u.is_active})">${u.is_active ? 'Deactivate' : 'Activate'}</button></td>
  </tr>`).join(''));
}

async function changeRole(uid, role) { const r = await apiPut(`/api/users/${uid}/role`, { role }); if (r.ok) toast('Role updated', 'ok'); else toast(r.error, 'err'); }
async function toggleActive(uid, val) { const r = await apiPut(`/api/users/${uid}/active`, { is_active: val }); if (r.ok) { toast(`User ${val ? 'activated' : 'deactivated'}`, 'ok'); pageUsers(); } else toast(r.error, 'err'); }

// ── Admin: Reports ────────────────────────────────────────────────────────────
async function pageReports() {
  html('main-content', `<div class="page-title">📄 Reports & Export</div><div class="page-sub">Generate and download fraud detection reports</div>
<div class="g2">
  <div class="card"><div class="card-head"><div class="card-title">📊 Export Data</div></div><div class="card-body">
    <p style="font-size:13px;color:var(--text2);margin-bottom:16px">Download complete transaction and fraud records for auditing and compliance.</p>
    <div style="display:flex;flex-direction:column;gap:10px">
      <button class="btn btn-primary" onclick="window.open('/api/reports/csv')">📥 Download CSV</button>
      <button class="btn btn-secondary" onclick="window.open('/api/reports/json')">📥 Download JSON</button>
      <button class="btn btn-secondary" onclick="window.print()">🖨️ Print PDF</button>
    </div>
  </div></div>
  <div class="card"><div class="card-head"><div class="card-title">📋 System Summary</div></div><div class="card-body" id="report-summary"><div class="empty">Loading...</div></div></div>
</div>`);
  const s = await apiGet('/api/admin/stats');
  html('report-summary', `
    <div style="display:grid;gap:8px;font-size:13px">
      <div style="display:flex;justify-content:space-between"><span style="color:var(--muted)">Total Transactions</span><b>${s.total || 0}</b></div>
      <div style="display:flex;justify-content:space-between"><span style="color:var(--muted)">Total Volume</span><b>${fmtAmt(s.total_amount)}</b></div>
      <div style="display:flex;justify-content:space-between"><span style="color:var(--muted)">Blocked</span><b style="color:var(--red)">${s.blocked || 0}</b></div>
      <div style="display:flex;justify-content:space-between"><span style="color:var(--muted)">Flagged</span><b style="color:var(--amber)">${s.flagged || 0}</b></div>
      <div style="display:flex;justify-content:space-between"><span style="color:var(--muted)">Allowed</span><b style="color:var(--green)">${s.allowed || 0}</b></div>
      <div style="display:flex;justify-content:space-between"><span style="color:var(--muted)">Open Alerts</span><b>${s.open_alerts || 0}</b></div>
      <div style="display:flex;justify-content:space-between"><span style="color:var(--muted)">Avg Risk Score</span><b>${(s.avg_risk || 0).toFixed(3)}</b></div>
      <hr style="border-color:var(--border)">
      <div style="font-size:11px;color:var(--muted)">Generated: ${new Date().toLocaleString()}</div>
    </div>`);
}

// ── Analytics ─────────────────────────────────────────────────────────────────
async function pageAnalytics() {
  html('main-content', '<div class="page-title">📊 Analytics</div><div class="page-sub">Fraud trends and detection statistics</div><div class="g2"><div class="card"><div class="card-head"><div class="card-title">📈 Transaction Volume Trend</div></div><div class="card-body"><div class="cc"><canvas id="ch-an-trend"></canvas></div></div></div><div class="card"><div class="card-head"><div class="card-title">🥧 Decision Distribution</div></div><div class="card-body"><div class="cc"><canvas id="ch-an-pie"></canvas></div></div></div><div class="card fw"><div class="card-head"><div class="card-title">⚡ Risk Score Distribution</div></div><div class="card-body"><div class="cc" style="height:200px"><canvas id="ch-an-risk"></canvas></div></div></div></div>');
  const [txnR, statsR] = await Promise.all([
    USER.role === 'customer' ? apiGet('/api/history?limit=200') : apiGet('/api/transactions/all?limit=500'),
    USER.role === 'customer' ? apiGet('/api/stats') : apiGet('/api/admin/stats')
  ]);
  const txns = (txnR.transactions || txnR.transactions || []);
  renderTrendChart('ch-an-trend', txns);
  renderPieChart('ch-an-pie', statsR);
  renderRiskHist('ch-an-risk', txns);
}

// ── Sys Admin: Model Monitoring ───────────────────────────────────────────────
async function pageModel() {
  html('main-content', `<div class="page-title">🤖 Model Monitoring</div><div class="page-sub">ML model performance and retraining pipeline</div>
<div style="margin-bottom:14px"><button class="btn btn-primary" id="btn-retrain" onclick="triggerRetrain()">🔄 Trigger Retraining</button></div>
<div class="g2">
  <div class="card fw"><div class="card-head"><div class="card-title">📈 Performance History</div></div><div class="card-body"><div class="cc" style="height:220px"><canvas id="ch-model"></canvas></div></div></div>
</div>
<div class="card"><div class="card-head"><div class="card-title">📋 Training Logs</div></div><div class="card-body"><div class="tbl-wrap"><table class="tbl"><thead><tr><th>#</th><th>Round</th><th>Accuracy</th><th>Precision</th><th>Recall</th><th>F1</th><th>FPR</th><th>Samples</th><th>Triggered By</th><th>Date</th></tr></thead><tbody id="model-log-body"></tbody></table></div></div></div>`);
  loadModelLogs();
}

async function loadModelLogs() {
  const r = await apiGet('/api/model/metrics');
  const logs = r.logs || [];
  html('model-log-body', logs.length ? logs.map(l => `<tr>
    <td>${l.id}</td><td>Round ${l.round_num}</td>
    <td style="color:var(--green)">${(+(l.accuracy || 0) * 100).toFixed(2)}%</td>
    <td>${(+(l.precision_s || 0) * 100).toFixed(2)}%</td>
    <td>${(+(l.recall_s || 0) * 100).toFixed(2)}%</td>
    <td>${(+(l.f1_score || 0) * 100).toFixed(2)}%</td>
    <td style="color:var(--red)">${(+(l.fpr || 0) * 100).toFixed(2)}%</td>
    <td>${l.n_samples || 0}</td><td>${l.triggered_by_name || 'System'}</td><td>${fmtTime(l.created_at)}</td>
  </tr>`).join('') : '<tr><td colspan=10 class="empty">No training logs yet. Click Trigger Retraining.</td></tr>');
  renderModelChart('ch-model', logs);
}

async function triggerRetrain() {
  const btn = el('btn-retrain'); btn.disabled = true; btn.textContent = '⏳ Training...';
  const r = await apiPost('/api/model/retrain', {});
  btn.disabled = false; btn.textContent = '🔄 Trigger Retraining';
  if (r.ok) { toast(`Round ${r.metrics.round_num} complete. Acc: ${(r.metrics.accuracy * 100).toFixed(2)}%`, 'ok'); loadModelLogs(); }
  else toast(r.error || 'Error', 'err');
}

// ── Sys Admin: Federated Learning ─────────────────────────────────────────────
function pageFederated() {
  html('main-content', `<div class="page-title">🔐 Federated Learning</div><div class="page-sub">Privacy-preserving distributed model training</div>
<div class="g3">
  <div class="stat"><div class="lb">Architecture</div><div class="vl" style="font-size:14px">FedAvg + HE + DP</div></div>
  <div class="stat"><div class="lb">Institutions</div><div class="vl">3</div></div>
  <div class="stat"><div class="lb">Privacy Budget ε</div><div class="vl">1.0</div></div>
</div>
<div class="g2">
  <div class="card"><div class="card-head"><div class="card-title">🏛️ How It Works</div></div><div class="card-body" style="font-size:13px;color:var(--text2);line-height:1.8">
    <b style="color:var(--text)">1. Local Training</b> — Each bank trains on its own data privately.<br>
    <b style="color:var(--text)">2. Gradient Compression</b> — Top-K 5% + 4-bit quantization (13× compression).<br>
    <b style="color:var(--text)">3. Differential Privacy</b> — Gaussian noise added (ε=1.0, δ=1e-5).<br>
    <b style="color:var(--text)">4. Secure Aggregation</b> — Encrypted gradients sent to central server.<br>
    <b style="color:var(--text)">5. Global Update</b> — Aggregated model distributed back to institutions.
  </div></div>
  <div class="card"><div class="card-head"><div class="card-title">🛡️ Privacy Guarantees</div></div><div class="card-body" style="font-size:13px;color:var(--text2);line-height:1.8">
    ✅ No raw customer data leaves any institution<br>
    ✅ Homomorphic encryption on gradient transmission<br>
    ✅ Differential privacy (ε-δ guarantee)<br>
    ✅ Staleness-aware weighted aggregation<br>
    ✅ GDPR Art. 25 compliant (Privacy by Design)
  </div></div>
</div>
<div style="text-align:center;margin-top:8px">
  <button class="btn btn-primary" onclick="runFedRound()">▶ Run Federated Round</button>
  <div id="fed-result" style="margin-top:16px"></div>
</div>`);
}

async function runFedRound() {
  const btn = event.target; btn.disabled = true; btn.textContent = '⏳ Running...';
  const r = await apiPost('/api/model/retrain', {});
  btn.disabled = false; btn.textContent = '▶ Run Federated Round';
  if (r.ok) {
    toast('Federated round complete', 'ok');
    html('fed-result', `<div class="result-box allow" style="text-align:left;max-width:500px;margin:0 auto">
      <div style="font-size:15px;font-weight:700;margin-bottom:8px">✓ Round Complete</div>
      <div style="font-size:12px;color:var(--text2)">Accuracy: <b style="color:var(--green)">${(r.metrics.accuracy * 100).toFixed(2)}%</b> &bull;
      Recall: <b>${(r.metrics.recall * 100).toFixed(2)}%</b> &bull; F1: <b>${(r.metrics.f1_score * 100).toFixed(2)}%</b></div>
    </div>`);
  } else toast(r.error, 'err');
}

// ── Architecture ──────────────────────────────────────────────────────────────
async function pageArch() {
  html('main-content', '<div class="page-title">🏛️ System Architecture</div><div class="page-sub">HEBAP-FDS layered ML pipeline</div><div id="arch-layers"></div>');
  const r = await apiGet('/api/architecture');
  html('arch-layers', (r.layers || []).map(l => `
    <div class="card" style="margin-bottom:12px;border-left:3px solid ${l.color}">
      <div class="card-head">
        <div class="card-title" style="font-size:15px">${l.icon} ${l.name}</div>
      </div>
      <div class="card-body">
        <p style="font-size:13px;color:var(--text2);margin-bottom:12px">${l.summary}</p>
        <div style="display:flex;flex-wrap:wrap;gap:6px">${(l.details || []).map(d => `<span class="tag" style="background:${l.color}22;color:${l.color}">${d}</span>`).join('')}</div>
      </div>
    </div>`).join(''));
}

// ── Compliance ────────────────────────────────────────────────────────────────
async function pageCompliance() {
  html('main-content', '<div class="page-title">⚖️ Compliance & Regulations</div><div class="page-sub">Regulatory alignment status</div><div id="comp-list"></div>');
  const r = await apiGet('/api/compliance');
  html('comp-list', `<div class="card"><div class="card-body">${(r.regulations || []).map(reg => `
    <div class="comp-row">
      <div class="cr-code">${reg.code}</div>
      <div class="cr-comp">${reg.name}</div>
      <div class="cr-comp">${reg.component}</div>
      <span class="badge badge-allow status-aligned">✓ ${reg.status}</span>
    </div>`).join('')}</div></div>`);
}

// ── Charts ────────────────────────────────────────────────────────────────────
const CHART_DEFAULTS = {
  responsive: true, maintainAspectRatio: false,
  plugins: { legend: { labels: { color: '#94a3b8', font: { size: 11 } } } },
};

function renderTrendChart(id, txns) {
  destroyChart(id);
  const c = el(id); if (!c) return;
  const days = {};
  txns.forEach(t => {
    const d = (t.created_at || '').slice(0, 10);
    if (!d) return;
    if (!days[d]) days[d] = { total: 0, blocked: 0, flagged: 0 };
    days[d].total++; if (t.decision === 'BLOCK') days[d].blocked++; if (t.decision === 'FLAG') days[d].flagged++;
  });
  const labels = Object.keys(days).sort().slice(-14);
  const make = (key, col) => ({ label: key, data: labels.map(d => days[d] ? days[d][key] : 0), borderColor: col, backgroundColor: col + '22', fill: true, tension: .4, pointRadius: 3 });
  charts[id] = new Chart(c, {
    type: 'line', data: { labels, datasets: [make('total', '#6366f1'), make('blocked', '#ef4444'), make('flagged', '#f59e0b')] },
    options: { ...CHART_DEFAULTS, scales: { x: { ticks: { color: '#4e627a', font: { size: 10 } }, grid: { color: 'rgba(99,102,241,.06)' } }, y: { ticks: { color: '#4e627a', font: { size: 10 } }, grid: { color: 'rgba(99,102,241,.06)' } } } }
  });
}

function renderPieChart(id, s) {
  destroyChart(id);
  const c = el(id); if (!c) return;
  charts[id] = new Chart(c, {
    type: 'doughnut',
    data: { labels: ['Allowed', 'Flagged', 'Blocked'], datasets: [{ data: [s.allowed || 0, s.flagged || 0, s.blocked || 0], backgroundColor: ['rgba(34,197,94,.7)', 'rgba(245,158,11,.7)', 'rgba(239,68,68,.7)'], borderWidth: 0 }] },
    options: { ...CHART_DEFAULTS, cutout: '65%' }
  });
}

function renderRiskHist(id, txns) {
  destroyChart(id);
  const c = el(id); if (!c) return;
  const bins = Array(10).fill(0);
  txns.forEach(t => { const b = Math.min(9, Math.floor((t.risk_score || 0) * 10)); bins[b]++; });
  charts[id] = new Chart(c, {
    type: 'bar',
    data: {
      labels: ['0-.1', '.1-.2', '.2-.3', '.3-.4', '.4-.5', '.5-.6', '.6-.7', '.7-.8', '.8-.9', '.9-1'],
      datasets: [{ label: 'Transactions', data: bins, backgroundColor: bins.map((_, i) => i >= 7 ? 'rgba(239,68,68,.7)' : i >= 5 ? 'rgba(245,158,11,.7)' : 'rgba(34,197,94,.7)'), borderRadius: 4 }]
    },
    options: { ...CHART_DEFAULTS, plugins: { legend: { display: false } }, scales: { x: { ticks: { color: '#4e627a', font: { size: 10 } }, grid: { display: false } }, y: { ticks: { color: '#4e627a', font: { size: 10 } }, grid: { color: 'rgba(99,102,241,.06)' } } } }
  });
}

function renderModelChart(id, logs) {
  destroyChart(id);
  const c = el(id); if (!c) return;
  const sorted = [...logs].reverse();
  const labels = sorted.map(l => `R${l.round_num}`);
  const make = (key, col, label) => ({ label, data: sorted.map(l => +(l[key] || 0) * 100), borderColor: col, backgroundColor: col + '22', fill: false, tension: .4, pointRadius: 3 });
  charts[id] = new Chart(c, {
    type: 'line', data: { labels, datasets: [make('accuracy', '#22c55e', 'Accuracy %'), make('precision_s', '#6366f1', 'Precision %'), make('recall_s', '#f59e0b', 'Recall %'), make('f1_score', '#06b6d4', 'F1 %')] },
    options: { ...CHART_DEFAULTS, scales: { x: { ticks: { color: '#4e627a', font: { size: 10 } }, grid: { color: 'rgba(99,102,241,.06)' } }, y: { ticks: { color: '#4e627a', font: { size: 10 }, callback: v => v.toFixed(1) + '%' }, grid: { color: 'rgba(99,102,241,.06)' } } } }
  });
}

// ── Bootstrap ─────────────────────────────────────────────────────────────────
document.addEventListener('DOMContentLoaded', init);
document.addEventListener('click', e => { if (notifOpen && !e.target.closest('#notif-panel') && !e.target.closest('.notif-btn')) { notifOpen = false; el('notif-panel').classList.remove('open'); } });
