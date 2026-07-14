# Meta Feasibility Agent VNext（LangGraph 并行版）

这是一个**不改原 `app/` 代码**的并行版本，入口在：

- `app_vnext/main.py`
- `app_vnext/workflow.py`

核心变化：
- 用 `LangGraph` 做流程编排（动作路由 -> 上下文整合 -> 深度流程执行）。
- 保留原 `app/tools.py` 的检索/评估能力，避免重写底层流程。
- 继续兼容现有前端主要接口（`/api/health`、`/api/chat_stream`、`/api/probe`、`/api/runs`、会话接口等）。

## 安装

```bash
python -m pip install -r requirements_langgraph_vnext.txt
```

## 启动（新版本）

```bash
bash scripts/start_vnext_langgraph_agent.sh
```

默认端口为 `8001`（可通过 `PORT` 环境变量覆盖）。

## 正式测试与监控

运行一轮端到端正式检查（会话/上传/讨论/重检索/probe + 健康探针）：

```bash
python scripts/vnext/formal_test_monitor.py \
  --loops 2 \
  --rerun-top-n 40 \
  --from-year 2020 \
  --out-json outputs/_monitor/formal_run_result.json
```

输出：
- 结果 JSON：`outputs/_monitor/formal_run_result.json`
- 服务日志：`outputs/_monitor/vnext_formal_*.log`

## 学习与调试

- 详细学习手册：`docs/vnext/LANGGRAPH_VNEXT_LEARNING_GUIDE.md`
- 打印图结构（含 Mermaid）：`python scripts/vnext/print_graph.py`
- 观察实时节点 trace：`python scripts/vnext/trace_demo.py --action rerun --analysis-mode lite`

## 架构说明（VNext）

`app_vnext/workflow.py` 中的 `LangGraphFeasibilityWorkflow`：

1. `route_action`：根据 `action` 决定走讨论或重检索路径。
2. `discussion`：只做讨论（不强制调用检索工具）。
3. `prepare_context`：整合上轮主题与本轮补充条件。
4. `run_deep_probe`：按 pipeline version 调用 v2/v3/v4 深度流程。

这样把“流程控制”与“工具执行”分离，便于后续加：
- checkpoint/恢复
- HITL 中断点
- 节点级评估与 tracing
