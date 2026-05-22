"use strict";

let sessionId = null;

const messageList = document.getElementById("message-list");
const messageInput = document.getElementById("message-input");
const sendBtn = document.getElementById("send-btn");
const resetBtn = document.getElementById("reset-btn");
const debugContent = document.getElementById("debug-content");
const exampleBtns = document.querySelectorAll(".example-btn");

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
  addSystemMsg("欢迎使用航空客服助手！V2.0.3 — Mem0 记忆已集成。");
}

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

function updateDebug(data) {
  const safe = (v) => v !== null && v !== undefined ? String(v) : "—";
  const arr = (a) => Array.isArray(a) && a.length > 0 ? a.join(", ") : "—";
  const norm = data.normalized_input || {};
  const route = data.intent_route || {};
  const gnd = data.grounded_state_summary || {};
  const mem = data.memory_context || {};
  const memAvail = data.memory_available;

  debugContent.innerHTML = `
    <div class="debug-section">
      <div><span class="debug-key">session_id</span><span class="debug-val">${safe(data.session_id)}</span></div>
    </div>

    <div class="debug-section" style="border-color:#cba6f7">
      <div style="color:#cba6f7;margin-bottom:4px">— memory (Mem0) —</div>
      <div><span class="debug-key">memory_available</span><span class="debug-val" style="color:${memAvail ? '#a6e3a1' : '#f38ba8'}">${safe(memAvail)}</span></div>
      <div><span class="debug-key">memory_hits</span><span class="debug-val">${safe(data.memory_hits_count)}</span></div>
      <div><span class="debug-key">used_for_routing</span><span class="debug-val">${safe(data.memory_used_for_routing)}</span></div>
      <div><span class="debug-key">used_for_order</span><span class="debug-val">${safe(data.memory_used_for_order_resolution)}</span></div>
    </div>

    <div class="debug-section" style="border-color:#cba6f7">
      <div style="color:#cba6f7;margin-bottom:2px">— memory context —</div>
      <div><span class="debug-key">mem_summary</span><span class="debug-val" style="font-size:11px;color:#bac2de">${safe(mem.memory_summary)}</span></div>
      <div><span class="debug-key">recent_order_id</span><span class="debug-val">${safe(mem.recent_order_id)}</span></div>
      <div><span class="debug-key">recent_workflow</span><span class="debug-val">${safe(mem.recent_workflow)}</span></div>
      <div><span class="debug-key">recent_topic</span><span class="debug-val">${safe(mem.recent_topic)}</span></div>
      <div><span class="debug-key">recent_rec_seat</span><span class="debug-val" style="color:#f9e2af">${safe(mem.recent_recommended_seat)}</span></div>
      <div><span class="debug-key">seat_opts_summary</span><span class="debug-val" style="font-size:10px">${safe(mem.recent_seat_options_summary)}</span></div>
    </div>

    <div class="debug-section" style="border-color:#89b4fa">
      <div style="color:#89b4fa;margin-bottom:4px">— route / action —</div>
      <div><span class="debug-key">route</span><span class="debug-val" style="color:#f9e2af">${safe(data.route)}</span></div>
      <div><span class="debug-key">action_type</span><span class="debug-val" style="color:#f9e2af">${safe(norm.action_type)}</span></div>
      <div><span class="debug-key">is_followup</span><span class="debug-val">${safe(norm.is_followup)}</span></div>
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
      <div><span class="debug-key">norm_order_id</span><span class="debug-val">${safe(norm.normalized_order_id)}</span></div>
      <div><span class="debug-key">implicit_ref</span><span class="debug-val">${safe(norm.implicit_reference_type)}</span></div>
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
      <div><span class="debug-key">cap_required</span><span class="debug-val">${safe(norm.capability_required)}</span></div>
      <div><span class="debug-key">cap_supported</span><span class="debug-val" style="color:${norm.capability_supported !== false ? '#a6e3a1' : '#f38ba8'}">${safe(norm.capability_supported)}</span></div>
      <div><span class="debug-key">confidence</span><span class="debug-val">${safe(norm.confidence)}</span></div>
    </div>

    <div class="debug-section">
      <div><span class="debug-key">fee_q</span><span class="debug-val">${safe(norm.is_fee_question)}</span></div>
      <div><span class="debug-key">policy_q</span><span class="debug-val">${safe(norm.is_policy_question)}</span></div>
      <div><span class="debug-key">seat_prefs</span><span class="debug-val" style="font-size:11px">${safe(JSON.stringify(norm.seat_preferences))}</span></div>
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

function resetSession() {
  sessionId = null;
  messageList.innerHTML = "";
  debugContent.innerHTML = '<div class="debug-empty">等待发送消息...</div>';
  addSystemMsg("会话已重置。欢迎使用航空客服助手！V2.0.3");
}

init();
