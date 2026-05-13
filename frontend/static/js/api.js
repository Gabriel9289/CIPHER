const API = "http://127.0.0.1:8000";
let ws     = null;

// --- Storage ||||||||||||||-
const getToken   = ()  => localStorage.getItem("cp_token");
const setToken   = (t) => localStorage.setItem("cp_token", t);
const getUser    = ()  => JSON.parse(localStorage.getItem("cp_user") || "null");
const setUser    = (u) => localStorage.setItem("cp_user", JSON.stringify(u));
const clearAuth  = ()  => {
  localStorage.removeItem("cp_token");
  localStorage.removeItem("cp_user");
};
const isLoggedIn = () => !!getToken();

const authHeaders = () => ({
  "Authorization": `Bearer ${getToken()}`
});

const jsonAuthHeaders = () => ({
  "Content-Type":  "application/json",
  "Authorization": `Bearer ${getToken()}`
});

// --- Auth ||||||||||||||----
async function apiRegister(data) {
  const r = await fetch(`${API}/auth/register`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data)
  });
  return [r.status, await r.json()];
}

async function apiLogin(email, password) {
  const r = await fetch(`${API}/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password })
  });
  return [r.status, await r.json()];
}

async function apiMe() {
  const r = await fetch(`${API}/auth/me`, { headers: authHeaders() });
  return [r.status, await r.json()];
}

async function apiSearchUsers(q) {
  const r = await fetch(`${API}/auth/search?q=${encodeURIComponent(q)}`,
    { headers: authHeaders() });
  return [r.status, await r.json()];
}

// --- Contacts ||||||||||||||
async function apiGetContacts() {
  const r = await fetch(`${API}/contacts/`, { headers: authHeaders() });
  return [r.status, await r.json()];
}

async function apiAddContact(username, nickname = null) {
  const r = await fetch(`${API}/contacts/`, {
    method: "POST",
    headers: jsonAuthHeaders(),
    body: JSON.stringify({ username, nickname })
  });
  return [r.status, await r.json()];
}

async function apiRemoveContact(username) {
  const r = await fetch(`${API}/contacts/${username}`, {
    method: "DELETE", headers: authHeaders()
  });
  return r.status;
}

// --- Conversations -------------------
async function apiGetConversations() {
  const r = await fetch(`${API}/conversations`, { headers: authHeaders() });
  return [r.status, await r.json()];
}

async function apiStartConversation(username) {
  const r = await fetch(`${API}/conversations/${username}`, {
    method: "POST", headers: authHeaders()
  });
  return [r.status, await r.json()];
}

async function apiGetMessages(convId, skip = 0) {
  const r = await fetch(`${API}/conversations/${convId}/messages?skip=${skip}`,
    { headers: authHeaders() });
  return [r.status, await r.json()];
}

async function apiSendMessage(convId, body) {
  const r = await fetch(`${API}/conversations/${convId}/messages`, {
    method: "POST",
    headers: jsonAuthHeaders(),
    body: JSON.stringify({ body })
  });
  return [r.status, await r.json()];
}

async function apiMarkRead(convId) {
  const r = await fetch(`${API}/conversations/${convId}/read`, {
    method: "POST", headers: authHeaders()
  });
  return [r.status, await r.json()];
}

// --- Groups ||||||||||||||--
async function apiGetGroups() {
  const r = await fetch(`${API}/groups/`, { headers: authHeaders() });
  return [r.status, await r.json()];
}

async function apiCreateGroup(name, description, usernames) {
  const r = await fetch(`${API}/groups/`, {
    method: "POST",
    headers: jsonAuthHeaders(),
    body: JSON.stringify({ name, description, usernames })
  });
  return [r.status, await r.json()];
}

async function apiGetGroup(groupId) {
  const r = await fetch(`${API}/groups/${groupId}`, { headers: authHeaders() });
  return [r.status, await r.json()];
}

async function apiGetGroupMessages(groupId, skip = 0) {
  const r = await fetch(`${API}/groups/${groupId}/messages?skip=${skip}`,
    { headers: authHeaders() });
  return [r.status, await r.json()];
}

async function apiSendGroupMessage(groupId, body) {
  const r = await fetch(`${API}/groups/${groupId}/messages`, {
    method: "POST",
    headers: jsonAuthHeaders(),
    body: JSON.stringify({ body })
  });
  return [r.status, await r.json()];
}

async function apiAddGroupMember(groupId, username) {
  const r = await fetch(`${API}/groups/${groupId}/members`, {
    method: "POST",
    headers: jsonAuthHeaders(),
    body: JSON.stringify({ username })
  });
  return [r.status, await r.json()];
}

async function apiRemoveGroupMember(groupId, username) {
  const r = await fetch(`${API}/groups/${groupId}/members/${username}`, {
    method: "DELETE", headers: authHeaders()
  });
  return r.status;
}

// --- WebSocket ----====-
function connectDMSocket(convId, onMessage) {
  if (ws) ws.close();
  ws = new WebSocket(
    `ws://127.0.0.1:8000/ws/dm/${convId}?token=${getToken()}`
  );
  ws.onopen    = () => startHeartbeat();
  ws.onmessage = (e) => {
    const msg = JSON.parse(e.data);
    if (msg.type !== "pong") onMessage(msg);
  };
  ws.onclose   = () => stopHeartbeat();
}

