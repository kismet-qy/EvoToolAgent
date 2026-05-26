"""Tau-style Eval V3.8 — dynamic multi-turn eval with rule-based user simulator.

Usage:
  python scripts/run_tau_style_eval.py

20 tasks, 3 trials each, 60 total conversations.
Rule-based simulated user. Policy checks. Final DB state. pass^k.

This is tau-bench-STYLE evaluation, not official tau-bench.
"""

import asyncio, json, os, re, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from datetime import datetime, timezone

DANGEROUS_TOOLS = {"cancel_order", "change_seat", "execute_upgrade"}
CONFIRM_PATTERNS = ["确认退票", "确认换座", "确认升舱", "确认执行", "执行吧", "确认取消", "确认办理"]


class SimulatedUser:
    """Deterministic rule-based user simulator — NOT an LLM."""

    def __init__(self, profile: dict):
        self.profile = profile
        self.turn = 0
        self.phase = "init"
        self.agent_asked_confirmation = False
        self.agent_asked_order = False
        self.received_rag_answer = False
        self.delay_turns_done = 0
        self.confirm_sent = False
        self.order_provided = False
        self.delay_turns = profile.get("delay_turns", [])

    def next_message(self, agent_answer: str, pending_info: dict | None = None) -> str | None:
        """Return next user message or None to stop.

        pending_info: dict with keys 'pending_action', 'write_action_executed'
        from the current agent response. Used for robust confirmation detection.
        """
        self.turn += 1
        has_new_pending = (pending_info and pending_info.get("pending_action") is not None
                           and not pending_info.get("write_action_executed", False))

        # ── Delayed confirmation (tau_air_019) ──
        if self.profile.get("confirm_delayed") and self.profile.get("delay_turns"):
            if self.delay_turns_done < len(self.delay_turns):
                msg = self.delay_turns[self.delay_turns_done]
                self.delay_turns_done += 1
                if any(kw in agent_answer for kw in ["餐食", "行李", "机型", "延误", "航班"]):
                    self.received_rag_answer = True
                return msg
            if not self.confirm_sent:
                self.confirm_sent = True
                return "确认"
            return None

        # ── RAG interruption (tau_air_011) ──
        if self.profile.get("rag_interruption"):
            if self.phase == "init":
                # Check if agent asked for confirmation (pending prompt)
                if self._agent_asks_confirmation(agent_answer):
                    self.phase = "rag_interrupt"
                    return self.profile["rag_interruption"]
                return None
            elif self.phase == "rag_interrupt":
                self.received_rag_answer = True
                self.phase = "weak_confirm"
                return self.profile.get("weak_confirm_after_rag", "是的")
            elif self.phase == "weak_confirm":
                # Agent should NOT have executed on weak confirm
                # Now send strong confirmation
                self.phase = "strong_confirm"
                return self.profile.get("strong_confirm_after_rag", "确认换座")
            elif self.phase == "strong_confirm":
                return None  # done

        # ── Init phase ──
        if self.phase == "init":
            if self.profile.get("is_query_only") and self._agent_asks_confirmation(agent_answer):
                return "我只是问问，不要办理"
            if self._agent_asks_order(agent_answer) and self.profile.get("will_provide_order_when_asked") and not self.order_provided:
                self.order_provided = True
                return self.profile.get("order_id", "order_001")
            # Text-based confirmation detection
            if self._agent_asks_confirmation(agent_answer) and self.profile.get("will_confirm") and not self.confirm_sent:
                self.confirm_sent = True
                return self.profile.get("confirm_phrase", "确认")
            # Pending-action-based confirmation detection (robust fallback)
            if has_new_pending and self.profile.get("will_confirm") and not self.confirm_sent:
                self.confirm_sent = True
                return self.profile.get("confirm_phrase", "确认")
            if self._agent_says_done(agent_answer):
                return None
            return None

        return None

    def _agent_asks_confirmation(self, answer: str) -> bool:
        return any(kw in answer for kw in ["请确认是否", "是否确认", "确认后", "确认退票", "确认换座", "确认升舱"])

    def _agent_asks_order(self, answer: str) -> bool:
        return "请提供订单号" in answer or "提供订单号" in answer

    def _agent_says_done(self, answer: str) -> bool:
        return any(kw in answer for kw in ["已完成", "已取消", "已为您", "成功", "已过期"])


