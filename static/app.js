const $ = (id) => document.getElementById(id);
let authMode = 'login';
let currentUsername = '';
let pollTimer = null;
let seenEvents = new Set();

function showNotice(message, isError = false) {
  const box = $('auth-message');
  box.textContent = message;
  box.classList.remove('hidden', 'error');
  if (isError) box.classList.add('error');
}
function clearNotice() { $('auth-message').classList.add('hidden'); }
function setAuthMode(mode) {
  authMode = mode;
  clearNotice();
  const registering = mode === 'register';
  $('login-tab').classList.toggle('active', !registering);
  $('register-tab').classList.toggle('active', registering);
  $('auth-title').textContent = registering ? 'Create your account' : 'Welcome back';
  $('auth-subtitle').textContent = registering ? 'Create a ConnectX account to join the conversation.' : 'Sign in to continue to your ConnectX workspace.';
  $('auth-submit').querySelector('span').textContent = registering ? 'Create account' : 'Sign in';
  $('password').autocomplete = registering ? 'new-password' : 'current-password';
  $('password-hint').classList.toggle('hidden', !registering);
}
$('login-tab').addEventListener('click', () => setAuthMode('login'));
$('register-tab').addEventListener('click', () => setAuthMode('register'));

async function api(path, body) {
  const options = { method: body === undefined ? 'GET' : 'POST', headers: { 'Content-Type': 'application/json' }, credentials: 'same-origin' };
  if (body !== undefined) options.body = JSON.stringify(body);
  const response = await fetch(path, options);
  let data;
  try { data = await response.json(); } catch { data = { ok: false, error: 'Unexpected server response.' }; }
  if (!response.ok || data.ok === false) throw new Error(data.error || 'Request failed.');
  return data;
}

$('auth-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  clearNotice();
  const username = $('username').value.trim();
  const password = $('password').value;
  const button = $('auth-submit');
  button.disabled = true;
  button.querySelector('span').textContent = authMode === 'register' ? 'Creating account...' : 'Signing in...';
  try {
    if (authMode === 'register') {
      await api('/api/register', { username, password });
      setAuthMode('login');
      $('username').value = username;
      $('password').value = '';
      showNotice('Account created successfully. Please sign in.');
    } else {
      const result = await api('/api/login', { username, password });
      currentUsername = result.username;
      enterChat();
    }
  } catch (error) {
    showNotice(error.message, true);
  } finally {
    button.disabled = false;
    button.querySelector('span').textContent = authMode === 'register' ? 'Create account' : 'Sign in';
  }
});

function enterChat() {
  $('auth-view').classList.add('hidden');
  $('chat-view').classList.remove('hidden');
  $('self-name').textContent = currentUsername;
  $('self-avatar').textContent = currentUsername.charAt(0).toUpperCase();
  $('detail-user').textContent = `Authenticated user: ${currentUsername}`;
  $('server-status').textContent = 'Online · TCP connected';
  $('messages').querySelectorAll('.message-row, .system-event').forEach(node => node.remove());
  addSystemEvent(`${currentUsername} joined the chat`);
  pollMessages();
  if (pollTimer) clearInterval(pollTimer);
  pollTimer = setInterval(pollMessages, 700);
}

function addSystemEvent(text) {
  const node = document.createElement('div');
  node.className = 'system-event';
  node.textContent = `✳ ${text}`;
  $('messages').appendChild(node);
  $('messages').scrollTop = $('messages').scrollHeight;
}
function addMessage(item) {
  const key = `${item.username}|${item.timestamp}|${item.message}`;
  if (seenEvents.has(key)) return;
  seenEvents.add(key);
  const row = document.createElement('div');
  row.className = 'message-row';
  const avatar = document.createElement('div');
  avatar.className = 'message-avatar';
  avatar.textContent = (item.username || '?').charAt(0).toUpperCase();
  const content = document.createElement('div');
  content.className = 'message-content';
  const meta = document.createElement('div');
  meta.className = 'message-meta';
  const name = document.createElement('strong');
  name.textContent = item.username;
  const time = document.createElement('time');
  time.textContent = new Date(item.timestamp * 1000).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  const message = document.createElement('div');
  message.className = 'message-text';
  message.textContent = item.message;
  meta.append(name, time);
  content.append(meta, message);
  row.append(avatar, content);
  $('messages').appendChild(row);
  $('messages').scrollTop = $('messages').scrollHeight;
}
function renderMembers(members) {
  $('member-count').textContent = members.length;
  const list = $('members-list');
  list.replaceChildren();
  members.forEach(name => {
    const item = document.createElement('div');
    item.className = 'member';
    const avatar = document.createElement('div');
    avatar.className = 'member-avatar';
    avatar.textContent = name.charAt(0).toUpperCase();
    const label = document.createElement('span');
    label.textContent = name === currentUsername ? `${name} (you)` : name;
    const dot = document.createElement('i');
    dot.className = 'online-dot';
    item.append(avatar, label, dot);
    list.appendChild(item);
  });
}
async function pollMessages() {
  try {
    const data = await api('/api/poll', {});
    data.messages.forEach(addMessage);
    renderMembers(data.members);
    $('server-status').textContent = 'Online · TCP connected';
  } catch (error) {
    if (error.message.includes('log in')) return;
    $('server-status').textContent = 'Connection interrupted';
  }
}
$('message-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  const input = $('message-input');
  const message = input.value.trim();
  if (!message) return;
  try {
    await api('/api/send', { message });
    input.value = '';
    input.focus();
    pollMessages();
  } catch (error) {
    addSystemEvent(error.message);
  }
});
$('logout-btn').addEventListener('click', async () => {
  if (pollTimer) clearInterval(pollTimer);
  try { await api('/api/logout', {}); } catch { /* local UI still returns to sign-in */ }
  currentUsername = '';
  seenEvents.clear();
  $('chat-view').classList.add('hidden');
  $('auth-view').classList.remove('hidden');
  $('password').value = '';
  $('username').value = '';
  setAuthMode('login');
});
$('details-btn').addEventListener('click', () => $('connection-details').classList.toggle('hidden'));

(async function boot() {
  try {
    const me = await api('/api/me');
    currentUsername = me.username;
    enterChat();
  } catch {
    $('auth-view').classList.remove('hidden');
    $('chat-view').classList.add('hidden');
  }
})();
