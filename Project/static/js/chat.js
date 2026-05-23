/* AccessBank AI Support — frontend */

const CHATS_STORAGE_KEY = 'accessbank_chat_threads_v1';
const THEME_STORAGE_KEY = 'accessbank_theme';

let sessionId = generateUUID();
let currentCaseId = null;
let isLoading = false;
let activeTab = 'chat';
let chats = [];
let activeChatId = null;

// ── Init ───────────────────────────────────────────────────
document.addEventListener('DOMContentLoaded', () => {
  initTheme();
  loadChatsFromStorage();
  if (chats.length === 0) {
    createChatThread({ activate: true });
  } else {
    activateChat(chats[0].id);
  }
  initParticles();
  loadRecentCases();
  setTimeout(() => document.getElementById('message-input')?.focus(), 300);
});

// ── Theme ──────────────────────────────────────────────────
function initTheme() {
  const saved = localStorage.getItem(THEME_STORAGE_KEY) || 'dark';
  applyTheme(saved);
}

function toggleTheme() {
  const current = document.documentElement.getAttribute('data-theme') || 'dark';
  applyTheme(current === 'dark' ? 'light' : 'dark');
}

function applyTheme(theme) {
  document.documentElement.setAttribute('data-theme', theme);
  localStorage.setItem(THEME_STORAGE_KEY, theme);
  const darkIcon = document.querySelector('.theme-icon-dark');
  const lightIcon = document.querySelector('.theme-icon-light');
  if (darkIcon && lightIcon) {
    darkIcon.classList.toggle('hidden', theme === 'light');
    lightIcon.classList.toggle('hidden', theme !== 'light');
  }
}

// ── Chat threads (ChatGPT-style) ───────────────────────────
function loadChatsFromStorage() {
  try {
    chats = JSON.parse(localStorage.getItem(CHATS_STORAGE_KEY) || '[]');
  } catch {
    chats = [];
  }
}

function saveChatsToStorage() {
  localStorage.setItem(CHATS_STORAGE_KEY, JSON.stringify(chats.slice(0, 50)));
}

function getActiveChat() {
  return chats.find(c => c.id === activeChatId);
}

function createChatThread({ activate = false, title = 'New conversation' } = {}) {
  const chat = {
    id: generateUUID(),
    sessionId: generateUUID(),
    title,
    messages: [],
    caseId: null,
    closed: false,
    state: 'idle',
    department: null,
    issue_summary: null,
    language: 'en',
    updatedAt: Date.now(),
  };
  chats.unshift(chat);
  saveChatsToStorage();
  if (activate) activateChat(chat.id);
  renderChatHistory();
  return chat;
}

async function activateChat(chatId) {
  const chat = chats.find(c => c.id === chatId);
  if (!chat) return;

  persistActiveChatMessages();
  activeChatId = chatId;
  sessionId = chat.sessionId;

  document.getElementById('active-chat-title').textContent = chat.title;
  document.getElementById('active-chat-lang').textContent = chat.language ? langLabel(chat.language) : '';

  renderMessagesFromChat(chat);
  hideDeptAlert();
  document.getElementById('case-created-banner').classList.add('hidden');
  currentCaseId = chat.caseId;

  if (chat.caseId) {
    document.getElementById('case-created-banner').classList.remove('hidden');
    document.getElementById('case-created-id').textContent = chat.caseId;
  }

  try {
    await fetch('/api/session/restore', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        session_id: chat.sessionId,
        history: chat.messages,
        state: chat.closed ? 'idle' : chat.state,
        department: chat.department,
        issue_summary: chat.issue_summary,
        language: chat.language,
        closed: chat.closed,
      }),
    });
  } catch (e) {
    console.warn('Session restore failed', e);
  }

  renderChatHistory();
}

function persistActiveChatMessages() {
  const chat = getActiveChat();
  if (!chat) return;
  const area = document.getElementById('messages-area');
  const bubbles = area.querySelectorAll('.message');
  if (bubbles.length === 0 && chat.messages.length === 0) return;

  if (chat.messages.length === 0 && !area.querySelector('.welcome-message')) {
    // keep existing stored messages
  }
  chat.updatedAt = Date.now();
  saveChatsToStorage();
}

