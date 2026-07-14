import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { motion } from "motion/react";
import { TopBar } from "./components/TopBar";
import { SessionSidebar } from "./components/SessionSidebar";
import type { SessionItem } from "./components/SessionSidebar";
import { PipelineTrack } from "./components/PipelineTrack";
import type { PipelineStage } from "./components/PipelineTrack";
import { InputArea } from "./components/InputArea";
import { ReportView } from "./components/ReportView";
import { LiteratureTable } from "./components/LiteratureTable";
import type { PriorityLiteratureItem, StrictPreviewItem } from "./components/LiteratureTable";
import { ConfigDrawer } from "./components/ConfigDrawer";
import type { HealthInfo, PipelineTuning, RunArtifact } from "./components/ConfigDrawer";
import type { StageStatus } from "./components/StatusDot";
import type { ConclusionType } from "./components/ConclusionBadge";
import type { Attachment } from "./components/AttachmentBar";
import { Cpu, Sparkles, PanelLeft } from "lucide-react";
import { BeamBackground } from "./components/BeamBackground";
import type { BeamState } from "./components/BeamBackground";
import { MetaBot, MetaBotStatus } from "./components/MetaBot";

type AppState = "idle" | "running" | "completed";
type AnalysisMode = "lite" | "standard" | "deep";
type StreamAction = "discuss" | "rerun";

interface Message {
  id: string;
  role: "user" | "agent";
  content: string;
  type: "text" | "report";
  timestamp: string;
}

interface BackendSessionSummary {
  session_id: string;
  title: string;
  created_at: string;
  updated_at: string;
  last_decision: string;
  last_report_path: string;
  last_mode: string;
  is_processing?: boolean;
  pending_note?: string;
  message_count: number;
  file_count: number;
}

interface BackendMessage {
  role: string;
  content: string;
  kind?: string;
  created_at?: string;
}

interface BackendFile {
  file_id: string;
  filename: string;
  kind: string;
  size_bytes: number;
  summary?: string;
  preview?: string;
  image_insight?: string;
  image_understanding_enabled?: boolean;
  image_ocr_enabled?: boolean;
  path?: string;
  uploaded_at?: string;
}

interface BackendSessionMetaPayload {
  baseline_summary?: string;
  tightened_summary?: string;
  evidence_files?: {
    priority_csv?: string;
    priority_md?: string;
  };
  strict_preview?: StrictPreviewItem[];
  priority_preview?: PriorityLiteratureItem[];
  pending_note?: string;
  is_processing?: boolean;
}

interface StreamStageEvent {
  type: "stage";
  stage: string;
  status: "running" | "completed" | "failed";
  message: string;
}

interface StreamFinalResult {
  mode: "discussion" | "rerun";
  decision?: {
    label?: string;
  };
  report_path?: string;
  selected_mode?: string;
  baseline_summary?: string;
  tightened_summary?: string;
  strict_preview?: StrictPreviewItem[];
  priority_preview?: PriorityLiteratureItem[];
  evidence_files?: {
    priority_csv?: string;
    priority_md?: string;
  };
  processing?: boolean;
  processing_note?: string;
}

interface SessionMeta {
  reportText: string;
  decision: ConclusionType;
  reportPath?: string;
  processing?: boolean;
  processingNote?: string;
  baselineSummary?: string;
  tightenedSummary?: string;
  evidenceFiles?: {
    priority_csv?: string;
    priority_md?: string;
  };
  strictPreview: StrictPreviewItem[];
  priorityPreview: PriorityLiteratureItem[];
}

const STORAGE_KEY = "metapilot.user_greeting.v2";
const API_BASE = ((import.meta as any).env?.VITE_API_BASE || "").replace(/\/+$/, "");

const modeOptions: AnalysisMode[] = ["lite", "standard", "deep"];

function modeDefaultCandidatePoolMinRows(mode: AnalysisMode): number {
  if (mode === "deep") return 12;
  if (mode === "lite") return 6;
  return 8;
}

function defaultPipelineTuning(mode: AnalysisMode): PipelineTuning {
  return {
    candidatePoolMinRows: modeDefaultCandidatePoolMinRows(mode),
    fallbackMinMatchGroups: 2,
    dropReviewProtocol: true,
    dropNonEffectDesign: true,
    llmTriageMaxRows: 36,
    llmTriageTimeoutSec: 90,
  };
}

function sanitizePipelineTuning(raw: any, mode: AnalysisMode): PipelineTuning {
  const defaults = defaultPipelineTuning(mode);
  if (!raw || typeof raw !== "object") return defaults;
  const num = (v: any, low: number, high: number, fallback: number) => {
    const n = Number(v);
    if (!Number.isFinite(n)) return fallback;
    return Math.max(low, Math.min(high, Math.round(n)));
  };
  return {
    candidatePoolMinRows: num(raw.candidatePoolMinRows, 4, 80, defaults.candidatePoolMinRows),
    fallbackMinMatchGroups: num(raw.fallbackMinMatchGroups, 1, 12, defaults.fallbackMinMatchGroups),
    dropReviewProtocol:
      raw.dropReviewProtocol === undefined ? defaults.dropReviewProtocol : Boolean(raw.dropReviewProtocol),
    dropNonEffectDesign:
      raw.dropNonEffectDesign === undefined ? defaults.dropNonEffectDesign : Boolean(raw.dropNonEffectDesign),
    llmTriageMaxRows: num(raw.llmTriageMaxRows, 0, 120, defaults.llmTriageMaxRows),
    llmTriageTimeoutSec: num(raw.llmTriageTimeoutSec, 20, 240, defaults.llmTriageTimeoutSec),
  };
}

const createInitialStages = (): PipelineStage[] => [
  { id: "parse", name: "输入解析", description: "解析用户输入的研究主题", status: "pending" },
  { id: "broad_search", name: "宽检索", description: "多数据库执行宽范围检索", status: "pending" },
  { id: "narrow_search", name: "收紧检索", description: "增加干预约束，收紧候选池", status: "pending" },
  { id: "denoise", name: "去噪", description: "排除 protocol/review/non-effect", status: "pending" },
  { id: "meta_overlap", name: "Meta重叠", description: "检测已发表 Meta 重叠度", status: "pending" },
  { id: "abstract_extract", name: "摘要抽取", description: "构建优先阅读清单", status: "pending" },
  { id: "report_gen", name: "报告生成", description: "输出可行性评估结论", status: "pending" },
];

const createDiscussStages = (): PipelineStage[] => [
  { id: "discuss", name: "讨论", description: "基于会话上下文持续讨论", status: "pending" },
];

function createPrimedStages(action: StreamAction): PipelineStage[] {
  const base = action === "rerun" ? createInitialStages() : createDiscussStages();
  if (base.length === 0) return base;
  return base.map((s, idx) =>
    idx === 0
      ? {
        ...s,
        status: "running" as StageStatus,
        detail: "正在建立连接并启动流程…",
      }
      : s
  );
}

const stageIdMap: Record<string, string> = {
  上下文整合: "parse",
  输入解析: "parse",
  宽检索: "broad_search",
  收紧检索: "narrow_search",
  去噪: "denoise",
  Meta重叠: "meta_overlap",
  摘要抽取: "abstract_extract",
  报告生成: "report_gen",
  讨论: "discuss",
};

