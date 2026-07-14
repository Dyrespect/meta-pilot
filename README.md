# MetaPilot 镜谱

做 meta 分析之前，先判断这个题值不值得做。

输入一句选题描述，MetaPilot 跑一轮五个学术库的检索、去噪、重叠探测，最后给一份带 **Go / Revise-Go / No-Go** 结论的可行性报告，附上优先阅读清单和判断依据。

---

## 1. 为什么做这个

做 meta 分析，最贵的成本从来不是跑统计模型，是选错题——花两周把文献筛完，才发现能纳入的原始研究只有 6 篇，或者发现两年前已经有人发过同题 meta。

开题阶段真正要回答的是三件事：

1. **证据够不够**：这个 PICO 下的原始研究（尤其是干预类 RCT）有多少篇，能不能凑够效应量做合并。
2. **有没有人做过**：同题的 meta 分析 / 系统综述已经存在多少，还有没有空位。
3. **范围合不合适**：检索式太宽，噪声淹没有效文献；太窄，样本量凑不齐。

传统做法是人肉在 PubMed 里反复试检索式，一天试不出来几个题。MetaPilot 把这个过程压成一次运行，几分钟给一个可以拿去和导师讨论的结论。

它不替你做 meta 分析，只帮你在开题之前把不该做的题筛掉。

---

## 2. 跑起来

```bash
# 后端
python -m pip install -r requirements.txt
cp .env.example .env          # 填自己的 OPENAI_API_KEY（任何 OpenAI 兼容端点都行）
bash scripts/start_v2_agent.sh          # FastAPI V2，默认 :8000

# 实验版编排层（LangGraph），可选
python -m pip install -r requirements_langgraph_vnext.txt
bash scripts/start_vnext_langgraph_agent.sh   # 默认 :8001

# 前端（在各自目录里跑）
# webapp：主应用，build 完的 dist 由后端直接托管
(cd webapp && npm install && npm run build)
# landing：落地页
(cd landing && npm install && npm run dev)
```

Docker：

```bash
docker build -t metapilot . && docker run -p 8000:8000 --env-file .env metapilot
```

---

## 3. 技术实现

### 3.1 五个库，五套检索方言

PubMed / EuropePMC / OpenAlex / Crossref / Semantic Scholar 的查询语法互不兼容：PubMed 吃布尔式加字段限定，EuropePMC 有自己的一套，OpenAlex、Crossref、Semantic Scholar 只能接受扁平字符串。

所以 `scripts/meta_multidb_probe.py` 里给同一个主题分别编译四种查询：`build_pubmed_base` / `build_epmc_base` / `build_flat_query` / `build_relaxed_query`。检索词按"同义词组"组织（组内 OR，组间 AND），一组词代表 PICO 里的一个成分。

每个库的调用都用 `safe_call` 包住：任何一个库超时或改接口，错误记进 `errors`，该库计数标成 -1，整轮继续跑完。一个库挂掉不该让整个评估失败——这五个库本来就是互相补位的关系（PubMed 覆盖医学，OpenAlex 覆盖面最广，Crossref 补 DOI 元数据）。

### 3.2 宽检索和收紧检索并行跑

`deep_probe_topic_v2` 会同时发两条检索线：baseline（原始检索式）和 tightened（叠加干预导向约束），放在 `ThreadPoolExecutor(max_workers=2)` 里并行，跑完再比较两边的候选池。

严格候选（标题命中全部词组）不够时，回退到 medium+ 候选池，而不是直接判 No-Go——检索式收得太紧导致的"看起来没文献"，和真的没文献，是两件事，报告里会分开讲。

### 3.3 标题级确定性分诊：precision 优先

在花钱调 LLM 之前，先用正则词库把标题分成四类：综述/方案类、干预设计信号（RCT、准实验、双盲……）、干预动作信号（intervention、therapy、training……）、观察性设计。