function renderMessagesFromChat(chat) {
  const area = document.getElementById('messages-area');
  area.innerHTML = '';
  if (!chat.messages.length) {
    renderWelcomeMessage();
    return;
  }
  chat.messages.forEach(m => appendMessage(m.role, m.content, false));
  scrollToBottom();
}

function renderChatHistory() {
  const list = document.getElementById('chat-history-list');
  if (!list) return;

  if (chats.length === 0) {
    list.innerHTML = '<p class="sidebar-hint">No conversations yet</p>';
    return;
  }

  list.innerHTML = chats.map(c => {
    const date = new Date(c.updatedAt).toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
    const cls = ['chat-history-item', c.id === activeChatId ? 'active' : '', c.caseId ? 'case-chat' : ''].filter(Boolean).join(' ');
    return `
      <button type="button" class="${cls}" onclick="activateChat('${c.id}')">
        <span class="chat-history-item-title">${escapeHtml(c.title)}</span>
        <span class="chat-history-item-meta">${c.caseId ? c.caseId + ' · ' : ''}${date}</span>
      </button>`;
  }).join('');
}

function updateActiveChatFromResponse(data, userText, assistantText) {
  const chat = getActiveChat();
  if (!chat) return;

  chat.messages.push({ role: 'user', content: userText });
  chat.messages.push({ role: 'assistant', content: assistantText });
  if (data.language) chat.language = data.language;

  if (!chat.title || chat.title === 'New conversation') {
    chat.title = userText.slice(0, 42) + (userText.length > 42 ? '…' : '');
  }

  if (data.collecting || data.status_badge === 'issue_detected') {
    chat.state = 'collecting';
    chat.department = data.department || chat.department;
  }

  chat.updatedAt = Date.now();
  saveChatsToStorage();
  renderChatHistory();
  document.getElementById('active-chat-title').textContent = chat.title;
  document.getElementById('active-chat-lang').textContent = langLabel(chat.language);
}

function finalizeChatWithCase(caseId, issueSummary) {
  const chat = getActiveChat();
  if (!chat) return;
  chat.caseId = caseId;
  chat.closed = true;
  chat.state = 'idle';
  chat.title = `Case ${caseId}`;
  chat.updatedAt = Date.now();
  saveChatsToStorage();
  renderChatHistory();
  document.getElementById('active-chat-title').textContent = chat.title;
}

async function startNewChat() {
  persistActiveChatMessages();
  const prev = getActiveChat();
  if (prev?.sessionId) {
    try {
      await fetch('/api/session/reset', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ session_id: prev.sessionId }),
      });
    } catch (e) {}
  }
  createChatThread({ activate: true });
  renderWelcomeMessage();
  hideDeptAlert();
  document.getElementById('case-created-banner').classList.add('hidden');
  currentCaseId = null;
  const qa = document.getElementById('quick-actions');
  if (qa) qa.style.opacity = '1';
  showToast('New conversation started', 'info');
}

async function startNewChatAfterCase(caseId) {
  finalizeChatWithCase(caseId);
  await new Promise(r => setTimeout(r, 1200));
  await startNewChat();
  showToast('New chat ready — start your next request', 'info');
}

// ── Tab switching ──────────────────────────────────────────
function switchTab(tab) {
  activeTab = tab;
  document.querySelectorAll('.tab-section').forEach(s => s.classList.remove('active'));
  document.querySelectorAll('.nav-tab').forEach(t => t.classList.remove('active'));
  document.getElementById(`section-${tab}`).classList.add('active');
  document.getElementById(`tab-${tab}`).classList.add('active');
  document.getElementById('app-layout').classList.toggle('cases-mode', tab === 'cases');
  if (tab === 'cases') loadRecentCases();
}

// ── Welcome ────────────────────────────────────────────────
function renderWelcomeMessage() {
  const area = document.getElementById('messages-area');
  area.innerHTML = `
    <div class="welcome-message">
      <div class="welcome-avatar">A</div>
      <div class="welcome-name">Hi, I'm Aria</div>
      <div class="welcome-desc">
        Your AccessBank AI assistant. Ask about services in <strong>English</strong>, <strong>Azerbaijani</strong>, or <strong>Russian</strong> — I'll reply in the same language.
      </div>
      <div class="welcome-features">
        <span class="welcome-feat">💳 Cards</span>
        <span class="welcome-feat">🔄 Transfers</span>
        <span class="welcome-feat">📱 Digital</span>
        <span class="welcome-feat">⚡ Escalation</span>
      </div>
    </div>`;
}

