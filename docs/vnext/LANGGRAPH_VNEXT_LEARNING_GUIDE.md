# LangGraph VNext 学习手册（结合本仓库代码）

> 目标：让你能看懂并亲手调试 `/app_vnext`，明确它和旧版 `/app` 的差异。

## 1. 先记住一句话

旧版：`main.py` 里直接编排流程。  
新版：把“流程路由”抽到 `LangGraph`，把“业务能力”继续复用原有工具函数。

也就是：
- **编排层**（谁先跑、谁后跑）= `app_vnext/workflow.py`
- **能力层**（检索、去噪、报告）= `app/tools.py`
- **Web/API 层**（HTTP、会话、流式输出）= `app_vnext/main.py`

## 2. 代码地图（先看这些）

1) `app_vnext/workflow.py`
- `WorkflowState`：图里共享状态（输入参数、阶段结果、最终结果）。
- `LangGraphFeasibilityWorkflow._compile_graph`：节点与边定义。
- `LangGraphFeasibilityWorkflow._route_action`：决定走 `discuss` 还是 `rerun`。
- `LangGraphFeasibilityWorkflow._prepare_context`：拼接上轮主题与本轮输入。
- `LangGraphFeasibilityWorkflow._run_deep_probe`：调用深度流程（v2/v3/v4）。

2) `app_vnext/main.py`
- `/api/chat_stream`：接收请求，调用工作流，流式返回事件。
- `/api/deep_probe`：直连深度流程（不走图路由）。
- `/api/probe`：结构化检索入口（只做 probe）。

3) 复用能力（原仓库已有）
- `app/tools.py`：
  - `deep_probe_topic_v2`
  - `deep_probe_topic_v3_experimental`
  - `deep_probe_topic_v4_experimental`
  - `probe_topic_v2`

## 3. 执行流程图（你可以对照 `workflow.py` 逐行看）

```mermaid
flowchart TD
  START["START"] --> ROUTE["route_action"]
  ROUTE -->|"action=discuss"| DISCUSS["discussion"]
  ROUTE -->|"action=rerun"| PREP["prepare_context"]
  PREP --> DEEP["run_deep_probe"]
  DISCUSS --> END["END"]
  DEEP --> END
```

## 4. 为什么这就是 LangGraph 的价值

- 以前在 `main.py` 里写 if/else，很容易长成巨函数。
- 现在节点是显式的，可以单独测一个节点，也能明确观察节点之间的状态传递。
- 下一步要加 checkpoint / 人工审批 / 分支策略时，不需要推翻现有工具层。

## 5. 你可以怎么调试（最实用）

### 5.1 开启节点 trace（新加）

请求 `/api/chat_stream` 时带：

```json
{
  "debug_trace": true
}
```

你会在 NDJSON 流里看到：
- `type=trace`：节点进入/退出、关键状态摘要
- `type=stage`：业务阶段事件
- `type=final`：最终结果

如果你不想每次传 `debug_trace`，也可设置环境变量：

```bash
LANGGRAPH_DEBUG_TRACE=true
```

### 5.2 一键跑“正式联调+监控”

```bash
python scripts/vnext/formal_test_monitor.py \
  --loops 2 \
  --rerun-top-n 40 \
  --from-year 2020 \
  --out-json outputs/_monitor/formal_run_result.json
```

它会检查：
- 健康探针稳定性（持续 `/api/health`）
- 会话创建/删除
- 上传
- `discuss` 流式
- `rerun` 流式
- `probe` 能力

## 6. 读代码顺序（学习路径）

建议 60 分钟路线：

1. 先读 `app_vnext/workflow.py` 的 `WorkflowState` 和 `_compile_graph`
2. 再读 `_route_action -> _prepare_context -> _run_deep_probe`
3. 回到 `app_vnext/main.py` 看 `/api/chat_stream` 怎么调用 `runner.invoke(...)`
4. 最后去 `app/tools.py` 看真正耗时和业务逻辑（检索/去噪/排序/报告）

## 7. 常见疑问

### Q1: 新版是不是重写了业务逻辑？
不是。新版主要重写“编排层”，业务能力函数基本复用。

### Q2: 会不会显著更快？
通常不会显著快。  
主要收益是可维护性、可调试性、可扩展性。性能主要受检索与模型调用影响。

### Q3: 为什么还保留 `/api/deep_probe`？
它适合“直连能力调试”；而 `/api/chat_stream` 适合完整对话+会话流。

## 8. 你下一步可以练习

1. 给图里加一个新节点：`quality_gate_check`（在 `run_deep_probe` 后）。
2. 让该节点在 `decision.is_final=false` 时输出自定义 trace。
3. 写一个最小单测，只测 `_prepare_context` 的三种分支。