关键规则是：**只有"干预动作 + 研究设计信号"同时出现，才判定为干预类原始研究**。只写了 "intervention" 但没有任何设计信号的标题不算——不然一篇讲干预的综述会被算进证据量，把可行性判断直接抬高一档。这条规则是纯确定性的，不进模型，不会飘。

### 3.4 语义复核：embedding 召回 + rerank + LLM 分批复核

正则只能看标题。真正的相关性判断走三级：

- DashScope `text-embedding-v4`（1024 维）做向量召回，向量落本地 sqlite 缓存，同一篇文献不重复算
- `gte-rerank-v2` 对候选重排，取 Top-N
- LLM 读摘要做最终复核，分批并发（`LLM_TRIAGE_BATCH_SIZE=12`、`LLM_TRIAGE_WORKERS=2`），单批超时不拖死整轮

### 3.5 质量锁：复核没跑完就禁止出结论

这是整个项目里最重要的一段设计，在 `app/tools.py:_decide_label()`：

```python
triage_incomplete = triage_enabled and triage_required > 0 and triage_done < triage_required
if settings.feature_quality_lock_enabled and settings.feature_llm_triage_enabled and triage_incomplete:
    return {"label": "Pending-LLM", "is_final": False, "reasons": [...]}
```

LLM 复核只要没跑满（超时、限流、上游抖动都算），结论直接锁成 `Pending-LLM`，`is_final=false`，前端显示"非最终"。宁可不给结论，也不让模型拿半份证据编一个像模像样的 Go 出来。

锁住之后会按 `QUALITY_LOCK_MAX_RETRIES` 自动补跑未完成的批次，补齐了才解锁。

结论本身也是确定性的阈值判断，不是让模型自由发挥：

```python
if evidence < 6 and kept < 5 and focus_proxy < 8 and medium_plus < 12:   label = "No-Go"
elif evidence >= 25 and kept < 5 and focus_proxy >= 10:                  label = "Revise-Go"   # 检索式收太紧
elif competition >= 12 and kept < 12:                                    label = "Revise-Go"   # 同题竞争明显
elif focus_proxy >= 18 and kept >= 10 and evidence >= 12:                label = "Go"
else:                                                                    label = "Revise-Go"
```

模型负责的是读摘要判相关性和写报告，不负责下结论。

### 3.6 三档模式是声明式降级，不是调参

`app/modes/` 下 lite / standard / deep 各是一个 `ModeSpec`：

| 模式 | 预计耗时 | 摘要复核量 | 收紧轮 | meta 重叠探测 |
|---|---|---|---|---|
| lite | 1-2 分钟 | 0 篇 | 跳过 | 跳过 |
| standard | 3-6 分钟 | Top 30 | 跑 | 跑 |
| deep | 8-15 分钟 | Top 80 | 跑 | 跑 |

lite 不是"把参数调小"，是直接跳掉两个最贵的阶段，只回答"这个方向的量级大概如何、有没有明显雷"。用户在筛十几个候选题的时候，需要的就是这个粒度。

### 3.7 Feature Flag 和实验管线并存

20 多个 `FEATURE_*` 开关（见 `.env.example`）：检索词扩展（MeSH / UMLS / embedding 邻居）、期刊分区先验、图片 OCR、语义检索，每一路都能单独关。

v2 是稳定管线，v3 / v4 是实验管线，三者共存在 `app/tools.py` 里，靠 `DEFAULT_PIPELINE_VERSION` 切换。改管线不用动稳定路径，`scripts/validate_pipeline_versions.py` 保证几个版本的行为契约不跑偏。

### 3.8 VNext：把编排层抽出来

`app/main.py` 里流程控制和业务逻辑长在一起，越加分支越难改。`app_vnext/` 用 LangGraph 把编排单独拎出来（`route_action` → `prepare_context` → `run_deep_probe`），能力层继续复用 `app/tools.py`，不重写业务。

