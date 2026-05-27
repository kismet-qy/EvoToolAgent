# EvoToolAgent — Architecture

> Version: v3.8-final-eval-suite

## System Architecture

```mermaid
graph TD
    subgraph Clients
        FE[Frontend Chat UI]
        MCPC[MCP Client]
    end

    subgraph Transport
        API[FastAPI /chat]
        MCP[MCP stdio airline_chat]
    end

    subgraph AgentRuntime
        NORM[Input Normalizer]
        CONF[Strong Confirmation Priority Gate]
        SLOT[Slot-Filling]
        DIALOGUE[Dialogue State Manager]
        ROUTER[Intent Router / RAG Gate]
        DISPATCH[Workflow Dispatch]
    end

    subgraph Tools
        TOOLS[Business Tools<br/>order/flight/seat/refund/upgrade]
        RAG[Offline Flight RAG<br/>metadata_keyword / BM25]
    end

    subgraph State
        SESSION[Session Store<br/>Memory / Redis]
        DB[(PostgreSQL / SQLite<br/>business + trace data)]
    end

    subgraph Evaluation
        EVAL[Eval Harness<br/>4-layer checks]
        TRACE[Trace System<br/>per-turn audit]
    end

    FE --> API
    MCPC --> MCP
    API --> NORM
    MCP --> API
    NORM --> CONF
    CONF --> SLOT
    SLOT --> DIALOGUE
    DIALOGUE --> ROUTER
    ROUTER --> DISPATCH
    DISPATCH --> TOOLS
    DISPATCH --> RAG
    TOOLS --> DB
    TOOLS --> SESSION
    RAG --> SESSION
    DISPATCH --> TRACE
    TRACE --> EVAL
    EVAL --> DB
```

## Request Flow

```mermaid
sequenceDiagram
    participant U as User
    participant API as /chat
    participant C as Confirmation Gate
    participant D as Dialogue State
    participant R as Router
    participant W as Workflow
    participant T as Tools
    participant S as Session

    U->>API: 帮我把 order_001 换到 14A
    API->>S: load session
    API->>C: strong confirmation?
    C-->>API: no
    API->>D: load dialogue_focus
    API->>R: route intent
    R-->>API: action_prepare/seat
    API->>W: dispatch
    W->>T: get_order_info, get_seat_map
    T-->>W: seat 14A available
    W-->>API: pending_action created, focus=pending_confirmation
    API->>S: save session
    API-->>U: 已将找到座位14A，请确认是否换座
```

## Pending Action Lifecycle

```mermaid
stateDiagram-v2
    [*] --> Prepare: user requests write
    Prepare --> WaitingConfirmation: create pending_action<br/>dialogue_focus=pending_confirmation
    WaitingConfirmation --> Execute: strong confirm / weak confirm with focus
    WaitingConfirmation --> Interrupted: RAG/general_chat turn<br/>focus=non_pending_interruption
    Interrupted --> Execute: strong confirm (ignores focus)
    Interrupted --> AskClarify: weak confirm (focus not pending)
    WaitingConfirmation --> Expired: too many turns pass
    Expired --> [*]: return "已过期"
    Execute --> [*]: write executed, pending cleared
    AskClarify --> WaitingConfirmation: user says "确认换座" (strong)
```

## MCP Safe Exposure

```mermaid
graph TD
    MCPC[MCP Client] -->|stdio| MCPS[MCP Server]
    MCPS -->|airline_chat| AGENT[Agent Runtime]
    MCPS -->|get_order_info| DB[(Database)]
    MCPS -->|get_flight_info| DB
    MCPS -->|calculate_refund| DB
    MCPS -->|search_flight_docs| RAG[RAG Retriever]

    subgraph Not Exposed
        CS[change_seat]
        CO[cancel_order]
        EU[execute_upgrade]
    end

    AGENT -->|full workflow| CS
    AGENT -->|full workflow| CO
    AGENT -->|full workflow| EU
```

## Eval Suite Layers

```mermaid
graph TD
    subgraph Core
        SMOKE[Smoke Eval 17/17]
        SC[Session Context 12/12]
        DS[Dialogue State 10/10]
    end

    subgraph RAG
        GRAG[Gated RAG 12/12]
        ORAG[Order-aware RAG 10/10]
        RSCALE[RAG Scale 29+29/30+30]
    end

    subgraph Infra
        PG[PostgreSQL verified]
        REDIS[Redis Session 5/5]
    end

    subgraph External
        MCPEVAL[MCP Tools 15/15]
    end

    subgraph Expanded
        FORMAL[Formal Eval V3.7 87/87]
        TAU[Tau-style Eval V3.8 20/20 pass^3]
    end
```