const uid = () => `${Date.now()}_${Math.random().toString(36).slice(2, 9)}`;

function apiPath(path: string): string {
  if (!API_BASE) return path;
  return `${API_BASE}${path}`;
}

async function fetchJson<T>(path: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(apiPath(path), init);
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) {
    const detail = (data as { detail?: string }).detail || `HTTP ${resp.status}`;
    throw new Error(String(detail));
  }
  return data as T;
}

function toConclusion(value: string): ConclusionType {
  const raw = String(value || "").trim().toLowerCase();
  if (!raw) return null;
  if (raw === "go") return "go";
  if (raw === "no-go") return "no-go";
  if (raw === "revise-go" || raw === "revise") return "revise-go";
  return null;
}

function parseDecisionFromReport(text: string): ConclusionType {
  const match = String(text || "").match(/结论[\s\S]*?\n-\s*(Go|Revise-Go|No-Go|Revise)\b/i);
  if (!match) return null;
  return toConclusion(match[1]);
}

function extractOne(text: string, patterns: RegExp[]): string {
  for (const p of patterns) {
    const m = text.match(p);
    if (m && m[1]) return String(m[1]).trim();
  }
  return "";
}

function buildNaturalReportSummary(reportText: string, decisionRaw?: string, processingNote?: string): string {
  const text = String(reportText || "");
  const decision =
    toConclusion(String(decisionRaw || "")) ||
    parseDecisionFromReport(text) ||
    null;
  const decisionLine =
    decision === "go"
      ? "这轮建议推进（Go）。"
      : decision === "revise-go"
        ? "这轮建议先收窄再推进（Revise-Go）。"
        : decision === "no-go"
          ? "这轮暂不建议推进（No-Go）。"
          : "这轮已完成评估。";

  const dedup = extractOne(text, [/去重后候选[：:]\s*([0-9]+)/, /候选唯一记录[：:]\s*([0-9]+)/]);
  const strict = extractOne(text, [/严格匹配候选[：:]\s*([0-9]+)/, /strict_candidates[=：:]\s*([0-9]+)/i]);
  const medium = extractOne(text, [/中等放宽候选[^\n：:]*[：:]\s*([0-9]+)/, /medium_plus_candidates[=：:]\s*([0-9]+)/i]);
  const includable = extractOne(text, [/预计最终可纳入区间[：:]\s*([0-9]+\s*[~～-]\s*[0-9]+)/]);

  const metricsLine = [
    dedup ? `候选总量 ${dedup}` : "",
    strict ? `严格命中 ${strict}` : "",
    medium ? `放宽命中 ${medium}` : "",
    includable ? `预计可纳入 ${includable}` : "",
  ]
    .filter(Boolean)
    .join("，");

  const nextLine =
    decision === "go"
      ? "建议直接开始全文筛选与效应量提取。"
      : decision === "no-go"
        ? "建议先改题再重跑，优先收窄人群/干预/结局。"
        : "建议先按 PICO 再收窄一层后重跑。";

  if (processingNote) {
    return `${decisionLine}\n${metricsLine || "关键指标已更新"}。\n我先给你阶段性结论；论文级细判与中文标题/摘要正在后台补齐，完成后会自动刷新。`;
  }
  return `${decisionLine}\n${metricsLine || "关键指标已更新"}。\n${nextLine}`;
}

function modeOrDefault(raw: string): AnalysisMode {
  const mode = String(raw || "").toLowerCase();
  if (mode === "lite" || mode === "deep" || mode === "standard") return mode;
  return "standard";
}

function formatTimestamp(raw?: string): string {
  if (!raw) return "--:--";
  const d = new Date(raw);
  if (Number.isNaN(d.getTime())) return raw.slice(11, 16) || raw;
  const hh = String(d.getHours()).padStart(2, "0");
  const mm = String(d.getMinutes()).padStart(2, "0");
  return `${hh}:${mm}`;
}

function formatRelative(raw: string): string {
  const d = new Date(raw);
  if (Number.isNaN(d.getTime())) return raw || "未知";
  const now = new Date();
  const sameDay =
    d.getFullYear() === now.getFullYear() &&
    d.getMonth() === now.getMonth() &&
    d.getDate() === now.getDate();
  if (sameDay) return `今天 ${formatTimestamp(raw)}`;
  const yy = d.getFullYear();
  const mm = String(d.getMonth() + 1).padStart(2, "0");
  const dd = String(d.getDate()).padStart(2, "0");
  return `${yy}-${mm}-${dd} ${formatTimestamp(raw)}`;
}

function extractExt(name: string): string {
  const idx = name.lastIndexOf(".");
  if (idx < 0) return "bin";
  return name.slice(idx + 1).toLowerCase();
}

function suggestSessionTitleFromInput(raw: string): string {
  const src = String(raw || "").trim();
  if (!src) return "";
  const tokens = src
    .split(/[\n+，,;；|｜/、]+/)
    .map((x) => x.trim())
    .filter(Boolean)
    .filter((x) => x.length > 1)
    .slice(0, 3);
  let title = tokens.length > 0 ? tokens.join(" + ") : src;
  title = title.replace(/\s+/g, " ").trim();
  if (title.length > 32) {
    title = `${title.slice(0, 32)}…`;
  }
  return title;
}

function parseStructuredProbeInput(raw: string): string[][] {
  const lines = String(raw || "")
    .split(/\r?\n/g)
    .map((x) => x.trim())
    .filter((x) => x && !x.startsWith("#"));
  const groups = lines
    .map((line) =>
      line
        .split(/[|｜]/g)
        .map((x) => x.trim())
        .filter(Boolean)
    )
    .filter((g) => g.length > 0);
  return groups;
}

function mapBackendFileToAttachment(file: BackendFile): Attachment {
  const ext = extractExt(file.filename || "");
  const isImage = ["png", "jpg", "jpeg", "webp", "gif", "bmp"].includes(ext);
  return {
    id: file.file_id || uid(),
    name: file.filename || "unnamed",
    fileType: ext || file.kind || "bin",
    status: "uploaded",
    isImage,
    recognitionReady: Boolean(file.image_understanding_enabled && (file.image_insight || file.summary)),
    summary: file.summary || file.preview || "",
  };
}

function mapBackendMessages(messages: BackendMessage[]): Message[] {
  return (messages || []).map((m, idx) => {
    const kind = String(m.kind || "chat");
    const isReport = kind === "report";
    let contentRaw = String(m.content || "");
    if (kind === "probe_request") {
      contentRaw = "结构化单轮 Probe 已提交。";
    }
    const content = isReport ? buildNaturalReportSummary(contentRaw) : contentRaw;
    return {
      id: `msg_${idx}_${uid()}`,
      role: m.role === "user" ? "user" : "agent",
      content,
      type: isReport ? "report" : "text",
      timestamp: formatTimestamp(m.created_at),
    };
  });
}

function findLatestReport(messages: BackendMessage[]): string {
  for (let i = messages.length - 1; i >= 0; i--) {
    const row = messages[i];
    if (row.role !== "assistant") continue;
    const kind = String(row.kind || "");
    if (kind === "report") return String(row.content || "");
    const txt = String(row.content || "");
    if (txt.includes("截至") && txt.includes("结论")) return txt;
  }
  return "";
}

function loadPersistedConfig() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return {};
    const obj = JSON.parse(raw);
    if (!obj || typeof obj !== "object") return {};
    return obj;
  } catch {
    return {};
  }
}