这么做不会更快（耗时都在检索和模型调用上），换来的是节点可单测、状态传递可观察，以及后面要加 checkpoint / 人工审批断点时不用推翻现有工具层。细节见 `docs/vnext/`。

---

## 4. 代码结构

```
app/
  tools.py            4,445 行  工具链主体：检索编排、去噪、分诊、语义复核、质量锁、报告生成
  main.py             1,200 行  FastAPI：会话、上传、NDJSON 流式输出、probe / deep_probe 接口
  semantic_retrieval.py 370 行  DashScope embedding + rerank + sqlite 向量缓存
  config.py             263 行  Settings：全部 env / feature flag 的单一入口
  agent.py              191 行  工具调用循环
  modes/                        lite / standard / deep 的 ModeSpec
app_vnext/
  main.py             1,048 行  VNext 的 FastAPI 层
  workflow.py           340 行  LangGraph 图定义
scripts/
  meta_multidb_probe.py 769 行  五库检索、去重、重叠统计（被 tools.py 调起）
  build_cas_journal_mapping.py  期刊分区映射构建
  validate_*.py                 词库和管线版本的一致性校验
  auto_tune_standard.py         standard 档参数调优
webapp/                         主应用前端（React + Vite）
landing/                        落地页（React 19 + Tailwind 4）
web/                            后端直接托管的静态页
config/                         词库和映射表的位置（只带 example，见下）
```

想读代码的话，建议顺序：`app/main.py` 的 `/api/chat_stream` → `app/tools.py` 的 `deep_probe_topic_v2` → `_decide_label`。

---

## 5. 代码量

| 类别 | 行数 |
|---|---|
| Python（自研） | 11,287 |
| ├─ `app/` | 6,865 |
| ├─ `app_vnext/` | 1,390 |
| └─ `scripts/` | 3,032 |
| TypeScript / React（自研） | 6,575 |
| ├─ `webapp/src`（不含 ui/） | 5,892 |
| └─ `landing/src` | 683 |
| shadcn/ui 组件库（vendored，**不计入**） | 5,110 |

口径说明：

- `webapp/src/app/components/ui/` 下的 5,110 行是 [shadcn/ui](https://ui.shadcn.com/) 的组件（MIT），随项目 vendored 进来，不是自己写的，上表单列且不计入自研行数。这个前端的初始视觉骨架由 Figma Make 生成，之后手工改造接入了流式接口、会话管理和管线状态展示。见 `webapp/ATTRIBUTIONS.md`。
- 原始开发仓里还有研究材料、组会资料和一次性数据处理脚本，那些不是这个软件的一部分，没有并进来，也没算进行数。

---

## 6. 词库需要自建

`config/` 下只提供 `*.example.json`（3-5 条示意条目 + 格式说明）：

- `config/title_triage/title_triage_lexicon.example.json` —— 标题分诊词库
- `config/ai_signal/ai_signal_lexicon.example.json` —— 主题信号词库

完整词库是作者在自己研究方向上逐轮调出来的，属于研究资产，不随仓库分发。想用完整功能就把 example 复制成正式文件名，按自己的领域补全（或者用 `TITLE_TRIAGE_LEXICON_PATH` / `AI_SIGNAL_LEXICON_PATH` 指到别处）。

**文件不存在也能跑**：`app/tools.py` 会回退到代码里的通用研究设计默认词表（`DEFAULT_TITLE_TRIAGE_*`），程序不崩，只是分诊精度不如调过的词库。改完词库跑 `scripts/validate_title_triage_lexicon.py` 校验。

期刊分区映射（约 50 MB CSV）同理不进仓库，需要的话用 `scripts/build_cas_journal_mapping.py` 从公开源生成，见 `config/journal_mapping/README.md`。

## 7. 数据不随仓分发

这个仓库只有代码。检索结果、文献筛选中间表、人工标注、评估报告都不在里面，运行产物默认落到 `outputs/`（已 gitignore）。

## License

MIT，见 [LICENSE](LICENSE)。
