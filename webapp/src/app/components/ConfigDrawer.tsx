import { useState } from "react";
import { motion, AnimatePresence } from "motion/react";
import {
  X,
  ChevronDown,
  ChevronRight,
  Wifi,
  WifiOff,
  Clock,
  Zap,
  Brain,
  Key,
  Link2,
  Upload,
  ImageIcon,
  FileText,
  BarChart3,
  FileSpreadsheet,
  RefreshCw,
  MessagesSquare,
  Layers3,
  Play,
  ListChecks,
  Sun,
  Moon,
  CircleHelp,
} from "lucide-react";

export interface HealthInfo {
  model?: string;
  base_url?: string;
  wire_api?: string;
  reasoning_effort?: string;
  has_api_key?: boolean;
  default_top_n?: number;
  default_analysis_mode?: string;
  feature_file_upload_enabled?: boolean;
  feature_image_understanding_enabled?: boolean;
  feature_image_ocr_enabled?: boolean;
  image_ocr_engine?: string;
  max_upload_mb?: number;
  llm_triage_max_rows?: number;
  llm_triage_timeout_sec?: number;
}

export interface RunArtifact {
  run: string;
  summary: string;
  counts?: string;
  strict_candidates?: string;
  updated_at: string;
}

export interface PipelineTuning {
  candidatePoolMinRows: number;
  fallbackMinMatchGroups: number;
  dropReviewProtocol: boolean;
  dropNonEffectDesign: boolean;
  llmTriageMaxRows: number;
  llmTriageTimeoutSec: number;
}

interface ConfigDrawerProps {
  isOpen: boolean;
  onClose: () => void;
  analysisMode: "lite" | "standard" | "deep";
  fromYear: string;
  onFromYearChange: (v: string) => void;
  topN: string;
  onTopNChange: (v: string) => void;
  useCustomPipelineTuning: boolean;
  onUseCustomPipelineTuningChange: (v: boolean) => void;
  pipelineTuning: PipelineTuning;
  onPipelineTuningChange: (v: PipelineTuning) => void;
  fileUploadEnabled: boolean;
  onFileUploadToggle: (v: boolean) => void;
  imageUnderstandingEnabled: boolean;
  onImageUnderstandingToggle: (v: boolean) => void;
  useContext: boolean;
  onUseContextToggle: (v: boolean) => void;
  includeUploadedContext: boolean;
  onIncludeUploadedContextToggle: (v: boolean) => void;
  includeImageContext: boolean;
  onIncludeImageContextToggle: (v: boolean) => void;
  reduceDynamicBackground: boolean;
  onReduceDynamicBackgroundToggle: (v: boolean) => void;
  themeMode: "light" | "dark";
  onThemeModeChange: (v: "light" | "dark") => void;
  structuredProbeInput: string;
  onStructuredProbeInputChange: (v: string) => void;
  isProbeRunning: boolean;
  onRunStructuredProbe: () => void;
  health: HealthInfo | null;
  recentRuns: RunArtifact[];
  onRefreshRuns: () => void;
}

