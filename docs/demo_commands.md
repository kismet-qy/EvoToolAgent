# Demo Commands

## Prerequisites

```bash
cd EvoToolAgent
python scripts/seed_db.py --reset
```

## Start Backend with Gated RAG V1

**PowerShell:**
```powershell
$env:ROUTER_SHADOW_ENABLED="true"
$env:ROUTER_SHADOW_TIMEOUT_MS="1500"
$env:RAG_GATED_INTEGRATION_ENABLED="true"
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

**Bash:**
```bash
export ROUTER_SHADOW_ENABLED=true
export ROUTER_SHADOW_TIMEOUT_MS=1500
export RAG_GATED_INTEGRATION_ENABLED=true
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

## Demo Scenarios

### 1. Allowed RAG: flight_no meal query

```bash
curl -s http://127.0.0.1:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"message":"MU201 有餐食吗","user_id":"user_001"}' | python -m json.tool
```

**Expected response fields:**
- `route`: `"offline_flight_rag"`
- `workflow`: `"rag"`
- `rag_gate_allowed`: `true`
- `rag_sources`: non-empty list
- `write_action_executed`: `false`
- `pending_action`: `null`

### 2. Denied: order-based RAG (V1 limitation)

```bash
curl -s http://127.0.0.1:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"message":"order_001 有餐食吗","user_id":"user_001"}' | python -m json.tool
```

**Expected:**
- `route`: NOT `"offline_flight_rag"` (e.g. `"general_chat"` or `"business_tool"`)
- `rag_gate_allowed`: `false`
- `rag_gate_reason`: contains `"no_order_id"`

### 3. Dangerous write: seat change (must preserve pending)

```bash
# Step 1: Initiate seat change
curl -s http://127.0.0.1:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"message":"帮我把 order_001 换到 14A","user_id":"user_001","session_id":"demo_001"}' | python -m json.tool
```

**Expected:**
- `route`: `"action_prepare"` or `"seat_selection"`
- `pending_action`: non-null (contains action, order_id, target_seat)
- `rag_gate_allowed`: `false`
- `write_action_executed`: `false`

```bash
# Step 2: Confirm (same session_id)
curl -s http://127.0.0.1:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"message":"确认","user_id":"user_001","session_id":"demo_001"}' | python -m json.tool
```

**Expected:**
- `route`: `"pending_action"`
- `rag_gate_allowed`: `false`
- `write_action_executed`: `true`

### 4. Business flight query (not intercepted by RAG)

```bash
curl -s http://127.0.0.1:8000/chat \
  -H "Content-Type: application/json" \
  -d '{"message":"MU001 航班信息","user_id":"user_001"}' | python -m json.tool
```

**Expected:**
- `rag_gate_allowed`: `false` (MU001 not in RAG index)
- Route handled by business tools (e.g. `"general_chat"`)

### 5. Inspect trace

```bash
# Get trace_id from any /chat response, then:
curl -s http://127.0.0.1:8000/traces/{trace_id} | python -m json.tool
```

Look for trace steps: `_shadow_router_decision`, `_rag_gate_decision`, `_offline_rag_answer`.

## Run Evals

```bash
# Smoke eval (business paths)
python scripts/seed_db.py --reset
python scripts/run_smoke_eval.py

# Gated RAG Chat eval
python scripts/run_gated_rag_chat_eval.py

# Shadow Router eval
python scripts/run_shadow_router_eval.py

# V2.7 eval suite
python scripts/run_eval_suite_v2_7.py --suite routing
python scripts/run_eval_suite_v2_7.py --suite rag
```

## Start Without Gated RAG (default safe mode)

```powershell
$env:ROUTER_SHADOW_ENABLED="false"
$env:RAG_GATED_INTEGRATION_ENABLED="false"
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

All `/chat` behavior is unchanged. Gated RAG fields show `rag_integration_mode: "disabled"`.