function sendQuick(text) {
  const input = document.getElementById('message-input');
  input.value = text;
  autoResize(input);
  sendMessage();
  const qa = document.getElementById('quick-actions');
  if (qa) qa.style.opacity = '0.5';
}

// ── Send message ─────────────────────────────────────────────
async function sendMessage() {
  if (isLoading) return;
  const chat = getActiveChat();
  if (chat?.closed) {
    showToast('This case chat is closed. Start a new conversation.', 'info');
    return;
  }

  const input = document.getElementById('message-input');
  const text = input.value.trim();
  if (!text) return;

  input.value = '';
  autoResize(input);
  updateCharCount('');

  appendMessage('user', text);
  scrollToBottom();
  setLoading(true);

  try {
    const res = await fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ message: text, session_id: sessionId }),
    });

    let data;
    try {
      data = await res.json();
    } catch (parseErr) {
      setLoading(false);
      appendMessage('assistant', '⚠️ Invalid server response. Please restart the app.');
      console.error(parseErr);
      return;
    }

    setLoading(false);

    if (!res.ok) {
      appendMessage('assistant', `⚠️ ${data.error || 'Server error.'}`);
      return;
    }

    if (!data.reply || !String(data.reply).trim()) {
      data.reply = data.case_created && data.case_id
        ? `Your case **${data.case_id}** has been created.`
        : 'I received your message.';
    }

    if (data.intent === 'ISSUE' && data.department && data.collecting) {
      showDeptAlert(data.department, data.department_icon, data.department_color);
    } else {
      hideDeptAlert();
    }

    appendMessage('assistant', data.reply);
    updateActiveChatFromResponse(data, text, data.reply);

    if (data.case_created && data.case_id) {
      currentCaseId = data.case_id;
      showCaseCreatedBanner(data.case_id);
      hideDeptAlert();
      if (data.email_sent) {
        showToast('Case created & email sent', 'success');
      } else if (data.email_error) {
        showToast(`Case saved — email failed: ${data.email_error}`, 'error');
      } else {
        showToast('Case created', 'success');
      }
      loadRecentCases();

      if (data.start_new_chat) {
        await startNewChatAfterCase(data.case_id);
      }
    }

    scrollToBottom();
  } catch (err) {
    setLoading(false);
    appendMessage('assistant', '⚠️ Connection error. Please try again.');
    console.error(err);
  }
}

// ── Messages ───────────────────────────────────────────────
function appendMessage(role, content, saveToChat = true) {
  const area = document.getElementById('messages-area');
  const welcome = area.querySelector('.welcome-message');
  if (welcome) welcome.remove();

  const now = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  const avatarContent = role === 'assistant' ? 'A' : '👤';

  const msgEl = document.createElement('div');
  msgEl.className = `message ${role}`;
  msgEl.innerHTML = `
    <div class="message-avatar">${avatarContent}</div>
    <div class="message-content">
      <div class="message-bubble">${formatMessageContent(content)}</div>
      <span class="message-time">${now}</span>
    </div>`;
  area.appendChild(msgEl);

  if (saveToChat) {
    const chat = getActiveChat();
    if (chat && !chat.messages.some(m => m.role === role && m.content === content)) {
      // messages saved in batch after API response
    }
  }
}

function formatMessageContent(text) {
  if (!text) return '';
  let html = text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  html = html.replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>');
  html = html.replace(/\*(.*?)\*/g, '<em>$1</em>');
  html = html.replace(/^\d+\.\s+(.+)$/gm, '<li>$1</li>');
  html = html.replace(/^[-•]\s+(.+)$/gm, '<li>$1</li>');
  html = html.replace(/(<li>[\s\S]*?<\/li>)+/g, m => m.includes('<ol>') ? m : `<ul>${m}</ul>`);
  html = html.split(/\n\n+/).map(para => {
    para = para.trim();
    if (!para) return '';
    if (para.startsWith('<ul>') || para.startsWith('<li>')) return para;
    return `<p>${para.replace(/\n/g, '<br>')}</p>`;
  }).join('');
  return html || `<p>${escapeHtml(text)}</p>`;
}