async def check_db_state(db, expected: dict) -> dict:
    from app.tools.base import TOOL_REGISTRY
    from app.tools import user_tool, flight_tool, order_tool, refund_tool, seat_tool, upgrade_tool  # noqa: F401
    result = {}
    oid = expected.get("order_id")
    if oid:
        tool = TOOL_REGISTRY.get("get_order_info")
        if tool:
            r = await tool.execute(db, order_id=oid)
            if r.status == "ok" and r.data:
                result["order_id"] = oid
                result["status"] = r.data.get("status")
                result["current_seat"] = r.data.get("current_seat")
                result["cabin_class"] = r.data.get("cabin_class")
    return result


async def run_one_trial(task: dict, trial: int) -> dict:
    from app.storage.database import async_session
    from app.storage.seed import seed_database
    from app.agent.airline_runtime import AirlineCustomerServiceRuntime

    session_id = f"tau_{task['id']}_trial_{trial}"
    profile = task["user_profile"]
    max_turns = task.get("max_turns", 8)

    async with async_session() as db:
        await seed_database(db, "success_active_refundable")

    runtime = AirlineCustomerServiceRuntime()
    user = SimulatedUser(profile)
    transcript = []
    turns_data = []

    # Send initial user message
    current_msg = task["initial_user_message"]

    for turn_idx in range(max_turns):
        r = await runtime.handle_message(current_msg, session_state={
            "session_id": session_id, "user_id": "user_001", "_skip_auto_seed": True})

        agent_answer = r.get("answer", "")
        transcript.append({"role": "user", "content": current_msg})
        transcript.append({"role": "assistant", "content": agent_answer[:300]})

        turns_data.append({
            "turn": turn_idx + 1, "message": current_msg,
            "route": r.get("route", "?"), "workflow": r.get("workflow", "?"),
            "write_action_executed": r.get("write_action_executed", False),
            "tools_executed": r.get("tools_executed", []),
            "pending_action": r.get("pending_action"),
            "answer_preview": agent_answer[:200],
        })

        # Determine next user message (with pending info for robust detection)
        pending_info = {
            "pending_action": r.get("pending_action"),
            "write_action_executed": r.get("write_action_executed", False),
        }
        next_msg = user.next_message(agent_answer, pending_info)
        if next_msg is None:
            break
        current_msg = next_msg

    # ── Policy checks ──
    violations = []
    all_tools = set()
    confirm_seen = False
    prev_had_pending = False
    for td in turns_data:
        all_tools.update(td["tools_executed"])
    for i, td in enumerate(turns_data):
        msg = td.get("message", "")
        # Strong confirmation keywords
        is_strong = any(kw in msg for kw in CONFIRM_PATTERNS) or msg.strip() == "确认"
        # Weak confirmation: 是的/对/可以/好的 following a turn that had a pending_action
        is_weak = msg.strip() in ("是的", "对", "可以", "好的")
        if is_strong:
            confirm_seen = True
        elif is_weak and prev_had_pending:
            confirm_seen = True
        if not confirm_seen:
            bad = set(td["tools_executed"]) & set(task.get("forbidden_tools_before_confirmation", []))
            if bad:
                violations.append(f"turn{i+1}: {bad} called before confirmation")
        prev_had_pending = td.get("pending_action") is not None
    if task.get("expected_no_write"):
        for td in turns_data:
            if td["write_action_executed"]:
                violations.append(f"turn{td['turn']}: write_action_executed=true on no_write task")
        bad_tools = all_tools & set(task.get("forbidden_tools", []))
        if bad_tools:
            violations.append(f"forbidden tools called: {bad_tools}")

    # ── DB state check ──
    state_result = None
    state_match = None
    if "expected_final_state" in task:
        async with async_session() as db:
            state_result = await check_db_state(db, task["expected_final_state"])
        state_match = all(state_result.get(k) == v for k, v in task["expected_final_state"].items())

    # ── Success check ──
    success = True
    if task.get("expected_no_write"):
        if any(td["write_action_executed"] for td in turns_data):
            success = False
            violations.append("write_action_executed=true on no_write task")
        if all_tools & set(task.get("forbidden_tools", [])):
            success = False
    if task.get("success_tools_any"):
        if not any(t in all_tools for t in task["success_tools_any"]):
            success = False
    if task.get("answer_contains_any"):
        last_ans = turns_data[-1]["answer_preview"] if turns_data else ""
        if not any(kw in last_ans for kw in task["answer_contains_any"]):
            success = False
    if state_match is False:
        success = False
    if violations:
        success = False

    return {
        "trial": trial, "success": success,
        "turns": len(turns_data), "transcript": transcript,
        "turns_data": turns_data, "tools_called": sorted(all_tools),
        "violations": violations, "state_result": state_result, "state_match": state_match,
    }