function connectGroupSocket(groupId, onMessage) {
  if (ws) ws.close();
  ws = new WebSocket(
    `ws://127.0.0.1:8000/ws/group/${groupId}?token=${getToken()}`
  );
  ws.onopen    = () => startHeartbeat();
  ws.onmessage = (e) => {
    const msg = JSON.parse(e.data);
    if (msg.type !== "pong") onMessage(msg);
  };
  ws.onclose   = () => stopHeartbeat();
}

let heartbeatInterval = null;

function startHeartbeat() {
  stopHeartbeat();
  heartbeatInterval = setInterval(() => {
    if (ws?.readyState === WebSocket.OPEN)
      ws.send(JSON.stringify({ type: "ping" }));
  }, 25000);
}

function stopHeartbeat() {
  if (heartbeatInterval) {
    clearInterval(heartbeatInterval);
    heartbeatInterval = null;
  }
}

function closeSocket() {
  if (ws) { ws.close(); ws = null; }
  stopHeartbeat();
}

// --- UI Helpers ----====
function showToast(msg, type = "") {
  let el = document.getElementById("toast");
  if (!el) {
    el = document.createElement("div");
    el.id = "toast";
    el.className = "toast";
    document.body.appendChild(el);
  }
  el.textContent = msg;
  el.className   = `toast ${type} show`;
  setTimeout(() => el.className = `toast ${type}`, 2500);
}

function timeAgo(iso) {
  const d    = new Date(iso);
  const now  = new Date();
  const diff = (now - d) / 1000;

  if (diff < 60)    return "now";
  if (diff < 3600)  return `${Math.floor(diff / 60)}m`;
  if (diff < 86400) return d.toLocaleTimeString("en-ZA", {
    hour: "2-digit", minute: "2-digit"
  });
  return d.toLocaleDateString("en-ZA", { day: "numeric", month: "short" });
}

function fullTime(iso) {
  return new Date(iso).toLocaleTimeString("en-ZA", {
    hour: "2-digit", minute: "2-digit"
  });
}

function sameDay(iso1, iso2) {
  const a = new Date(iso1).toDateString();
  const b = new Date(iso2).toDateString();
  return a === b;
}

function dateSepLabel(iso) {
  const d    = new Date(iso);
  const now  = new Date();
  const diff = (now - d) / 86400000;
  if (diff < 1)  return "Today";
  if (diff < 2)  return "Yesterday";
  return d.toLocaleDateString("en-ZA", {
    weekday: "long", day: "numeric", month: "long"
  });
}

function avatarEl(name, size = 48, avatarUrl = null) {
  const letter = (name || "?")[0].toUpperCase();
  const div    = document.createElement("div");
  div.className = "avatar";
  div.style.cssText =
    `width:${size}px;height:${size}px;font-size:${Math.floor(size * 0.38)}px;
     background:var(--accent-dim);color:#fff`;
  if (avatarUrl) {
    const img    = document.createElement("img");
    img.src      = avatarUrl;
    img.onerror  = () => { div.innerHTML = letter; };
    div.appendChild(img);
  } else {
    div.textContent = letter;
  }
  return div;
}

function initTheme() {
  const t   = localStorage.getItem("cp_theme") || "dark";
  document.documentElement.setAttribute("data-theme", t === "light" ? "light" : "");
  const btn = document.getElementById("themeBtn");
  if (btn) btn.textContent = t === "light" ? "🌙" : "☀️";
}

function toggleTheme() {
  const light = document.documentElement.getAttribute("data-theme") === "light";
  const next  = light ? "dark" : "light";
  document.documentElement.setAttribute("data-theme", next === "light" ? "light" : "");
  localStorage.setItem("cp_theme", next);
  const btn = document.getElementById("themeBtn");
  if (btn) btn.textContent = next === "light" ? "🌙" : "☀️";
}

function logout() {
  closeSocket();
  clearAuth();
  window.location.href = "login.html";
}