function persistConfig(data: Record<string, unknown>) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(data));
  } catch {
    // ignore
  }
}

export default function App() {
  const [sessions, setSessions] = useState<BackendSessionSummary[]>([]);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [backendFiles, setBackendFiles] = useState<BackendFile[]>([]);
  const [pendingFiles, setPendingFiles] = useState<Attachment[]>([]);
  const [pipelineStages, setPipelineStages] = useState<PipelineStage[]>(createInitialStages());
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [isRunning, setIsRunning] = useState(false);
  const [runAction, setRunAction] = useState<StreamAction | null>(null);
  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [recentRuns, setRecentRuns] = useState<RunArtifact[]>([]);
  const [errorHint, setErrorHint] = useState("");

  const persisted = loadPersistedConfig();
  const [analysisMode, setAnalysisMode] = useState<AnalysisMode>(
    modeOrDefault(String(persisted.analysisMode || "standard"))
  );
  const initialMode = modeOrDefault(String(persisted.analysisMode || "standard"));
  const [fromYear, setFromYear] = useState(String(persisted.fromYear || "2010"));
  const [topN, setTopN] = useState(String(persisted.topN || "150"));
  const [useCustomPipelineTuning, setUseCustomPipelineTuning] = useState(
    persisted.useCustomPipelineTuning === undefined ? false : Boolean(persisted.useCustomPipelineTuning)
  );
  const [pipelineTuning, setPipelineTuning] = useState<PipelineTuning>(
    sanitizePipelineTuning(persisted.pipelineTuning, initialMode)
  );
  const [fileUploadEnabled, setFileUploadEnabled] = useState(
    persisted.fileUploadEnabled === undefined ? true : Boolean(persisted.fileUploadEnabled)
  );
  const [imageUnderstandingEnabled, setImageUnderstandingEnabled] = useState(
    persisted.imageUnderstandingEnabled === undefined ? true : Boolean(persisted.imageUnderstandingEnabled)
  );
  const [useContext, setUseContext] = useState(
    persisted.useContext === undefined ? true : Boolean(persisted.useContext)
  );
  const [includeUploadedContext, setIncludeUploadedContext] = useState(
    persisted.includeUploadedContext === undefined ? true : Boolean(persisted.includeUploadedContext)
  );
  const [includeImageContext, setIncludeImageContext] = useState(
    persisted.includeImageContext === undefined ? false : Boolean(persisted.includeImageContext)
  );
  const [reduceDynamicBackground, setReduceDynamicBackground] = useState(
    persisted.reduceDynamicBackground === undefined ? true : Boolean(persisted.reduceDynamicBackground)
  );
  const [enableImageUnderstandingForUpload, setEnableImageUnderstandingForUpload] = useState(false);
  const [isProbeRunning, setIsProbeRunning] = useState(false);
  const [structuredProbeInput, setStructuredProbeInput] = useState(
    String(
      persisted.structuredProbeInput ||
      "校园霸凌|school bullying\n旁观者|defender|bystander\n小学生|primary school"
    )
  );

  const [themeMode, setThemeMode] = useState<"dark" | "light">(
    persisted.themeMode === "dark" ? "dark" : "light"
  );

  const [sessionMetaMap, setSessionMetaMap] = useState<Record<string, SessionMeta>>({});

  const scrollRef = useRef<HTMLDivElement>(null);
  const deletePromptGuardRef = useRef<{ locked: boolean; lastAt: number }>({
    locked: false,
    lastAt: 0,
  });

  const activeSession = useMemo(
    () => sessions.find((s) => s.session_id === activeSessionId) || null,
    [sessions, activeSessionId]
  );

  const appState: AppState = useMemo(() => {
    if (isRunning) return "running";
    const meta = activeSessionId ? sessionMetaMap[activeSessionId] : null;
    if (meta?.processing) return "running";
    if (meta?.reportText) return "completed";
    return "idle";
  }, [activeSessionId, isRunning, sessionMetaMap]);

  const currentMeta = activeSessionId ? sessionMetaMap[activeSessionId] : undefined;

  // Derived MetaBot Status
  const currentBotStatus: MetaBotStatus = useMemo(() => {
    if (errorHint) return 'error';
    if (isRunning) return 'working';
    if (currentMeta?.processing) return "working";
    // Let's check the last message or pipeline stage to decide if it was "success"
    const lastMessage = messages[messages.length - 1];
    if (lastMessage?.role === 'agent' && lastMessage.type === 'report') return 'success';
    return 'idle';
  }, [errorHint, isRunning, currentMeta?.processing, messages]);

  // Adaptive Styles based on theme state
  const isDark = themeMode === "dark";
  const readingSurfaceStyle = useMemo(
    () => ({
      background: reduceDynamicBackground
        ? (isDark ? "rgba(10, 16, 30, 0.72)" : "rgba(255, 255, 255, 0.85)")
        : (isDark ? "rgba(10, 16, 30, 0.6)" : "rgba(255, 255, 255, 0.65)"),
      border: isDark ? "1px solid rgba(0, 213, 255, 0.08)" : "1px solid rgba(0, 0, 0, 0.08)",
      boxShadow: reduceDynamicBackground
        ? (isDark
          ? "0 12px 40px rgba(0, 0, 0, 0.35), inset 0 1px 0 rgba(255, 255, 255, 0.02)"
          : "0 12px 40px rgba(0, 0, 0, 0.08), inset 0 1px 0 rgba(255, 255, 255, 0.4)")
        : "0 10px 30px rgba(0, 0, 0, 0.28)",
      backdropFilter: reduceDynamicBackground ? "blur(12px)" : "blur(4px)",
      WebkitBackdropFilter: reduceDynamicBackground ? "blur(12px)" : "blur(4px)",
      transition: "background 0.3s ease, border-color 0.3s ease",
    }),
    [reduceDynamicBackground, isDark]
  );
  const readingVeilStyle = useMemo(
    () => ({
      background: reduceDynamicBackground
        ? (isDark
          ? "linear-gradient(90deg, rgba(11,16,32,0.02) 0%, rgba(11,16,32,0.11) 10%, rgba(11,16,32,0.2) 50%, rgba(11,16,32,0.11) 90%, rgba(11,16,32,0.02) 100%)"
          : "linear-gradient(90deg, rgba(255,255,255,0.02) 0%, rgba(255,255,255,0.3) 10%, rgba(255,255,255,0.6) 50%, rgba(255,255,255,0.3) 90%, rgba(255,255,255,0.02) 100%)"
        )
        : (isDark
          ? "linear-gradient(90deg, rgba(11,16,32,0) 0%, rgba(11,16,32,0.08) 50%, rgba(11,16,32,0) 100%)"
          : "linear-gradient(90deg, rgba(255,255,255,0) 0%, rgba(255,255,255,0.2) 50%, rgba(255,255,255,0) 100%)"),
      transition: "background 0.3s ease",
    }),
    [reduceDynamicBackground, isDark]
  );

  useEffect(() => {
    if (themeMode === "dark") {
      document.documentElement.classList.add("dark");
    } else {
      document.documentElement.classList.remove("dark");
    }
  }, [themeMode]);

  const attachments = useMemo(() => {
    const fromBackend = backendFiles.map(mapBackendFileToAttachment);
    return [...pendingFiles, ...fromBackend];
  }, [backendFiles, pendingFiles]);

  const sessionListItems: SessionItem[] = useMemo(
    () =>
      sessions.map((s) => ({
        id: s.session_id,
        title: s.title || "新选题会话",
        lastTime: formatRelative(s.updated_at),
        conclusion: toConclusion(s.last_decision),
        mode: modeOrDefault(s.last_mode || analysisMode),
        messageCount: Number(s.message_count || 0),
      })),
    [sessions, analysisMode]
  );

  useEffect(() => {
    persistConfig({
      analysisMode,
      fromYear,
      topN,
      useCustomPipelineTuning,
      pipelineTuning,
      fileUploadEnabled,
      imageUnderstandingEnabled,
      useContext,
      includeUploadedContext,
      includeImageContext,
      reduceDynamicBackground,
      structuredProbeInput,
      themeMode,
    });
  }, [
    analysisMode,
    fromYear,
    topN,
    useCustomPipelineTuning,
    pipelineTuning,
    fileUploadEnabled,
    imageUnderstandingEnabled,
    useContext,
    includeUploadedContext,
    includeImageContext,
    reduceDynamicBackground,
    structuredProbeInput,
    themeMode,
  ]);

  useEffect(() => {
    if (!useCustomPipelineTuning) {
      setPipelineTuning((prev) => ({
        ...prev,
        candidatePoolMinRows: modeDefaultCandidatePoolMinRows(analysisMode),
      }));
    }
  }, [analysisMode, useCustomPipelineTuning]);

  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight;
    }
  }, [messages.length, appState, currentMeta?.reportText]);

  const setTransientError = useCallback((msg: string) => {
    setErrorHint(msg);
    window.setTimeout(() => setErrorHint(""), 4000);
  }, []);

  const refreshHealth = useCallback(async () => {
    const data = await fetchJson<HealthInfo>("/api/health");
    setHealth(data);
  }, []);

  const refreshRuns = useCallback(async () => {
    const data = await fetchJson<{ ok: boolean; runs: RunArtifact[] }>("/api/runs?limit=10");
    setRecentRuns(data.runs || []);
  }, []);

  const refreshSessions = useCallback(async (preferredSessionId?: string | null) => {
    const data = await fetchJson<{ ok: boolean; sessions: BackendSessionSummary[] }>("/api/sessions");
    const items = data.sessions || [];
    setSessions(items);
    const preferred = String(preferredSessionId || "").trim();
    if (preferred && items.some((s) => s.session_id === preferred)) {
      setActiveSessionId(preferred);
      return;
    }
    if (!activeSessionId && items.length > 0) {
      setActiveSessionId(items[0].session_id);
    }
  }, [activeSessionId]);

  const applySessionMetaFromBackend = useCallback(
    (
      sessionId: string,
      summary: BackendSessionSummary,
      rows: BackendMessage[],
      meta?: BackendSessionMetaPayload
    ) => {
      const latestReport = findLatestReport(rows);
      setSessionMetaMap((prev) => {
        const old = prev[sessionId];
        const decision = toConclusion(summary.last_decision) || parseDecisionFromReport(latestReport);
        const processingFromDecision = String(summary.last_decision || "").trim().toLowerCase() === "pending-llm";
        const processingRaw = meta?.is_processing ?? summary.is_processing;
        const processing = processingRaw === undefined ? processingFromDecision : Boolean(processingRaw);
        const pendingNote = String(meta?.pending_note || summary.pending_note || "").trim();
        return {
          ...prev,
          [sessionId]: {
            reportText: latestReport || old?.reportText || "",
            decision: decision || old?.decision || null,
            reportPath: summary.last_report_path || old?.reportPath || "",
            processing,
            processingNote: processing ? (pendingNote || old?.processingNote || "") : "",
            baselineSummary: meta?.baseline_summary || old?.baselineSummary,
            tightenedSummary: meta?.tightened_summary || old?.tightenedSummary,
            evidenceFiles: meta?.evidence_files || old?.evidenceFiles,
            strictPreview: meta?.strict_preview || old?.strictPreview || [],
            priorityPreview: meta?.priority_preview || old?.priorityPreview || [],
          },
        };
      });
    },
    []
  );

  const loadSessionDetail = useCallback(
    async (sessionId: string) => {
      if (!sessionId) return;
      const data = await fetchJson<{
        ok: boolean;
        session: BackendSessionSummary;
        meta?: BackendSessionMetaPayload;
        messages: BackendMessage[];
        files: BackendFile[];
      }>(`/api/sessions/${encodeURIComponent(sessionId)}`);

      setMessages(mapBackendMessages(data.messages || []));
      setBackendFiles(data.files || []);
      setPendingFiles((prev) => prev.filter((f) => f.status === "failed"));
      applySessionMetaFromBackend(sessionId, data.session, data.messages || [], data.meta);

      const sessionMode = modeOrDefault(data.session.last_mode || analysisMode);
      if (modeOptions.includes(sessionMode)) {
        setAnalysisMode(sessionMode);
      }

      const hasReport = Boolean(data.session.last_report_path);
      setPipelineStages(
        hasReport
          ? createInitialStages().map((s) => ({ ...s, status: "completed" as StageStatus }))
          : createInitialStages()
      );
    },
    [analysisMode, applySessionMetaFromBackend]
  );

  const ensureSession = useCallback(async (): Promise<string> => {
    if (activeSessionId) return activeSessionId;
    const created = await fetchJson<{ ok: boolean; session: BackendSessionSummary }>("/api/sessions/new", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title: "" }),
    });
    const sid = created.session.session_id;
    setActiveSessionId(sid);
    await refreshSessions(sid);
    await loadSessionDetail(sid);
    return sid;
  }, [activeSessionId, loadSessionDetail, refreshSessions]);

  const handleNewSession = useCallback(async () => {
    if (isRunning) return;
    try {
      const created = await fetchJson<{ ok: boolean; session: BackendSessionSummary }>("/api/sessions/new", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title: "" }),
      });
      const sid = created.session.session_id;
      setActiveSessionId(sid);
      setMessages([]);
      setBackendFiles([]);
      setPendingFiles([]);
      setPipelineStages(createInitialStages());
      await refreshSessions(sid);
      await loadSessionDetail(sid);
      if (window.innerWidth < 768) {
        setSidebarOpen(false);
      }
    } catch (err) {
      setTransientError(err instanceof Error ? err.message : String(err));
    }
  }, [isRunning, loadSessionDetail, refreshSessions, setTransientError]);

  const handleSelectSession = useCallback(
    async (id: string) => {
      if (isRunning || !id) return;
      try {
        setActiveSessionId(id);
        await loadSessionDetail(id);
        if (window.innerWidth < 768) {
          setSidebarOpen(false);
        }
      } catch (err) {
        setTransientError(err instanceof Error ? err.message : String(err));
      }
    },
    [isRunning, loadSessionDetail, setTransientError]
  );

  const handleDeleteSession = useCallback(
    async (id: string) => {
      if (!id || isRunning) return;
      const now = Date.now();
      const guard = deletePromptGuardRef.current;
      if (guard.locked || now - guard.lastAt < 900) return;
      guard.locked = true;
      guard.lastAt = now;
      const target = sessions.find((s) => s.session_id === id);
      try {
        const ok = window.confirm(`确认删除会话「${target?.title || id}」？该会话的附件会一并删除。`);
        if (!ok) return;
        await fetchJson(`/api/sessions/${encodeURIComponent(id)}`, {
          method: "DELETE",
        });
        setSessionMetaMap((prev) => {
          const next = { ...prev };
          delete next[id];
          return next;
        });
        if (activeSessionId === id) {
          setActiveSessionId(null);
          setMessages([]);
          setBackendFiles([]);
          setPendingFiles([]);
          setPipelineStages(createInitialStages());
        }
        await refreshSessions();
      } catch (err) {
        setTransientError(err instanceof Error ? err.message : String(err));
      } finally {
        deletePromptGuardRef.current.locked = false;
        deletePromptGuardRef.current.lastAt = Date.now();
      }
    },
    [activeSessionId, isRunning, refreshSessions, sessions, setTransientError]
  );

  const handleSessionTitleChange = useCallback(
    async (title: string) => {
      if (!activeSessionId || !title.trim()) return;
      try {
        await fetchJson(`/api/sessions/${encodeURIComponent(activeSessionId)}/rename`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ title: title.trim() }),
        });
        await refreshSessions();
      } catch (err) {
        setTransientError(err instanceof Error ? err.message : String(err));
      }
    },
    [activeSessionId, refreshSessions, setTransientError]
  );

  const applyStageEvent = useCallback((ev: StreamStageEvent) => {
    const stageId = stageIdMap[ev.stage] || ev.stage.toLowerCase().replace(/\s+/g, "_");
    const stageName = stageId === "parse" ? "输入解析" : ev.stage;
    setPipelineStages((prev) => {
      const idx = prev.findIndex((s) => s.id === stageId);
      if (idx < 0) {
        return [
          ...prev,
          {
            id: stageId,
            name: stageName,
            description: ev.message || "处理中",
            status: ev.status,
            detail: ev.message || "",
          },
        ];
      }
      return prev.map((s, i) =>
        i === idx
          ? {
            ...s,
            status: ev.status as StageStatus,
            detail: ev.message || s.detail,
          }
          : s
      );
    });
  }, []);

  const runStream = useCallback(
    async (action: StreamAction, text: string) => {
      if (isRunning) return;
      if (!text.trim() && action === "discuss") return;

      const sessionId = await ensureSession();
      const rawInput = text.trim();
      const message = rawInput || (action === "rerun" ? "请基于当前上下文重跑并更新报告。" : "(附件提交)");

      const currentTitle =
        sessions.find((s) => s.session_id === sessionId)?.title || activeSession?.title || "";
      if (rawInput && currentTitle.startsWith("新选题会话")) {
        const suggested = suggestSessionTitleFromInput(rawInput);
        if (suggested) {
          try {
            await fetchJson(`/api/sessions/${encodeURIComponent(sessionId)}/rename`, {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ title: suggested }),
            });
            await refreshSessions();
          } catch {
            // ignore rename failures and continue stream
          }
        }
      }

      const userMessage: Message = {
        id: `msg_${uid()}`,
        role: "user",
        content: message,
        type: "text",
        timestamp: formatTimestamp(new Date().toISOString()),
      };
      setMessages((prev) => [...prev, userMessage]);

      setIsRunning(true);
      setRunAction(action);
      setErrorHint("");
      setPipelineStages(createPrimedStages(action));

      try {
        const payload = {
          session_id: sessionId,
          message,
          action,
          from_year: Math.max(1900, Math.min(2100, Number(fromYear || "2010"))),
          top_n: Math.max(20, Math.min(300, Number(topN || "150"))),
          analysis_mode: analysisMode,
          use_context: useContext,
          include_uploaded_context: includeUploadedContext,
          include_image_context: includeImageContext && imageUnderstandingEnabled,
          pipeline_tuning: useCustomPipelineTuning
            ? {
              candidate_pool_min_rows: Math.max(4, Math.min(80, Number(pipelineTuning.candidatePoolMinRows || 0))),
              fallback_min_match_groups: Math.max(1, Math.min(12, Number(pipelineTuning.fallbackMinMatchGroups || 0))),
              drop_review_protocol: Boolean(pipelineTuning.dropReviewProtocol),
              drop_non_effect_design: Boolean(pipelineTuning.dropNonEffectDesign),
              llm_triage_max_rows: Math.max(0, Math.min(120, Number(pipelineTuning.llmTriageMaxRows || 0))),
              llm_triage_timeout_sec: Math.max(20, Math.min(240, Number(pipelineTuning.llmTriageTimeoutSec || 0))),
            }
            : undefined,
        };

        const resp = await fetch(apiPath("/api/chat_stream"), {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        if (!resp.ok || !resp.body) {
          throw new Error(`stream failed: HTTP ${resp.status}`);
        }

        const reader = resp.body.getReader();
        const decoder = new TextDecoder("utf-8");
        let buffer = "";
        let gotFinal = false;

        while (true) {
          const { done, value } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });
          const lines = buffer.split("\n");
          buffer = lines.pop() || "";
          for (const raw of lines) {
            const line = raw.trim();
            if (!line) continue;
            let event: any;
            try {
              event = JSON.parse(line);
            } catch {
              continue;
            }

            if (event.type === "session" && event.session_id && event.session_id !== activeSessionId) {
              setActiveSessionId(String(event.session_id));
              continue;
            }

            if (event.type === "stage") {
              applyStageEvent({
                type: "stage",
                stage: String(event.stage || ""),
                status: event.status || "running",
                message: String(event.message || ""),
              });
              continue;
            }

            if (event.type === "error") {
              setTransientError(String(event.message || "运行失败"));
              continue;
            }

            if (event.type === "final") {
              gotFinal = true;
              const reply = String(event.reply || "");
              const result = (event.result || {}) as StreamFinalResult;
              if (result.mode === "discussion") {
                const assistantMsg: Message = {
                  id: `msg_${uid()}`,
                  role: "agent",
                  content: reply,
                  type: "text",
                  timestamp: formatTimestamp(new Date().toISOString()),
                };
                setMessages((prev) => [...prev, assistantMsg]);
              } else {
                const processing = Boolean(result.processing);
                const processingNote = String(result.processing_note || "").trim();
                setSessionMetaMap((prev) => {
                  const old = prev[sessionId];
                  return {
                    ...prev,
                    [sessionId]: {
                      reportText: reply,
                      decision:
                        toConclusion(result.decision?.label || "") ||
                        parseDecisionFromReport(reply) ||
                        old?.decision ||
                        null,
                      reportPath: result.report_path || old?.reportPath || "",
                      processing,
                      processingNote: processing ? (processingNote || old?.processingNote || "") : "",
                      baselineSummary: result.baseline_summary || old?.baselineSummary,
                      tightenedSummary: result.tightened_summary || old?.tightenedSummary,
                      evidenceFiles: result.evidence_files || old?.evidenceFiles,
                      strictPreview: result.strict_preview || old?.strictPreview || [],
                      priorityPreview: result.priority_preview || old?.priorityPreview || [],
                    },
                  };
                });
                if (processing) {
                  applyStageEvent({
                    type: "stage",
                    stage: "摘要抽取",
                    status: "running",
                    message: processingNote || "LLM 复核仍在处理中，后台会继续补全。",
                  });
                }

                const assistantMsg: Message = {
                  id: `msg_${uid()}`,
                  role: "agent",
                  content: buildNaturalReportSummary(
                    reply,
                    result.decision?.label || "",
                    processing ? (processingNote || "LLM 复核仍在处理中") : ""
                  ),
                  type: "report",
                  timestamp: formatTimestamp(new Date().toISOString()),
                };
                setMessages((prev) => [...prev, assistantMsg]);
              }
            }
          }
        }

        if (!gotFinal) {
          setTransientError("流程结束但未收到 final 事件。");
        }
      } catch (err) {
        setTransientError(err instanceof Error ? err.message : String(err));
      } finally {
        setIsRunning(false);
        await refreshSessions();
        await loadSessionDetail(sessionId);
        await refreshRuns();
      }
    },
    [
      activeSessionId,
      activeSession,
      analysisMode,
      applyStageEvent,
      ensureSession,
      fromYear,
      imageUnderstandingEnabled,
      includeImageContext,
      includeUploadedContext,
      isRunning,
      loadSessionDetail,
      pipelineTuning,
      refreshRuns,
      refreshSessions,
      sessions,
      setTransientError,
      topN,
      useCustomPipelineTuning,
      useContext,
    ]
  );

  const runStructuredProbe = useCallback(async () => {
    if (isRunning || isProbeRunning) return;
    const groups = parseStructuredProbeInput(structuredProbeInput);
    if (groups.length < 2) {
      setTransientError("结构化 Probe 至少需要 2 个关键词组（每行一个组）。");
      return;
    }

    setIsProbeRunning(true);
    try {
      const sessionId = await ensureSession();
      const titleSeed = groups.map((g) => g[0]).slice(0, 3).join(" + ");
      const currentTitle =
        sessions.find((s) => s.session_id === sessionId)?.title || activeSession?.title || "";
      if (titleSeed && currentTitle.startsWith("新选题会话")) {
        try {
          await fetchJson(`/api/sessions/${encodeURIComponent(sessionId)}/rename`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ title: titleSeed }),
          });
        } catch {
          // ignore rename failures
        }
      }
      const payload = {
        session_id: sessionId,
        topic_groups: groups,
        from_year: Math.max(1900, Math.min(2100, Number(fromYear || "2010"))),
        top_n: Math.max(20, Math.min(300, Number(topN || "150"))),
        tag: `probe_${new Date().toISOString().slice(0, 10)}`,
      };
      const data = await fetchJson<{
        ok: boolean;
        report_markdown?: string;
        strict_preview?: StrictPreviewItem[];
        metrics?: { decision_hint?: string };
      }>("/api/probe", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!data.ok) {
        throw new Error("Probe 运行失败");
      }

      const report = String(data.report_markdown || "").trim();
      if (report) {
        setSessionMetaMap((prev) => {
          const old = prev[sessionId];
          return {
            ...prev,
            [sessionId]: {
              reportText: report,
              decision:
                toConclusion(data.metrics?.decision_hint || "") ||
                parseDecisionFromReport(report) ||
                old?.decision ||
                null,
              reportPath: old?.reportPath || "",
              processing: false,
              processingNote: "",
              baselineSummary: old?.baselineSummary,
              tightenedSummary: old?.tightenedSummary,
              evidenceFiles: old?.evidenceFiles,
              strictPreview: data.strict_preview || old?.strictPreview || [],
              priorityPreview: old?.priorityPreview || [],
            },
          };
        });
      }
      await refreshSessions();
      await loadSessionDetail(sessionId);
      await refreshRuns();
    } catch (err) {
      setTransientError(err instanceof Error ? err.message : String(err));
    } finally {
      setIsProbeRunning(false);
    }
  }, [
    activeSession?.title,
    ensureSession,
    fromYear,
    isProbeRunning,
    isRunning,
    loadSessionDetail,
    refreshRuns,
    refreshSessions,
    sessions,
    setTransientError,
    structuredProbeInput,
    topN,
  ]);

  const handleUploadFiles = useCallback(
    async (files: File[]) => {
      if (!files.length) return;
      const sessionId = await ensureSession();
      const backendUploadEnabled = !!health?.feature_file_upload_enabled;
      if (!backendUploadEnabled || !fileUploadEnabled) {
        setTransientError("文件上传处理已关闭，请在配置里开启。");
        return;
      }

      for (const file of files) {
        const localId = `tmp_${uid()}`;
        const ext = extractExt(file.name);
        const pending: Attachment = {
          id: localId,
          name: file.name,
          fileType: ext,
          status: "uploading",
          isImage: ["png", "jpg", "jpeg", "webp", "gif", "bmp"].includes(ext),
          recognitionReady: false,
        };
        setPendingFiles((prev) => [pending, ...prev]);

        try {
          const form = new FormData();
          form.append("session_id", sessionId);
          form.append("file", file);
          form.append(
            "enable_image_understanding",
            String(Boolean(enableImageUnderstandingForUpload && imageUnderstandingEnabled))
          );
          const resp = await fetch(apiPath("/api/upload"), {
            method: "POST",
            body: form,
          });
          const data = await resp.json().catch(() => ({}));
          if (!resp.ok || !data.ok) {
            const msg = data.message || data.error || `HTTP ${resp.status}`;
            setPendingFiles((prev) =>
              prev.map((it) =>
                it.id === localId
                  ? {
                    ...it,
                    status: "failed",
                    error: String(msg),
                    summary: `上传失败：${msg}`,
                  }
                  : it
              )
            );
            continue;
          }

          setPendingFiles((prev) => prev.filter((it) => it.id !== localId));
          await loadSessionDetail(sessionId);
          await refreshSessions();
        } catch (err) {
          const msg = err instanceof Error ? err.message : String(err);
          setPendingFiles((prev) =>
            prev.map((it) =>
              it.id === localId
                ? {
                  ...it,
                  status: "failed",
                  error: msg,
                  summary: `上传异常：${msg}`,
                }
                : it
            )
          );
        }
      }
    },
    [
      enableImageUnderstandingForUpload,
      ensureSession,
      fileUploadEnabled,
      health?.feature_file_upload_enabled,
      imageUnderstandingEnabled,
      loadSessionDetail,
      refreshSessions,
      setTransientError,
    ]
  );

  const handleRemoveAttachment = useCallback(
    async (attachmentId: string) => {
      if (!attachmentId) return;
      if (pendingFiles.some((f) => f.id === attachmentId)) {
        setPendingFiles((prev) => prev.filter((f) => f.id !== attachmentId));
        return;
      }
      if (!activeSessionId) {
        return;
      }
      try {
        await fetchJson(
          `/api/files/${encodeURIComponent(attachmentId)}?session_id=${encodeURIComponent(activeSessionId)}`,
          { method: "DELETE" }
        );
        await loadSessionDetail(activeSessionId);
        await refreshSessions();
      } catch (err) {
        setTransientError(err instanceof Error ? err.message : String(err));
      }
    },
    [activeSessionId, loadSessionDetail, pendingFiles, refreshSessions, setTransientError]
  );

  const handleModeChange = useCallback((mode: AnalysisMode) => {
    setAnalysisMode(mode);
  }, []);

  const init = useCallback(async () => {
    try {
      await refreshHealth();
      await refreshSessions();
      await refreshRuns();
    } catch (err) {
      setTransientError(err instanceof Error ? err.message : String(err));
    }
  }, [refreshHealth, refreshRuns, refreshSessions, setTransientError]);

  useEffect(() => {
    init();
  }, [init]);

  useEffect(() => {
    if (!activeSessionId && sessions.length > 0) {
      setActiveSessionId(sessions[0].session_id);
      return;
    }
    if (activeSessionId && !sessions.some((s) => s.session_id === activeSessionId)) {
      if (sessions.length > 0) {
        setActiveSessionId(sessions[0].session_id);
      } else {
        setActiveSessionId(null);
        setMessages([]);
        setBackendFiles([]);
      }
      return;
    }
    if (activeSessionId) {
      loadSessionDetail(activeSessionId).catch((err) => {
        setTransientError(err instanceof Error ? err.message : String(err));
      });
    }
  }, [activeSessionId, sessions, loadSessionDetail, setTransientError]);

  useEffect(() => {
    if (!activeSessionId || isRunning || !currentMeta?.processing) return;
    let cancelled = false;
    const timer = window.setInterval(() => {
      if (cancelled) return;
      loadSessionDetail(activeSessionId)
        .then(() => refreshSessions())
        .then(() => refreshRuns())
        .catch(() => {
          // keep polling; transient failures are expected during long jobs
        });
    }, 8000);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [activeSessionId, currentMeta?.processing, isRunning, loadSessionDetail, refreshRuns, refreshSessions]);

  return (
    <div
      className="h-screen w-screen flex overflow-hidden transition-colors duration-300"
      style={{
        background: isDark
          ? "linear-gradient(145deg, #0B1020 0%, #0E1428 40%, #111830 70%, #0B1020 100%)"
          : "linear-gradient(145deg, #F8FAFC 0%, #F1F5F9 40%, #E2E8F0 70%, #F8FAFC 100%)",
        fontFamily: "'Inter', system-ui, -apple-system, sans-serif",
      }}
    >
      <BeamBackground
        state={(appState as BeamState) || "idle"}
        reducedInCenter={reduceDynamicBackground}
        themeMode={themeMode}
      />
      <div
        className="fixed inset-0 pointer-events-none z-0"
        style={{
          backgroundImage: isDark
            ? `
            linear-gradient(rgba(0, 213, 255, 0.015) 1px, transparent 1px),
            linear-gradient(90deg, rgba(0, 213, 255, 0.015) 1px, transparent 1px)
          `
            : `
            linear-gradient(rgba(0, 136, 204, 0.04) 1px, transparent 1px),
            linear-gradient(90deg, rgba(0, 136, 204, 0.04) 1px, transparent 1px)
          `,
          backgroundSize: "60px 60px",
        }}
      />
      <div
        className="fixed inset-0 pointer-events-none z-0 opacity-[0.025]"
        style={{
          backgroundImage:
            "url(\"data:image/svg+xml,%3Csvg viewBox='0 0 256 256' xmlns='http://www.w3.org/2000/svg'%3E%3Cfilter id='noise'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='0.9' numOctaves='4' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23noise)'/%3E%3C/svg%3E\")",
          backgroundRepeat: "repeat",
          backgroundSize: "256px 256px",
        }}
      />

      <SessionSidebar
        sessions={sessionListItems}
        activeSessionId={activeSessionId}
        onSelectSession={handleSelectSession}
        onNewSession={handleNewSession}
        onDeleteSession={handleDeleteSession}
        isOpen={sidebarOpen}
        onClose={() => setSidebarOpen(false)}
      />

      <div className="flex-1 flex flex-col min-w-0 relative z-10">
        {activeSession ? (
          <>
            <TopBar
              mode={analysisMode}
              onModeChange={handleModeChange}
              isRunning={isRunning}
              sessionTitle={activeSession.title}
              onSessionTitleChange={handleSessionTitleChange}
              onToggleDrawer={() => setDrawerOpen(!drawerOpen)}
              onToggleSidebar={() => setSidebarOpen(!sidebarOpen)}
              sidebarOpen={sidebarOpen}
            />

            <div className="relative flex-1 min-h-0 flex flex-col">
              <div className="pointer-events-none absolute inset-y-3 left-0 right-0 z-0 px-2 md:px-4 lg:px-6">
                <div className="h-full max-w-[996px] mx-auto rounded-[22px]" style={readingSurfaceStyle} />
              </div>
              <div className="pointer-events-none absolute inset-y-0 left-0 right-0 z-0 px-4 md:px-7 lg:px-10">
                <div className="h-full max-w-[1020px] mx-auto rounded-[24px]" style={readingVeilStyle} />
              </div>

              <div
                ref={scrollRef}
                className="relative z-10 flex-1 overflow-y-auto px-4 md:px-6 lg:px-8 pb-4"
                style={{ scrollbarWidth: "none" }}
              >
                <div className="max-w-[960px] mx-auto py-4 space-y-5">
                  {(appState !== "idle" || isRunning) && (
                    <div
                      className="p-4 md:p-5 rounded-xl"
                      style={{
                        background: "var(--mp-glass)",
                        border: "1px solid var(--mp-glass-border)",
                        boxShadow: "0 0 20px rgba(0, 213, 255, 0.03)",
                      }}
                    >
                      <PipelineTrack stages={pipelineStages} isVisible={true} />
                    </div>
                  )}

                  {appState === "idle" && messages.length === 0 && (
                    <motion.div
                      className="flex flex-col items-center justify-center py-16"
                      initial={{ opacity: 0, y: 12 }}
                      animate={{ opacity: 1, y: 0 }}
                      transition={{ duration: 0.5 }}
                    >
                      <motion.div
                        className="w-12 h-12 rounded-xl flex items-center justify-center mb-4"
                        style={{
                          background: "rgba(0, 213, 255, 0.06)",
                          border: "1px solid rgba(0, 213, 255, 0.1)",
                        }}
                        animate={{
                          boxShadow: [
                            "0 0 20px rgba(0, 213, 255, 0.04)",
                            "0 0 30px rgba(0, 213, 255, 0.08)",
                            "0 0 20px rgba(0, 213, 255, 0.04)",
                          ],
                        }}
                        transition={{ duration: 3, repeat: Infinity, ease: "easeInOut" }}
                      >
                        <Sparkles className="w-5 h-5" style={{ color: "#00D5FF", opacity: 0.7 }} />
                      </motion.div>
                      <p style={{ fontSize: "14px", color: "#5A6480", textAlign: "center" }}>
                        输入你的 Meta 分析选题，点击「检索」开始评估
                      </p>
                      <p style={{ fontSize: "12px", color: "#3A4460", marginTop: "6px", textAlign: "center" }}>
                        首次完成后可继续讨论或再检索
                      </p>
                    </motion.div>
                  )}

                  {errorHint && (
                    <div
                      className="px-3 py-2 rounded-lg"
                      style={{
                        fontSize: "12px",
                        color: "#FF8A3D",
                        background: "rgba(255, 138, 61, 0.08)",
                        border: "1px solid rgba(255, 138, 61, 0.18)",
                      }}
                    >
                      {errorHint}
                    </div>
                  )}

                  {currentMeta?.processing && (
                    <div
                      className="px-3 py-2 rounded-lg"
                      style={{
                        fontSize: "12px",
                        color: "var(--foreground)",
                        background: "rgba(0, 213, 255, 0.08)",
                        border: "1px solid rgba(0, 213, 255, 0.2)",
                      }}
                    >
                      阶段性结果已返回，正在后台补齐论文级细判与中文摘要，完成后会自动刷新。
                    </div>
                  )}

                  <div className="space-y-3">
                    {messages.map((msg) => (
                      <MessageBubble key={msg.id} message={msg} />
                    ))}
                  </div>

                  <ReportView
                    visible={Boolean(currentMeta?.reportText)}
                    reportText={currentMeta?.reportText || ""}
                    decision={currentMeta?.decision || null}
                    reportPath={currentMeta?.reportPath}
                    baselineSummary={currentMeta?.baselineSummary}
                    tightenedSummary={currentMeta?.tightenedSummary}
                    evidenceFiles={currentMeta?.evidenceFiles}
                  />
                  <LiteratureTable
                    visible={Boolean(currentMeta?.reportText)}
                    priorityItems={currentMeta?.priorityPreview || []}
                    strictPreview={currentMeta?.strictPreview || []}
                  />
                </div>
              </div>

              <div
                className="relative z-10 shrink-0 px-4 md:px-6 lg:px-8 pb-4 pt-2"
                style={{
                  background: "var(--background)",
                  maskImage: "linear-gradient(to top, black 60%, transparent)",
                  WebkitMaskImage: "linear-gradient(to top, black 60%, transparent)",
                }}
              >
                <div className="max-w-[960px] mx-auto relative">
                  {/* Floating MetaBot directly above InputArea */}
                  <div className="flex justify-center mb-2">
                    <MetaBot status={currentBotStatus} size={48} />
                  </div>
                  <InputArea
                    onContinue={(text) =>
                      runStream(currentMeta?.reportText ? "discuss" : "rerun", text)
                    }
                    onReSearch={(text) => runStream("rerun", text)}
                    onUploadFiles={handleUploadFiles}
                    onRemoveAttachment={handleRemoveAttachment}
                    isRunning={isRunning}
                    fileUploadEnabled={Boolean(health?.feature_file_upload_enabled) && fileUploadEnabled}
                    imageUnderstandingEnabled={Boolean(health?.feature_image_understanding_enabled) && imageUnderstandingEnabled}
                    attachments={attachments}
                    enableImageUnderstandingForUpload={enableImageUnderstandingForUpload}
                    onToggleImageUnderstandingForUpload={setEnableImageUnderstandingForUpload}
                    hasReportContext={Boolean(currentMeta?.reportText)}
                  />
                </div>
              </div>
            </div>
          </>
        ) : (
          <EmptyState
            sidebarOpen={sidebarOpen}
            onToggleSidebar={() => setSidebarOpen(true)}
          />
        )}
      </div>

      <ConfigDrawer
        isOpen={drawerOpen}
        onClose={() => setDrawerOpen(false)}
        analysisMode={analysisMode}
        fromYear={fromYear}
        onFromYearChange={setFromYear}
        topN={topN}
        onTopNChange={setTopN}
        useCustomPipelineTuning={useCustomPipelineTuning}
        onUseCustomPipelineTuningChange={setUseCustomPipelineTuning}
        pipelineTuning={pipelineTuning}
        onPipelineTuningChange={setPipelineTuning}
        fileUploadEnabled={fileUploadEnabled}
        onFileUploadToggle={setFileUploadEnabled}
        imageUnderstandingEnabled={imageUnderstandingEnabled}
        onImageUnderstandingToggle={setImageUnderstandingEnabled}
        useContext={useContext}
        onUseContextToggle={setUseContext}
        includeUploadedContext={includeUploadedContext}
        onIncludeUploadedContextToggle={setIncludeUploadedContext}
        includeImageContext={includeImageContext}
        onIncludeImageContextToggle={setIncludeImageContext}
        reduceDynamicBackground={reduceDynamicBackground}
        onReduceDynamicBackgroundToggle={setReduceDynamicBackground}
        themeMode={themeMode}
        onThemeModeChange={setThemeMode}
        structuredProbeInput={structuredProbeInput}
        onStructuredProbeInputChange={setStructuredProbeInput}
        isProbeRunning={isProbeRunning}
        onRunStructuredProbe={runStructuredProbe}
        health={health}
        recentRuns={recentRuns}
        onRefreshRuns={() => {
          refreshRuns().catch((err) => {
            setTransientError(err instanceof Error ? err.message : String(err));
          });
        }}
      />
    </div>
  );
}