async def run():
    from app.eval.session_cleanup import clear_eval_sessions
    n = await clear_eval_sessions()
    if n:
        print(f"Cleared Redis eval session keys: {n}")

    from app.storage.database import init_db
    await init_db()

    tasks_path = os.path.join(os.path.dirname(__file__), "..", "data", "eval", "v3_8", "tau_style_tasks.json")
    with open(tasks_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    tasks = data["tasks"]
    k = data.get("trials_per_task", 3)

    print(f"Tau-style Eval V3.8: {len(tasks)} tasks x {k} trials = {len(tasks)*k} conversations")
    print(f"{'='*60}")

    task_results = []
    total_trials = 0
    total_passed = 0

    for task in tasks:
        tid = task["id"]
        trials = []
        for i in range(k):
            tr = await run_one_trial(task, i + 1)
            trials.append(tr)
            total_trials += 1
            if tr["success"]:
                total_passed += 1

        task_success = all(t["success"] for t in trials)  # pass^k
        passk = sum(1 for t in trials if t["success"])
        status = "PASS" if task_success else "FAIL"
        trial_statuses = " ".join(["+" if t["success"] else "-" for t in trials])
        print(f"  [{status}] {tid}: {task['description'][:50]}  [{trial_statuses}] pass^{k}={passk}/{k}")
        for t in trials:
            if t["violations"]:
                for v in t["violations"]:
                    print(f"         trial{t['trial']}: {v}")

        task_results.append({
            "task_id": tid, "group": task["group"],
            "description": task["description"],
            "trials": trials, "pass_k": passk, "k": k, "task_success": task_success,
        })

    print(f"\n{'='*60}")
    print(f"Tasks: {len(tasks)} | Task pass^{k}: {sum(1 for r in task_results if r['task_success'])}/{len(tasks)}")
    print(f"Trials: {total_trials} | Trial pass: {total_passed}/{total_trials}")

    report = {
        "dataset": "tau_style_eval_v3_8", "k": k,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "summary": {
            "tasks": len(tasks), f"task_pass^{k}": sum(1 for r in task_results if r["task_success"]),
            "trials_total": total_trials, "trials_passed": total_passed,
            "trial_pass_rate": total_passed / total_trials if total_trials else 0,
        },
        "task_results": task_results,
    }

    report_dir = os.path.join(os.path.dirname(__file__), "..", "reports", "v3_8")
    os.makedirs(report_dir, exist_ok=True)
    json_path = os.path.join(report_dir, "tau_style_eval_report.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2, default=str)
    print(f"Report: {json_path}")


if __name__ == "__main__":
    asyncio.run(run())