function setLoading(state) {
  isLoading = state;
  const indicator = document.getElementById('typing-indicator');
  const btn = document.getElementById('send-btn');
  const input = document.getElementById('message-input');
  if (state) {
    indicator.classList.remove('hidden');
    btn.disabled = true;
    input.disabled = true;
    scrollToBottom();
  } else {
    indicator.classList.add('hidden');
    btn.disabled = false;
    input.disabled = false;
    input.focus();
  }
}

function showDeptAlert(dept, icon, color) {
  document.getElementById('dept-alert-icon').textContent = icon || '🏦';
  document.getElementById('dept-alert-name').textContent = `Routing to ${dept}`;
  const alert = document.getElementById('dept-alert');
  if (color) alert.style.borderBottomColor = color + '55';
  alert.classList.remove('hidden');
}

function hideDeptAlert() {
  document.getElementById('dept-alert').classList.add('hidden');
}

function showCaseCreatedBanner(caseId) {
  document.getElementById('case-created-id').textContent = caseId;
  document.getElementById('case-created-banner').classList.remove('hidden');
}

function viewCreatedCase() {
  if (!currentCaseId) return;
  switchTab('cases');
  document.getElementById('case-id-input').value = currentCaseId;
  lookupCase();
}

// ── Cases tab (unchanged logic) ────────────────────────────
async function lookupCase() {
  const caseId = document.getElementById('case-id-input').value.trim().toUpperCase();
  if (!caseId) return;
  const resultEl = document.getElementById('case-result');
  const errorEl = document.getElementById('case-error');
  resultEl.classList.add('hidden');
  errorEl.classList.add('hidden');
  try {
    const res = await fetch(`/api/case/${caseId}`);
    const data = await res.json();
    if (!res.ok || data.error) {
      document.getElementById('case-error-msg').textContent = data.error || 'Case not found';
      errorEl.classList.remove('hidden');
      return;
    }
    renderCaseResult(data);
    resultEl.classList.remove('hidden');
  } catch {
    document.getElementById('case-error-msg').textContent = 'Connection error.';
    errorEl.classList.remove('hidden');
  }
}

function renderCaseResult(data) {
  document.getElementById('cr-id').textContent = data.case_id;
  document.getElementById('cr-name').textContent = data.customer_name || '—';
  document.getElementById('cr-issue').textContent = data.issue_description || data.issue_summary || '—';
  document.getElementById('cr-email').textContent = data.email_sent ? '✅ Sent' : '❌ Not sent';
  document.getElementById('cr-dept').textContent = `${data.department_icon || ''} ${data.department}`;
  if (data.created_at) {
    document.getElementById('cr-created').textContent = new Date(data.created_at).toLocaleString();
  }
  const badge = document.getElementById('cr-status-badge');
  badge.textContent = data.status;
  badge.className = `case-status-badge ${data.status}`;
  updateTimeline(data.status);
  window._currentLookupCaseId = data.case_id;
}

function updateTimeline(status) {
  const order = ['Open', 'Pending', 'Resolved', 'Closed'];
  const idx = order.indexOf(status);
  order.forEach((s, i) => {
    const el = document.getElementById(`tl-${s.toLowerCase()}`);
    el.className = 'timeline-item';
    if (i < idx) el.classList.add('completed');
    else if (i === idx) el.classList.add('active');
  });
}

async function updateStatus(newStatus) {
  const caseId = window._currentLookupCaseId;
  if (!caseId) return;
  try {
    const res = await fetch(`/api/case/${caseId}/status`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ status: newStatus }),
    });
    const data = await res.json();
    if (data.success) {
      document.getElementById('cr-status-badge').textContent = newStatus;
      document.getElementById('cr-status-badge').className = `case-status-badge ${newStatus}`;
      updateTimeline(newStatus);
      showToast(`Status: ${newStatus}`, 'success');
      loadRecentCases();
    }
  } catch {
    showToast('Failed to update status', 'error');
  }
}

