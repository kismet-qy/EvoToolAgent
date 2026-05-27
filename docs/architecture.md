# EvoToolAgent — 系统架构

> 版本: v3.8-final-eval-suite

## 系统架构图

```mermaid
graph TD
    subgraph 客户端
        FE[前端聊天界面]
        MCPC[MCP 客户端]
    end

    subgraph 传输层
        API[FastAPI /chat]
        MCP[MCP stdio airline_chat]
    end

    subgraph Agent运行时
        NORM[输入归一化]
        CONF[强确认优先级门控]
        SLOT[槽位填充]
        DIALOGUE[对话状态管理器]
        ROUTER[意图路由 / RAG门控]
        DISPATCH[工作流调度]
    end

    subgraph 工具层
        TOOLS[业务工具<br/>order/flight/seat/refund/upgrade]
        RAG[离线航班RAG<br/>metadata_keyword / BM25]
    end

    subgraph 状态层
        SESSION[会话存储<br/>Memory / Redis]
        DB[(PostgreSQL / SQLite<br/>业务数据 + Trace)]
    end

    subgraph 评测层
        EVAL[评测框架<br/>10层确定性检查]
        TRACE[Trace系统<br/>每轮审计]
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

## 请求流程

```mermaid
sequenceDiagram
    participant U as 用户
    participant API as /chat
    participant C as 确认门控
    participant D as 对话状态
    participant R as 路由器
    participant W as 工作流
    participant T as 工具
    participant S as 会话

    U->>API: 帮我把 order_001 换到 14A
    API->>S: 加载会话
    API->>C: 是否强确认？
    C-->>API: 否
    API->>D: 加载 dialogue_focus
    API->>R: 路由意图
    R-->>API: action_prepare/seat
    API->>W: 调度
    W->>T: get_order_info, get_seat_map
    T-->>W: 座位 14A 可用
    W-->>API: 创建 pending_action，focus=pending_confirmation
    API->>S: 保存会话
    API-->>U: 已找到座位14A，请确认是否换座
```

## Pending Action 生命周期

```mermaid
stateDiagram-v2
    [*] --> 准备: 用户请求写操作
    准备 --> 等待确认: 创建 pending_action<br/>dialogue_focus=pending_confirmation
    等待确认 --> 执行: 强确认 / 带焦点的弱确认
    等待确认 --> 被中断: RAG/通用聊天轮次<br/>focus=non_pending_interruption
    被中断 --> 执行: 强确认（忽略 focus）
    被中断 --> 要求澄清: 弱确认（focus 非 pending）
    等待确认 --> 已过期: 过多轮次过去
    已过期 --> [*]: 返回"已过期"
    执行 --> [*]: 写操作已执行，pending 清除
    要求澄清 --> 等待确认: 用户说"确认换座"（强确认）
```

## MCP 安全暴露

```mermaid
graph TD
    MCPC[MCP 客户端] -->|stdio| MCPS[MCP 服务器]
    MCPS -->|airline_chat| AGENT[Agent 运行时]
    MCPS -->|get_order_info| DB[(数据库)]
    MCPS -->|get_flight_info| DB
    MCPS -->|calculate_refund| DB
    MCPS -->|search_flight_docs| RAG[RAG 检索器]

    subgraph 不暴露
        CS[change_seat]
        CO[cancel_order]
        EU[execute_upgrade]
    end

    AGENT -->|完整工作流| CS
    AGENT -->|完整工作流| CO
    AGENT -->|完整工作流| EU
```

## 评测套件层次

```mermaid
graph TD
    subgraph 核心回归
        SMOKE[Smoke Eval 17/17]
        SC[Session Context 12/12]
        DS[Dialogue State 10/10]
    end

    subgraph RAG评测
        GRAG[Gated RAG 12/12]
        ORAG[Order-aware RAG 10/10]
        RSCALE[RAG Scale 29+29/30+30]
    end

    subgraph 基础设施
        PG[PostgreSQL 已验证]
        REDIS[Redis Session 5/5]
    end

    subgraph 外部接口
        MCPEVAL[MCP Tools 15/15]
    end

    subgraph 扩展评测
        FORMAL[Formal Eval V3.7 87/87]
        TAU[Tau-style Eval V3.8 20/20 pass^3]
    end
```
