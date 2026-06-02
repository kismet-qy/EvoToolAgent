"use strict";

let sessionId = null;

const messageList = document.getElementById("message-list");
const messageInput = document.getElementById("message-input");
const sendBtn = document.getElementById("send-btn");
const resetBtn = document.getElementById("reset-btn");
const debugContent = document.getElementById("debug-content");
const exampleBtns = document.querySelectorAll(".example-btn");
const userSelect = document.getElementById("user-select");

function getCurrentUserId() {
  return userSelect ? userSelect.value : "user_001";
}

function init() {
  sendBtn.addEventListener("click", () => sendMessage());
  messageInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendMessage(); }
  });
  resetBtn.addEventListener("click", resetSession);
  if (userSelect) {
    userSelect.addEventListener("change", resetSession);
  }
  exampleBtns.forEach(btn => {
    btn.addEventListener("click", () => {
      messageInput.value = btn.dataset.msg;
      sendMessage();
    });
  });
  addSystemMsg("欢迎使用航空客服助手！当前用户: " + getCurrentUserId());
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
      body: JSON.stringify({ message: msg, session_id: sessionId, user_id: getCurrentUserId() }),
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

  debugContent.innerHTML = `
    <div class="debug-section">
      <div><span class="debug-key">trace_id</span><span class="debug-val" style="color:#f9e2af">${safe(data.trace_id)}</span></div>
      <div><span class="debug-key">session_id</span><span class="debug-val">${safe(data.session_id)}</span></div>
      <div><span class="debug-key">is_new</span><span class="debug-val" style="color:${data.session_is_new ? '#fab387' : '#a6e3a1'}">${safe(data.session_is_new)}</span></div>
      <div><span class="debug-key">was_found</span><span class="debug-val" style="color:${data._diag_session_was_found ? '#a6e3a1' : '#f38ba8'}">${safe(data._diag_session_was_found)}</span></div>
      <div><span class="debug-key">recv_sid</span><span class="debug-val" style="font-size:10px">${safe(data._diag_received_session_id)}</span></div>
      <div><span class="debug-key">pending_sess</span><span class="debug-val" style="color:${data._diag_pending_from_session ? '#a6e3a1' : '#f38ba8'}">${safe(data._diag_pending_from_session)}</span></div>
      <div><span class="debug-key">pending_res</span><span class="debug-val" style="color:${data._diag_pending_from_result ? '#a6e3a1' : '#f38ba8'}">${safe(data._diag_pending_from_result)}</span></div>
    </div>

    <div class="debug-section" style="border-color:#a6e3a1">
      <div style="color:#a6e3a1;margin-bottom:3px">— scratchpad (session) —</div>
      <div><span class="debug-key">ctx_used</span><span class="debug-val">${safe(data.session_context_used)}</span></div>
      <div><span class="debug-key">last_order_id</span><span class="debug-val">${safe(data.session_last_order_id)}</span></div>
      <div><span class="debug-key">last_workflow</span><span class="debug-val">${safe(data.session_last_workflow)}</span></div>
      <div><span class="debug-key">last_topic</span><span class="debug-val">${safe(data.session_last_topic)}</span></div>
      <div><span class="debug-key">rec_seat</span><span class="debug-val" style="color:#f9e2af">${safe(data.last_recommended_seat)}</span></div>
      <div><span class="debug-key">merged_summary</span><span class="debug-val" style="font-size:10px;color:#bac2de">${safe(data.merged_context_summary)}</span></div>
      <div><span class="debug-key">resolution_src</span><span class="debug-val" style="color:#f9e2af">${safe(data.resolution_source)}</span></div>
    </div>

    <div class="debug-section" style="border-color:#cba6f7">
      <div style="color:#cba6f7;margin-bottom:3px">— Mem0 diag —</div>
      <div><span class="debug-key">provider</span><span class="debug-val">${safe(data.mem0_provider_mode)}</span></div>
      <div><span class="debug-key">raw_hits</span><span class="debug-val">${safe(data.mem0_raw_hits_count)}</span></div>
      <div><span class="debug-key">parsed_hits</span><span class="debug-val">${safe(data.mem0_parsed_hits_count)}</span></div>
      <div><span class="debug-key">add_ok</span><span class="debug-val" style="color:${data.mem0_last_add_success ? '#a6e3a1' : '#f38ba8'}">${safe(data.mem0_last_add_success)}</span></div>
      <div><span class="debug-key">search_ok</span><span class="debug-val" style="color:${data.mem0_last_search_success ? '#a6e3a1' : '#f38ba8'}">${safe(data.mem0_last_search_success)}</span></div>
      <div><span class="debug-key">add_err</span><span class="debug-val" style="font-size:9px;color:#f38ba8">${safe(data.mem0_last_add_error)}</span></div>
      <div><span class="debug-key">search_err</span><span class="debug-val" style="font-size:9px;color:#f38ba8">${safe(data.mem0_last_search_error)}</span></div>
    </div>

    <div class="debug-section" style="border-color:#89b4fa">
      <div style="color:#89b4fa;margin-bottom:3px">— route —</div>
      <div><span class="debug-key">route</span><span class="debug-val" style="color:#f9e2af">${safe(data.route)}</span></div>
      <div><span class="debug-key">router_branch</span><span class="debug-val" style="color:#f9e2af">${safe(data.router_branch)}</span></div>
      <div><span class="debug-key">action_type</span><span class="debug-val">${safe(norm.action_type)}</span></div>
      <div><span class="debug-key">is_pure_confirm</span><span class="debug-val" style="color:${norm.is_pure_confirmation ? '#f9e2af' : '#585b70'}">${safe(norm.is_pure_confirmation)}</span></div>
      <div><span class="debug-key">confirm_reason</span><span class="debug-val" style="font-size:10px">${safe(norm.confirmation_reason)}</span></div>
      <div><span class="debug-key">is_followup</span><span class="debug-val">${safe(norm.is_followup)}</span></div>
      <div><span class="debug-key">reason</span><span class="debug-val" style="font-size:10px;color:#bac2de">${safe(route.reason)}</span></div>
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
      <div><span class="debug-key">policies_used</span><span class="debug-arr">${arr(data.policies_used)}</span></div>
    </div>

    <div class="debug-section">
      <div><span class="debug-key">tools_executed</span><span class="debug-arr">${arr(data.tools_executed)}</span></div>
      <div><span class="debug-key">tools_blocked</span><span class="debug-val warn">${arr(data.tools_blocked)}</span></div>
    </div>

    <div class="debug-section">
      <div><span class="debug-key">write_action_executed</span><span class="debug-val" style="color:${data.write_action_executed ? '#a6e3a1' : '#f38ba8'}">${safe(data.write_action_executed)}</span></div>
      <div><span class="debug-key">pending_action</span><span class="debug-val warn">${data.pending_action ? (data.pending_action.action_name || data.pending_action.action) + (data.pending_action.target_seat ? ' → ' + data.pending_action.target_seat : '') : "—"} ${data.pending_action_exists ? 'EXISTS' : ''} ${data.pending_action_valid ? 'valid' : ''}</span></div>
      ${data.pending_action ? `<div><span class="debug-key">pending_status</span><span class="debug-val warn">${safe(data.pending_action.status)}</span></div>` : ''}
      <div><span class="debug-key">confirm_state</span><span class="debug-val" style="color:${data.confirmation_state === 'pending_action' ? '#a6e3a1' : '#f38ba8'}">${safe(data.confirmation_state)}</span></div>
    </div>

    ${data.confirmation_state ? `
    <div class="debug-section" style="border-color:#f9e2af">
      <div style="color:#f9e2af;margin-bottom:2px">— post-write verification —</div>
      <div><span class="debug-key">verif_passed</span><span class="debug-val" style="color:${data.post_write_verification_passed ? '#a6e3a1' : '#f38ba8'}">${safe(data.post_write_verification_passed)}</span></div>
      <div><span class="debug-key">verified_seat</span><span class="debug-val">${safe(data.verified_current_seat)}</span></div>
      <div><span class="debug-key">expected_seat</span><span class="debug-val">${safe(data.expected_target_seat)}</span></div>
    </div>` : ''}

    <div class="debug-section">
      <div><span class="debug-key">cap_required</span><span class="debug-val">${safe(norm.capability_required)}</span></div>
      <div><span class="debug-key">cap_supported</span><span class="debug-val" style="color:${norm.capability_supported !== false ? '#a6e3a1' : '#f38ba8'}">${safe(norm.capability_supported)}</span></div>
      <div><span class="debug-key">confidence</span><span class="debug-val">${safe(norm.confidence)}</span></div>
    </div>

    <div class="debug-section">
      <div><span class="debug-key">fee_q</span><span class="debug-val">${safe(norm.is_fee_question)}</span></div>
      <div><span class="debug-key">policy_q</span><span class="debug-val">${safe(norm.is_policy_question)}</span></div>
      <div><span class="debug-key">seat_prefs</span><span class="debug-val" style="font-size:10px">${safe(JSON.stringify(norm.seat_preferences))}</span></div>
    </div>

    <div class="debug-section">
      <div><span class="debug-key">grounded_state</span></div>
      <div><span class="debug-val" style="font-size:10px">${safe(JSON.stringify(gnd))}</span></div>
    </div>

    <div class="debug-section" style="border-color:${data.consistency_rewrite_applied ? '#f38ba8' : '#585b70'}">
      <div style="margin-bottom:2px">— V2.0.4 guards —</div>
      <div><span class="debug-key">db_reset</span><span class="debug-val" style="color:${data.db_reset_applied_this_turn ? '#fab387' : '#585b70'}">${safe(data.db_reset_applied_this_turn)}</span></div>
      <div><span class="debug-key">seat_wf_stage</span><span class="debug-val" style="color:#f9e2af">${safe(data.seat_workflow_stage)}</span></div>
      <div><span class="debug-key">user_turn</span><span class="debug-val">${safe(data.current_user_turn)}</span></div>
      <div><span class="debug-key">ambig_seat</span><span class="debug-val">${safe(data.ambiguous_seat_reference)}</span></div>
      <div><span class="debug-key">seat_change_req</span><span class="debug-val">${safe(data.seat_change_requested)}</span></div>
      <div><span class="debug-key">seat_fee_inq</span><span class="debug-val">${safe(data.seat_fee_inquiry)}</span></div>
      <div><span class="debug-key">consistency_rewr</span><span class="debug-val" style="color:${data.consistency_rewrite_applied ? '#fab387' : '#585b70'}">${safe(data.consistency_rewrite_applied)}</span></div>
      <div><span class="debug-key">parse_error_type</span><span class="debug-val" style="color:#f38ba8">${safe(data.parse_error_type)}</span></div>
      <div><span class="debug-key">safe_error_applied</span><span class="debug-val" style="color:#f38ba8">${safe(data.safe_error_response_applied)}</span></div>
    </div>

    <div class="debug-section">
      <div><span class="debug-key">— session —</span></div>
      <div><span class="debug-key">turn</span><span class="debug-val">${data.session_state_summary ? safe(data.session_state_summary.turn) : "—"}</span></div>
    </div>
  `;
}

function resetSession() {
  sessionId = null;
  messageList.innerHTML = "";
  debugContent.innerHTML = '<div class="debug-empty">等待发送消息...</div>';
  addSystemMsg("会话已重置。当前用户: " + getCurrentUserId());
}

init();