export function ConfigDrawer({
  isOpen,
  onClose,
  analysisMode,
  fromYear,
  onFromYearChange,
  topN,
  onTopNChange,
  useCustomPipelineTuning,
  onUseCustomPipelineTuningChange,
  pipelineTuning,
  onPipelineTuningChange,
  fileUploadEnabled,
  onFileUploadToggle,
  imageUnderstandingEnabled,
  onImageUnderstandingToggle,
  useContext,
  onUseContextToggle,
  includeUploadedContext,
  onIncludeUploadedContextToggle,
  includeImageContext,
  onIncludeImageContextToggle,
  reduceDynamicBackground,
  onReduceDynamicBackgroundToggle,
  themeMode,
  onThemeModeChange,
  structuredProbeInput,
  onStructuredProbeInputChange,
  isProbeRunning,
  onRunStructuredProbe,
  health,
  recentRuns,
  onRefreshRuns,
}: ConfigDrawerProps) {
  const [historyExpanded, setHistoryExpanded] = useState(false);

  const backendUpload = !!health?.feature_file_upload_enabled;
  const backendImage = !!health?.feature_image_understanding_enabled;
  const backendImageOCR = !!health?.feature_image_ocr_enabled;
  const apiReady = !!health?.has_api_key;
  const modeDefaultPoolMinRows = analysisMode === "deep" ? 12 : analysisMode === "lite" ? 6 : 8;
  const modeLabel = analysisMode === "deep" ? "Deep" : analysisMode === "lite" ? "Lite" : "Standard";
  const recommendedTuning: PipelineTuning = {
    candidatePoolMinRows: modeDefaultPoolMinRows,
    fallbackMinMatchGroups: 2,
    dropReviewProtocol: true,
    dropNonEffectDesign: true,
    llmTriageMaxRows: Math.max(0, Math.min(120, Number(health?.llm_triage_max_rows ?? 36))),
    llmTriageTimeoutSec: Math.max(20, Math.min(240, Number(health?.llm_triage_timeout_sec ?? 90))),
  };
  const updateTuning = (patch: Partial<PipelineTuning>) => {
    onPipelineTuningChange({ ...pipelineTuning, ...patch });
  };
  const thresholdHelp = `作用阶段：收紧检索 -> 去噪
一句话：候选太少时，要不要自动放宽一次检索范围。

默认值：${recommendedTuning.candidatePoolMinRows}
如果调到 10：更容易触发扩展，通常文献更多，但噪声和阅读量上升。
如果调到 6：更少触发扩展，通常更快更干净，但可能漏边缘文献。`;
  const relevanceHelp = `作用阶段：收紧检索 -> 去噪
一句话：一篇文献至少命中多少组关键词才算“相关”。

默认值：${recommendedTuning.fallbackMinMatchGroups}
如果从 2 调到 3：结果更干净，但候选会变少。
如果从 2 调到 1：覆盖更广，但后续筛选负担明显增加。`;
  const reviewProtocolHelp = `作用阶段：去噪
一句话：是否先过滤综述/研究方案类文献。

保持开启：更偏向可直接用于效应合并的原始研究。
关闭：会保留更多背景材料，数量上升，但可直接纳入比例下降。`;
  const nonEffectHelp = `作用阶段：去噪
一句话：是否过滤社论/评论等非实证设计。

保持开启：阅读负担更低，候选更聚焦。
关闭：结果会变多，但很多条目不适合直接做 Meta。`;
  const triageRowsHelp = `作用阶段：摘要抽取（LLM 复核）
一句话：最多让 LLM 复核多少条候选文献。

默认值：${recommendedTuning.llmTriageMaxRows}
如果调到 10：速度更快，但更多条目不会做深度语义判定。
如果调到 60：判断更充分、中文补齐更多，但耗时会上升。`;
  const triageTimeoutHelp = `作用阶段：摘要抽取（LLM 复核）
一句话：单轮 LLM 最长等待时间。

默认值：${recommendedTuning.llmTriageTimeoutSec} 秒
如果调到 60 秒：更快返回阶段性结果，但“后台补齐”概率更高。
如果调到 150 秒：更容易一次性给全结果，但整体等待更久。`;

  return (
    <AnimatePresence>
      {isOpen && (
        <>
          <motion.div
            className="fixed inset-0 z-40"
            style={{ background: "var(--background-overlay)", backdropFilter: "blur(4px)" }}
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={onClose}
          />

          <motion.div
            className="fixed top-0 right-0 bottom-0 z-50 w-full sm:w-[380px] flex flex-col"
            style={{
              background: "var(--card)",
              borderLeft: "1px solid var(--border)",
              boxShadow: "-20px 0 60px var(--mp-glass-glow)",
            }}
            initial={{ x: "100%" }}
            animate={{ x: 0 }}
            exit={{ x: "100%" }}
            transition={{ type: "spring", damping: 30, stiffness: 300 }}
          >
            <div
              className="flex items-center justify-between px-5 py-4 border-b"
              style={{ borderColor: "var(--border)" }}
            >
              <span style={{ fontSize: "15px", fontWeight: 600, color: "var(--foreground)" }}>
                工具与配置
              </span>
              <button
                onClick={onClose}
                className="w-8 h-8 rounded-lg flex items-center justify-center transition-colors duration-200 cursor-pointer"
                style={{
                  background: "var(--secondary)",
                  color: "var(--muted-foreground)",
                }}
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div
              className="flex-1 overflow-y-auto px-5 py-4 space-y-6"
              style={{ scrollbarWidth: "none" }}
            >
              <section>
                <SectionTitle>运行配置</SectionTitle>
                <div className="mt-2 space-y-3">
                  <div>
                    <label
                      style={{
                        fontSize: "12px",
                        color: "var(--muted-foreground)",
                        display: "block",
                        marginBottom: "4px",
                      }}
                    >
                      from_year（起始年份）
                    </label>
                    <input
                      type="number"
                      value={fromYear}
                      min={1900}
                      max={2100}
                      onChange={(e) => onFromYearChange(e.target.value)}
                      className="w-full px-3 py-2 rounded-lg outline-none"
                      style={{
                        background: "var(--secondary)",
                        border: "1px solid var(--border)",
                        color: "var(--foreground)",
                        fontSize: "13px",
                        fontFamily: "'JetBrains Mono', monospace",
                      }}
                    />
                  </div>
                  <div>
                    <label
                      style={{
                        fontSize: "12px",
                        color: "var(--muted-foreground)",
                        display: "block",
                        marginBottom: "4px",
                      }}
                    >
                      top_n（检索规模上限）
                    </label>
                    <input
                      type="number"
                      value={topN}
                      min={20}
                      max={300}
                      onChange={(e) => onTopNChange(e.target.value)}
                      className="w-full px-3 py-2 rounded-lg outline-none"
                      style={{
                        background: "var(--secondary)",
                        border: "1px solid var(--border)",
                        color: "var(--foreground)",
                        fontSize: "13px",
                        fontFamily: "'JetBrains Mono', monospace",
                      }}
                    />
                  </div>
                </div>
              </section>

              <section>
                <SectionTitle>高级筛选调参</SectionTitle>
                <div className="mt-2 space-y-2">
                  <FeatureToggle
                    icon={<Layers3 className="w-3.5 h-3.5" />}
                    label="启用本轮自定义阈值"
                    description={`默认关闭：沿用当前 ${modeLabel} 模式内置阈值（不改现有配置）`}
                    enabled={useCustomPipelineTuning}
                    onToggle={onUseCustomPipelineTuningChange}
                  />

                  <div
                    className="p-2.5 rounded-lg"
                    style={{
                      background: "var(--input-background)",
                      border: "1px solid var(--border)",
                    }}
                  >
                    <div style={{ fontSize: "11px", color: "var(--muted-foreground)", lineHeight: 1.6 }}>
                      这些参数只影响“本次再检索”，不会改系统默认配置。
                    </div>
                    <div style={{ fontSize: "11px", color: "var(--muted-foreground)", lineHeight: 1.6, marginTop: "4px" }}>
                      当前推荐默认值（{modeLabel}）：扩展触发阈值 {recommendedTuning.candidatePoolMinRows}、相关度门槛 {recommendedTuning.fallbackMinMatchGroups}、
                      LLM 复核 {recommendedTuning.llmTriageMaxRows} 条、超时 {recommendedTuning.llmTriageTimeoutSec} 秒。
                    </div>
                  </div>

                  {useCustomPipelineTuning && (
                    <div
                      className="p-3 rounded-lg space-y-3"
                      style={{
                        background: "var(--secondary)",
                        border: "1px solid var(--border)",
                      }}
                    >
                      <button
                        onClick={() => onPipelineTuningChange(recommendedTuning)}
                        className="w-full py-2 rounded-lg cursor-pointer transition-all duration-200"
                        style={{
                          fontSize: "12px",
                          fontWeight: 600,
                          color: "var(--mp-cyan)",
                          background: "var(--input-background)",
                          border: "1px solid var(--border)",
                        }}
                      >
                        恢复推荐默认值（本模式）
                      </button>

                      <div>
                        <FieldLabel
                          label="扩展候选触发阈值"
                          stage="收紧检索 -> 去噪"
                          tooltip={thresholdHelp}
                        />
                        <input
                          type="number"
                          min={4}
                          max={80}
                          value={pipelineTuning.candidatePoolMinRows}
                          onChange={(e) =>
                            updateTuning({
                              candidatePoolMinRows: Math.max(4, Math.min(80, Number(e.target.value || modeDefaultPoolMinRows))),
                            })
                          }
                          className="w-full px-3 py-2 rounded-lg outline-none"
                          style={{
                            background: "var(--background)",
                            border: "1px solid var(--border)",
                            color: "var(--foreground)",
                            fontSize: "13px",
                            fontFamily: "'JetBrains Mono', monospace",
                          }}
                        />
                        <p style={{ fontSize: "11px", color: "var(--muted-foreground)", marginTop: "4px" }}>
                          候选少于这个值时会自动放宽一轮。默认 {recommendedTuning.candidatePoolMinRows}，先用默认最稳。
                        </p>
                      </div>

                      <div>
                        <FieldLabel
                          label="候选相关度门槛"
                          stage="收紧检索 -> 去噪"
                          tooltip={relevanceHelp}
                        />
                        <input
                          type="number"
                          min={1}
                          max={12}
                          value={pipelineTuning.fallbackMinMatchGroups}
                          onChange={(e) =>
                            updateTuning({
                              fallbackMinMatchGroups: Math.max(1, Math.min(12, Number(e.target.value || 2))),
                            })
                          }
                          className="w-full px-3 py-2 rounded-lg outline-none"
                          style={{
                            background: "var(--background)",
                            border: "1px solid var(--border)",
                            color: "var(--foreground)",
                            fontSize: "13px",
                            fontFamily: "'JetBrains Mono', monospace",
                          }}
                        />
                        <p style={{ fontSize: "11px", color: "var(--muted-foreground)", marginTop: "4px" }}>
                          每篇文献至少命中多少组关键词才保留。默认 {recommendedTuning.fallbackMinMatchGroups}。
                        </p>
                      </div>

                      <FeatureToggle
                        icon={<FileText className="w-3.5 h-3.5" />}
                        label="过滤综述与研究方案"
                        stage="去噪"
                        tooltip={reviewProtocolHelp}
                        description="建议开启。关闭会保留更多背景文献，但可直接纳入的实证研究占比会下降。"
                        enabled={pipelineTuning.dropReviewProtocol}
                        onToggle={(v) => updateTuning({ dropReviewProtocol: v })}
                      />
                      <FeatureToggle
                        icon={<FileText className="w-3.5 h-3.5" />}
                        label="过滤社论/评论等非实证设计"
                        stage="去噪"
                        tooltip={nonEffectHelp}
                        description="建议开启。关闭后文献会明显变多，但很多不适合直接做 Meta。"
                        enabled={pipelineTuning.dropNonEffectDesign}
                        onToggle={(v) => updateTuning({ dropNonEffectDesign: v })}
                      />

                      <div>
                        <FieldLabel
                          label="LLM 复核条数上限"
                          stage="摘要抽取"
                          tooltip={triageRowsHelp}
                        />
                        <input
                          type="number"
                          min={0}
                          max={120}
                          value={pipelineTuning.llmTriageMaxRows}
                          onChange={(e) =>
                            updateTuning({
                              llmTriageMaxRows: Math.max(0, Math.min(120, Number(e.target.value || 0))),
                            })
                          }
                          className="w-full px-3 py-2 rounded-lg outline-none"
                          style={{
                            background: "var(--background)",
                            border: "1px solid var(--border)",
                            color: "var(--foreground)",
                            fontSize: "13px",
                            fontFamily: "'JetBrains Mono', monospace",
                          }}
                        />
                        <p style={{ fontSize: "11px", color: "var(--muted-foreground)", marginTop: "4px" }}>
                          控制“深度语义复核”的覆盖面。默认 {recommendedTuning.llmTriageMaxRows}，越大越全面但越慢。
                        </p>
                      </div>

                      <div>
                        <FieldLabel
                          label="LLM 单轮超时秒数"
                          stage="摘要抽取"
                          tooltip={triageTimeoutHelp}
                        />
                        <input
                          type="number"
                          min={20}
                          max={240}
                          value={pipelineTuning.llmTriageTimeoutSec}
                          onChange={(e) =>
                            updateTuning({
                              llmTriageTimeoutSec: Math.max(20, Math.min(240, Number(e.target.value || 90))),
                            })
                          }
                          className="w-full px-3 py-2 rounded-lg outline-none"
                          style={{
                            background: "var(--background)",
                            border: "1px solid var(--border)",
                            color: "var(--foreground)",
                            fontSize: "13px",
                            fontFamily: "'JetBrains Mono', monospace",
                          }}
                        />
                        <p style={{ fontSize: "11px", color: "var(--muted-foreground)", marginTop: "4px" }}>
                          控制这轮最多等待多久。默认 {recommendedTuning.llmTriageTimeoutSec} 秒。
                        </p>
                      </div>
                    </div>
                  )}
                </div>
              </section>

              <section>
                <SectionTitle>LLM 节点职责</SectionTitle>
                <div className="mt-2 space-y-2">
                  <div
                    className="p-2.5 rounded-lg"
                    style={{
                      background: "var(--secondary)",
                      border: "1px solid var(--border)",
                    }}
                  >
                    <div style={{ fontSize: "12px", color: "var(--foreground)", fontWeight: 500 }}>讨论节点（/api/chat_stream, discuss）</div>
                    <div style={{ fontSize: "11px", color: "var(--muted-foreground)", marginTop: "2px", lineHeight: 1.6 }}>
                      用 LLM 做自然语言延展与问答，不重跑检索和文献筛选。
                    </div>
                  </div>
                  <div
                    className="p-2.5 rounded-lg"
                    style={{
                      background: "var(--secondary)",
                      border: "1px solid var(--border)",
                    }}
                  >
                    <div style={{ fontSize: "12px", color: "var(--foreground)", fontWeight: 500 }}>摘要抽取节点（deep pipeline）</div>
                    <div style={{ fontSize: "11px", color: "var(--muted-foreground)", marginTop: "2px", lineHeight: 1.6 }}>
                      用 LLM 给候选文献做语义复核、输出 verdict/confidence，并补中文标题、中文摘要要点和中文理由。
                    </div>
                  </div>
                  <div
                    className="p-2.5 rounded-lg"
                    style={{
                      background: "var(--input-background)",
                      border: "1px solid var(--border)",
                    }}
                  >
                    <div style={{ fontSize: "11px", color: "var(--muted-foreground)", lineHeight: 1.6 }}>
                      其余节点（输入解析、宽检索、收紧检索、去噪、Meta重叠、报告生成）主要是规则与检索流程，不直接调用 LLM。
                    </div>
                  </div>
                </div>
              </section>

              <section>
                <SectionTitle>上下文策略</SectionTitle>
                <div className="mt-2 space-y-2">
                  <FeatureToggle
                    icon={<MessagesSquare className="w-3.5 h-3.5" />}
                    label="再检索合并上轮主题"
                    description="rerun 时带上历史主题与补充条件"
                    enabled={useContext}
                    onToggle={onUseContextToggle}
                  />
                  <FeatureToggle
                    icon={<Upload className="w-3.5 h-3.5" />}
                    label="讨论带入附件摘要"
                    description="discuss 模式将附件摘要附加进上下文"
                    enabled={includeUploadedContext}
                    onToggle={onIncludeUploadedContextToggle}
                  />
                  <FeatureToggle
                    icon={<ImageIcon className="w-3.5 h-3.5" />}
                    label="允许图片摘要进上下文"
                    description="仅在图片理解开启时有效"
                    enabled={includeImageContext}
                    onToggle={onIncludeImageContextToggle}
                  />
                </div>
              </section>

              <section>
                <SectionTitle>视觉设置</SectionTitle>
                <div className="mt-2 space-y-2">
                  <FeatureToggle
                    icon={themeMode === "dark" ? <Moon className="w-3.5 h-3.5" /> : <Sun className="w-3.5 h-3.5" />}
                    label="深色模式 (Dark Mode)"
                    description="切换明暗配色主题"
                    enabled={themeMode === "dark"}
                    onToggle={(isDark) => onThemeModeChange(isDark ? "dark" : "light")}
                  />
                  <FeatureToggle
                    icon={<Layers3 className="w-3.5 h-3.5" />}
                    label="减弱动态背景"
                    description="主阅读区启用稳定底板，降低背景穿透与眩光"
                    enabled={reduceDynamicBackground}
                    onToggle={onReduceDynamicBackgroundToggle}
                  />
                </div>
              </section>

              <section>
                <SectionTitle>功能总控（前端）</SectionTitle>
                <div className="mt-2 space-y-2">
                  <FeatureToggle
                    icon={<Upload className="w-3.5 h-3.5" />}
                    label="启用文件上传处理"
                    description="总控开关，关闭后不发起上传请求"
                    enabled={fileUploadEnabled}
                    onToggle={onFileUploadToggle}
                  />
                  <FeatureToggle
                    icon={<ImageIcon className="w-3.5 h-3.5" />}
                    label="启用图片理解"
                    description="控制上传时 enable_image_understanding 参数"
                    enabled={imageUnderstandingEnabled}
                    onToggle={onImageUnderstandingToggle}
                  />
                  <div
                    className="p-2.5 rounded-lg"
                    style={{
                      background: "var(--input-background)",
                      border: "1px solid var(--border)",
                    }}
                  >
                    <div style={{ fontSize: "11px", color: "var(--muted-foreground)", lineHeight: 1.6 }}>
                      后端状态：上传 {backendUpload ? "开启" : "关闭"} / 图片理解 {backendImage ? "开启" : "关闭"} / OCR{" "}
                      {backendImageOCR ? "开启" : "关闭"}（{health?.image_ocr_engine || "auto"}）
                    </div>
                  </div>
                </div>
              </section>

              <section>
                <SectionTitle>结构化单轮 Probe</SectionTitle>
                <div className="mt-2 space-y-2">
                  <div
                    className="p-2.5 rounded-lg"
                    style={{
                      background: "var(--secondary)",
                      border: "1px solid var(--border)",
                    }}
                  >
                    <div className="flex items-center gap-2 mb-2">
                      <ListChecks className="w-3.5 h-3.5" style={{ color: "var(--mp-cyan)" }} />
                      <span style={{ fontSize: "12px", color: "var(--muted-foreground)" }}>
                        每行一个关键词组；同义词用 <code>|</code> 分隔。至少 2 行。
                      </span>
                    </div>
                    <textarea
                      value={structuredProbeInput}
                      onChange={(e) => onStructuredProbeInputChange(e.target.value)}
                      placeholder={"校园霸凌|school bullying\n旁观者|defender|bystander\n小学生|primary school"}
                      rows={5}
                      className="w-full px-3 py-2 rounded-lg outline-none resize-y"
                      style={{
                        background: "var(--background)",
                        border: "1px solid var(--border)",
                        color: "var(--foreground)",
                        fontSize: "12px",
                        fontFamily: "'JetBrains Mono', monospace",
                        lineHeight: 1.55,
                      }}
                    />
                    <button
                      onClick={onRunStructuredProbe}
                      disabled={isProbeRunning}
                      className="mt-2 w-full py-2 rounded-lg cursor-pointer disabled:cursor-not-allowed transition-all duration-200 flex items-center justify-center gap-1.5"
                      style={{
                        fontSize: "12px",
                        fontWeight: 600,
                        color: isProbeRunning ? "var(--muted-foreground)" : "var(--background)",
                        background: isProbeRunning
                          ? "var(--muted)"
                          : "linear-gradient(135deg, var(--mp-cyan), var(--mp-green))",
                        boxShadow: isProbeRunning ? "none" : "0 0 14px var(--mp-glass-glow)",
                      }}
                    >
                      <Play className="w-3.5 h-3.5" />
                      {isProbeRunning ? "Probe 运行中…" : "执行单轮 Probe"}
                    </button>
                  </div>
                </div>
              </section>

              <section>
                <SectionTitle>系统状态</SectionTitle>
                <div className="mt-2 space-y-2">
                  {[
                    {
                      label: "model",
                      value: health?.model || "N/A",
                      status: Boolean(health?.model),
                      icon: <Brain className="w-3.5 h-3.5" />,
                    },
                    {
                      label: "wire_api",
                      value: health?.wire_api || "N/A",
                      status: Boolean(health?.wire_api),
                      icon: <Link2 className="w-3.5 h-3.5" />,
                    },
                    {
                      label: "reasoning",
                      value: health?.reasoning_effort || "N/A",
                      status: Boolean(health?.reasoning_effort),
                      icon: <Zap className="w-3.5 h-3.5" />,
                    },
                    {
                      label: "API key",
                      value: apiReady ? "已配置" : "缺失",
                      status: apiReady,
                      icon: <Key className="w-3.5 h-3.5" />,
                    },
                  ].map((item) => (
                    <div
                      key={item.label}
                      className="flex items-center justify-between p-2.5 rounded-lg"
                      style={{
                        background: "var(--secondary)",
                        border: "1px solid var(--border)",
                      }}
                    >
                      <div className="flex items-center gap-2">
                        <span style={{ color: "var(--muted-foreground)" }}>{item.icon}</span>
                        <span style={{ fontSize: "12px", color: "var(--muted-foreground)" }}>
                          {item.label}
                        </span>
                      </div>
                      <div className="flex items-center gap-2">
                        <span
                          style={{
                            fontSize: "12px",
                            fontFamily: "'JetBrains Mono', monospace",
                            color: "var(--foreground)",
                          }}
                        >
                          {item.value}
                        </span>
                        {item.status ? (
                          <Wifi className="w-3 h-3" style={{ color: "var(--mp-green)" }} />
                        ) : (
                          <WifiOff className="w-3 h-3" style={{ color: "var(--mp-orange)" }} />
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              </section>

              <section>
                <div className="flex items-center gap-2">
                  <button
                    onClick={() => setHistoryExpanded(!historyExpanded)}
                    className="flex items-center gap-2 flex-1 cursor-pointer"
                  >
                    <SectionTitle>最近运行产物</SectionTitle>
                    <span className="flex-1" />
                    {historyExpanded ? (
                      <ChevronDown className="w-3.5 h-3.5" style={{ color: "var(--muted-foreground)" }} />
                    ) : (
                      <ChevronRight className="w-3.5 h-3.5" style={{ color: "var(--muted-foreground)" }} />
                    )}
                  </button>
                  <button
                    onClick={onRefreshRuns}
                    className="w-6 h-6 rounded-md flex items-center justify-center cursor-pointer"
                    style={{
                      background: "var(--secondary)",
                      color: "var(--muted-foreground)",
                    }}
                  >
                    <RefreshCw className="w-3 h-3" />
                  </button>
                </div>

                <AnimatePresence>
                  {historyExpanded && (
                    <motion.div
                      initial={{ height: 0, opacity: 0 }}
                      animate={{ height: "auto", opacity: 1 }}
                      exit={{ height: 0, opacity: 0 }}
                      transition={{ duration: 0.25 }}
                      className="overflow-hidden"
                    >
                      <div className="mt-3 space-y-2">
                        {recentRuns.length === 0 && (
                          <div
                            className="p-3 rounded-lg"
                            style={{
                              fontSize: "12px",
                              color: "var(--muted-foreground)",
                              background: "var(--input-background)",
                              border: "1px solid var(--border)",
                            }}
                          >
                            暂无运行记录
                          </div>
                        )}
                        {recentRuns.map((artifact) => (
                          <div
                            key={`${artifact.run}_${artifact.updated_at}`}
                            className="flex items-start gap-3 p-2.5 rounded-lg transition-colors duration-200 hover:bg-[var(--mp-glass-glow)]"
                            style={{
                              background: "var(--secondary)",
                              border: "1px solid var(--border)",
                            }}
                          >
                            <span style={{ color: "var(--mp-cyan)", marginTop: "2px" }}>
                              <FileText className="w-3.5 h-3.5" />
                            </span>
                            <div className="flex-1 min-w-0">
                              <span
                                className="block truncate"
                                style={{
                                  fontSize: "12px",
                                  fontWeight: 500,
                                  color: "var(--foreground)",
                                  fontFamily: "'JetBrains Mono', monospace",
                                }}
                              >
                                {artifact.run}
                              </span>
                              <span style={{ fontSize: "11px", color: "var(--muted-foreground)", display: "block" }}>
                                {artifact.summary}
                              </span>
                              {artifact.counts && (
                                <div className="flex items-center gap-1 mt-1">
                                  <BarChart3 className="w-3 h-3" style={{ color: "var(--muted-foreground)" }} />
                                  <span style={{ fontSize: "10px", color: "var(--muted-foreground)" }}>
                                    {artifact.counts}
                                  </span>
                                </div>
                              )}
                              {artifact.strict_candidates && (
                                <div className="flex items-center gap-1 mt-0.5">
                                  <FileSpreadsheet className="w-3 h-3" style={{ color: "var(--muted-foreground)" }} />
                                  <span style={{ fontSize: "10px", color: "var(--muted-foreground)" }}>
                                    {artifact.strict_candidates}
                                  </span>
                                </div>
                              )}
                            </div>
                            <div className="flex items-center gap-1 mt-0.5">
                              <Clock className="w-3 h-3" style={{ color: "var(--muted-foreground)" }} />
                              <span style={{ fontSize: "10px", color: "var(--muted-foreground)" }}>
                                {formatShortTime(artifact.updated_at)}
                              </span>
                            </div>
                          </div>
                        ))}
                      </div>
                    </motion.div>
                  )}
                </AnimatePresence>
              </section>

              <section>
                <SectionTitle>提示</SectionTitle>
                <div
                  className="mt-2 p-3 rounded-lg"
                  style={{
                    background: "var(--secondary)",
                    border: "1px solid var(--border)",
                  }}
                >
                  <div className="flex items-center gap-2">
                    <Layers3 className="w-3.5 h-3.5" style={{ color: "var(--mp-cyan)" }} />
                    <span style={{ fontSize: "12px", color: "var(--muted-foreground)" }}>
                      当前默认模式：{health?.default_analysis_mode || "standard"}，默认 top_n：
                      {health?.default_top_n ?? "N/A"}
                    </span>
                  </div>
                </div>
              </section>
            </div>

            <div
              className="px-5 py-3 border-t"
              style={{ borderColor: "var(--border)" }}
            >
              <button
                onClick={onClose}
                className="w-full py-2.5 rounded-lg transition-all duration-200 cursor-pointer"
                style={{
                  fontSize: "13px",
                  color: "var(--muted-foreground)",
                  background: "var(--secondary)",
                  border: "1px solid var(--border)",
                }}
              >
                收起配置面板
              </button>
            </div>
          </motion.div>
        </>
      )}
    </AnimatePresence>
  );
}

function formatShortTime(raw: string): string {
  if (!raw) return "--";
  const d = new Date(raw);
  if (Number.isNaN(d.getTime())) return raw.slice(11, 16) || raw;
  const hh = String(d.getHours()).padStart(2, "0");
  const mm = String(d.getMinutes()).padStart(2, "0");
  return `${hh}:${mm}`;
}

function SectionTitle({ children }: { children: React.ReactNode }) {
  return (
    <span
      style={{
        fontSize: "11px",
        fontWeight: 600,
        color: "var(--muted-foreground)",
        letterSpacing: "0.08em",
        textTransform: "uppercase",
      }}
    >
      {children}
    </span>
  );
}

function FeatureToggle({
  icon,
  label,
  stage,
  tooltip,
  description,
  enabled,
  onToggle,
}: {
  icon: React.ReactNode;
  label: string;
  stage?: string;
  tooltip?: string;
  description: string;
  enabled: boolean;
  onToggle: (v: boolean) => void;
}) {
  return (
    <div
      className="flex items-start gap-3 p-3 rounded-lg"
      style={{
        background: "var(--secondary)",
        border: "1px solid var(--border)",
      }}
    >
      <span style={{ color: enabled ? "var(--mp-cyan)" : "var(--muted-foreground)", marginTop: "2px" }}>
        {icon}
      </span>
      <div className="flex-1 min-w-0">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5 min-w-0">
            <span
              style={{
                fontSize: "13px",
                fontWeight: 500,
                color: enabled ? "var(--foreground)" : "var(--muted-foreground)",
              }}
            >
              {label}
              {stage ? (
                <span style={{ fontSize: "11px", color: "var(--muted-foreground)", marginLeft: "6px" }}>
                  （阶段：{stage}）
                </span>
              ) : null}
            </span>
            {tooltip ? (
              <InlineHelpTooltip label={label} text={tooltip} />
            ) : null}
          </div>
          <button
            onClick={() => onToggle(!enabled)}
            className="relative shrink-0 cursor-pointer transition-all duration-200"
            style={{
              width: "36px",
              height: "20px",
              borderRadius: "10px",
              background: enabled
                ? "linear-gradient(135deg, var(--mp-cyan), var(--mp-green))"
                : "var(--muted)",
              boxShadow: enabled
                ? "0 0 10px var(--mp-glass-glow)"
                : "none",
            }}
          >
            <motion.span
              className="absolute top-[2px] w-4 h-4 rounded-full"
              style={{
                background: enabled ? "var(--background)" : "var(--muted-foreground)",
              }}
              animate={{ left: enabled ? "16px" : "2px" }}
              transition={{ duration: 0.2 }}
            />
          </button>
        </div>
        <p
          style={{
            fontSize: "11px",
            color: "var(--muted-foreground)",
            marginTop: "2px",
          }}
        >
          {description}
        </p>
      </div>
    </div>
  );
}

function FieldLabel({
  label,
  stage,
  tooltip,
}: {
  label: string;
  stage: string;
  tooltip: string;
}) {
  return (
    <label
      className="flex items-center gap-1.5"
      style={{
        fontSize: "12px",
        color: "var(--muted-foreground)",
        marginBottom: "4px",
      }}
    >
      <span>
        {label}
        <span style={{ fontSize: "11px", marginLeft: "6px" }}>（阶段：{stage}）</span>
      </span>
      <InlineHelpTooltip label={label} text={tooltip} />
    </label>
  );
}

function InlineHelpTooltip({ label, text }: { label: string; text: string }) {
  const [open, setOpen] = useState(false);
  return (
    <span
      className="relative inline-flex items-center"
      onMouseEnter={() => setOpen(true)}
      onMouseLeave={() => setOpen(false)}
    >
      <button
        type="button"
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        aria-label={`${label} 详细说明`}
        className="inline-flex items-center justify-center cursor-help"
        style={{
          color: "var(--muted-foreground)",
          width: "16px",
          height: "16px",
          background: "transparent",
          border: "none",
          padding: 0,
          lineHeight: 0,
        }}
      >
        <CircleHelp className="w-3.5 h-3.5" />
      </button>
      {open ? (
        <div
          role="tooltip"
          className="absolute right-0 top-full mt-1.5 p-2.5 rounded-md z-[120] whitespace-pre-wrap"
          style={{
            width: "270px",
            fontSize: "11px",
            lineHeight: 1.55,
            color: "var(--foreground)",
            background: "var(--card)",
            border: "1px solid var(--border)",
            boxShadow: "0 10px 28px rgba(0, 0, 0, 0.22)",
          }}
        >
          {text}
        </div>
      ) : null}
    </span>
  );
}