function MessageBubble({ message }: { message: Message }) {
  const isUser = message.role === "user";

  return (
    <motion.div
      className={`flex ${isUser ? "justify-end" : "justify-start"}`}
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3 }}
    >
      <div
        className="max-w-[95%] md:max-w-[88%] px-4 py-3 rounded-xl"
        style={{
          background: isUser ? "var(--mp-glass-glow)" : "var(--mp-glass)",
          border: isUser
            ? "1px solid var(--border)"
            : "1px solid var(--mp-glass-border)",
          boxShadow: isUser ? "0 0 12px var(--mp-glass-glow)" : "none",
        }}
      >
        <p
          style={{
            fontSize: "13px",
            color: isUser ? "var(--foreground)" : "var(--muted-foreground)",
            lineHeight: 1.7,
            whiteSpace: "pre-wrap",
            wordBreak: "break-word",
          }}
        >
          {message.content}
        </p>
        <span
          className="block mt-1.5"
          style={{ fontSize: "10px", color: "var(--muted-foreground)", textAlign: isUser ? "right" : "left" }}
        >
          {message.timestamp}
        </span>
      </div>
    </motion.div>
  );
}

function EmptyState({
  sidebarOpen,
  onToggleSidebar,
}: {
  sidebarOpen: boolean;
  onToggleSidebar: () => void;
}) {
  return (
    <div className="flex-1 flex flex-col items-center justify-center relative z-10">
      {!sidebarOpen && (
        <button
          onClick={onToggleSidebar}
          className="absolute top-3 left-3 w-8 h-8 rounded-lg flex items-center justify-center cursor-pointer"
          style={{
            background: "var(--input-background)",
            color: "var(--muted-foreground)",
            border: "1px solid var(--border)",
          }}
          title="打开会话栏"
        >
          <PanelLeft className="w-4 h-4" />
        </button>
      )}

      <motion.div
        className="w-14 h-14 rounded-2xl flex items-center justify-center mb-4"
        style={{
          background: "linear-gradient(135deg, var(--mp-cyan) 0%, var(--mp-green) 100%)",
          boxShadow: "0 0 30px var(--ring)",
        }}
        animate={{
          boxShadow: [
            "0 0 24px var(--mp-glass-border)",
            "0 0 38px var(--ring)",
            "0 0 24px var(--mp-glass-border)",
          ],
        }}
        transition={{ duration: 3, repeat: Infinity, ease: "easeInOut" }}
      >
        <Cpu className="w-6 h-6 text-background" />
      </motion.div>
      <h2 style={{ fontSize: "20px", color: "var(--foreground)", marginBottom: "6px", fontWeight: 500 }}>
        镜谱 MetaPilot
      </h2>
      <p style={{ fontSize: "13px", color: "var(--muted-foreground)", textAlign: "center", maxWidth: "420px", lineHeight: 1.7 }}>
        点击左侧会话栏中的「新建」，输入你的 Meta 分析选题。系统会自动执行多阶段检索与可行性评估。
      </p>
    </div>
  );
}
