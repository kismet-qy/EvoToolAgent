"use strict";

// ── 状态 ─────────────────────────────────────────────────────────────────────
let sessionId = null;

// ── DOM ──────────────────────────────────────────────────────────────────────
const messageList = document.getElementById("message-list");
const messageInput = document.getElementById("message-input");
const sendBtn = document.getElementById("send-btn");
const resetBtn = document.getElementById("reset-btn");
const debugContent = document.getElementById("debug-content");
const exampleBtns = document.querySelectorAll(".example-btn");

// ── 初始化 ───────────────────────────────────────────────────────────────────
function init() {
  sendBtn.addEventListener("click", () => sendMessage());
  messageInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendMessage(); }
  });
  resetBtn.addEventListener("click", resetSession);
  exampleBtns.forEach(btn => {
    btn.addEventListener("click", () => {
      messageInput.value = btn.dataset.msg;
      sendMessage();
    });
  });
  addSystemMsg("欢迎使用航空客服助手！您可以查询订单、咨询退票、查看座位等。");
}

// ── 发送消息 ─────────────────────────────────────────────────────────────────
async function sendMessage() {
  const msg = messageInput.value.trim();
  if (!msg) return;

  addMessage("user", msg);
  messageInput.value = "";
  sendBtn.disabled = true;
  messageInput.disabled = true;

  try {
    const resp = await fetch("/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: msg, session_id: sessionId, user_id: "user_001" }),
    });
    const data = await resp.json();
    sessionId = data.session_id;

    addMessage("agent", data.answer);
    updateDebug(data);
    scrollToBottom();
  } catch (err) {
    addMessage("agent", "抱歉，请求失败：" + err.message);
  } finally {
    sendBtn.disabled = false;
    messageInput.disabled = false;
    messageInput.focus();
  }
}

// ── 消息渲染 ─────────────────────────────────────────────────────────────────
function addMessage(role, text) {
  const div = document.createElement("div");
  div.className = "msg " + role;
  div.textContent = text;
  messageList.appendChild(div);
  scrollToBottom();
}

function addSystemMsg(text) {
  const div = document.createElement("div");
  div.className = "msg system";
  div.textContent = text;
  messageList.appendChild(div);
}

function scrollToBottom() {
  messageList.scrollTop = messageList.scrollHeight;
}

// ── 调试面板 ─────────────────────────────────────────────────────────────────
function updateDebug(data) {
  const safe = (v) => v !== null && v !== undefined ? String(v) : "—";
  const arr = (a) => Array.isArray(a) && a.length > 0 ? a.join(", ") : "—";
  const norm = data.normalized_input || {};
  const route = data.intent_route || {};
  const gnd = data.grounded_state_summary || {};

  debugContent.innerHTML = `
    <div class="debug-section">
      <div><span class="debug-key">session_id</span><span class="debug-val">${safe(data.session_id)}</span></div>
    </div>

    <div class="debug-section" style="border-color:#89b4fa">
      <div style="color:#89b4fa;margin-bottom:4px">— route / action —</div>
      <div><span class="debug-key">route</span><span class="debug-val" style="color:#f9e2af">${safe(data.route)}</span></div>
      <div><span class="debug-key">action_type</span><span class="debug-val" style="color:#f9e2af">${safe(norm.action_type)}</span></div>
      <div><span class="debug-key">reason</span><span class="debug-val" style="color:#bac2de;font-size:11px">${safe(route.reason)}</span></div>
    </div>

    <div class="debug-section">
      <div><span class="debug-key">domain</span><span class="debug-val">${safe(norm.detected_domain)}</span></div>
      <div><span class="debug-key">scenario</span><span class="debug-val">${safe(data.scenario)}</span></div>
      <div><span class="debug-key">workflow</span><span class="debug-val">${safe(data.workflow)}</span></div>
      <div><span class="debug-key">intent_level</span><span class="debug-val">${safe(data.intent_level)}</span></div>
    </div>

    <div class="debug-section">
      <div><span class="debug-key">resolved_order_id</span><span class="debug-val">${safe(data.resolved_order_id)}</span></div>
      <div><span class="debug-key">policies_used</span><span class="debug-arr">${arr(data.policies_used)}</span></div>
    </div>

    <div class="debug-section">
      <div><span class="debug-key">tools_executed</span><span class="debug-arr">${arr(data.tools_executed)}</span></div>
      <div><span class="debug-key">tools_blocked</span><span class="debug-val warn">${arr(data.tools_blocked)}</span></div>
    </div>

    <div class="debug-section">
      <div><span class="debug-key">write_action_executed</span><span class="debug-val" style="color:${data.write_action_executed ? '#a6e3a1' : '#f38ba8'}">${safe(data.write_action_executed)}</span></div>
      <div><span class="debug-key">pending_action</span><span class="debug-val warn">${data.pending_action ? JSON.stringify(data.pending_action.action) : "—"}</span></div>
    </div>

    <div class="debug-section">
      <div><span class="debug-key">fee_question</span><span class="debug-val">${safe(norm.is_fee_question)}</span></div>
      <div><span class="debug-key">policy_question</span><span class="debug-val">${safe(norm.is_policy_question)}</span></div>
      <div><span class="debug-key">confidence</span><span class="debug-val">${safe(norm.confidence)}</span></div>
    </div>

    <div class="debug-section">
      <div><span class="debug-key">seat_preferences</span><span class="debug-val" style="font-size:11px">${safe(JSON.stringify(norm.seat_preferences))}</span></div>
    </div>

    <div class="debug-section">
      <div><span class="debug-key">grounded_state</span></div>
      <div><span class="debug-val" style="font-size:11px">${safe(JSON.stringify(gnd))}</span></div>
    </div>

    <div class="debug-section">
      <div><span class="debug-key">— session —</span></div>
      <div><span class="debug-key">user_id</span><span class="debug-val">${data.session_state_summary ? safe(data.session_state_summary.user_id) : "—"}</span></div>
      <div><span class="debug-key">last_order_id</span><span class="debug-val">${data.session_state_summary ? safe(data.session_state_summary.last_order_id) : "—"}</span></div>
      <div><span class="debug-key">last_scenario</span><span class="debug-val">${data.session_state_summary ? safe(data.session_state_summary.last_scenario) : "—"}</span></div>
      <div><span class="debug-key">turn</span><span class="debug-val">${data.session_state_summary ? safe(data.session_state_summary.turn) : "—"}</span></div>
    </div>
  `;
}

// ── 重置 ─────────────────────────────────────────────────────────────────────
function resetSession() {
  sessionId = null;
  messageList.innerHTML = "";
  debugContent.innerHTML = '<div class="debug-empty">等待发送消息...</div>';
  addSystemMsg("会话已重置。欢迎使用航空客服助手！");
}

// ── 启动 ─────────────────────────────────────────────────────────────────────
init();