async function loadRecentCases() {
  const listEl = document.getElementById('cases-list');
  try {
    const res = await fetch('/api/cases');
    const cases = await res.json();
    if (!cases?.length) {
      listEl.innerHTML = '<div class="cases-empty"><div class="cases-empty-icon">📋</div><p>No cases yet.</p></div>';
      return;
    }
    listEl.innerHTML = cases.map(c => {
      const date = c.created_at ? new Date(c.created_at).toLocaleDateString() : '—';
      return `
        <div class="case-row" onclick="openCaseFromList('${c.case_id}')">
          <div class="case-row-icon" style="background:${c.department_color}22;border:1px solid ${c.department_color}44">${c.department_icon || '🏦'}</div>
          <div class="case-row-info">
            <div class="case-row-id">${c.case_id}</div>
            <div class="case-row-dept">${c.department}</div>
            <div class="case-row-issue">${escapeHtml(c.issue_summary || 'Banking issue')}</div>
          </div>
          <div class="case-row-meta">
            <span class="case-status-badge ${c.status}" style="font-size:10px;padding:3px 10px">${c.status}</span>
            <span class="case-row-date">${date}</span>
          </div>
        </div>`;
    }).join('');
  } catch {
    listEl.innerHTML = '<div class="cases-empty"><p>Failed to load cases.</p></div>';
  }
}

function openCaseFromList(caseId) {
  switchTab('cases');
  document.getElementById('case-id-input').value = caseId;
  lookupCase();
}

// ── Particles ──────────────────────────────────────────────
function initParticles() {
  const canvas = document.getElementById('particles-canvas');
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  const resize = () => { canvas.width = window.innerWidth; canvas.height = window.innerHeight; };
  resize();
  window.addEventListener('resize', resize);
  const particles = Array.from({ length: 40 }, () => ({
    x: Math.random() * canvas.width,
    y: Math.random() * canvas.height,
    vx: (Math.random() - 0.5) * 0.25,
    vy: (Math.random() - 0.5) * 0.25,
    r: Math.random() * 1.2 + 0.3,
    alpha: Math.random() * 0.35 + 0.08,
  }));
  function draw() {
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    particles.forEach(p => {
      p.x += p.vx; p.y += p.vy;
      if (p.x < 0) p.x = canvas.width;
      if (p.x > canvas.width) p.x = 0;
      if (p.y < 0) p.y = canvas.height;
      if (p.y > canvas.height) p.y = 0;
      ctx.beginPath();
      ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
      ctx.fillStyle = `rgba(59,130,246,${p.alpha})`;
      ctx.fill();
    });
    requestAnimationFrame(draw);
  }
  draw();
}

function showToast(message, type = 'info') {
  const container = document.getElementById('toast-container');
  const icons = { success: '✅', error: '❌', info: 'ℹ️' };
  const toast = document.createElement('div');
  toast.className = `toast ${type}`;
  toast.innerHTML = `<span>${icons[type]}</span><span>${escapeHtml(message)}</span>`;
  container.appendChild(toast);
  setTimeout(() => {
    toast.style.animation = 'toastOut 0.3s ease forwards';
    setTimeout(() => toast.remove(), 300);
  }, 3500);
}

function handleKeyDown(e) {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault();
    sendMessage();
  }
}

function autoResize(el) {
  el.style.height = 'auto';
  el.style.height = Math.min(el.scrollHeight, 140) + 'px';
  updateCharCount(el.value);
}

function updateCharCount(value) {
  const el = document.getElementById('char-count');
  if (el) el.textContent = `${(value || '').length}/1000`;
}

function scrollToBottom() {
  const area = document.getElementById('messages-area');
  if (area) setTimeout(() => { area.scrollTop = area.scrollHeight; }, 80);
}

function generateUUID() {
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, c => {
    const r = Math.random() * 16 | 0;
    return (c === 'x' ? r : (r & 0x3 | 0x8)).toString(16);
  });
}

function escapeHtml(str) {
  return String(str).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

function langLabel(code) {
  return { en: 'English', az: 'Azerbaijani', ru: 'Russian' }[code] || code;
}

// Legacy alias
function resetConversation() {
  startNewChat();
}
