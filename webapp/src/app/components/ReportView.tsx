import { useMemo, useState } from "react";
import { motion, AnimatePresence } from "motion/react";
import { GlassCard } from "./GlassCard";
import { ConclusionBadge, type ConclusionType } from "./ConclusionBadge";
import {
  CheckCircle,
  BarChart3,
  RotateCcw,
  BookOpen,
  FolderOpen,
  Lightbulb,
  ListTodo,
} from "lucide-react";

interface EvidenceFiles {
  priority_csv?: string;
  priority_md?: string;
}

interface ReportViewProps {
  visible: boolean;
  reportText: string;
  decision: ConclusionType;
  reportPath?: string;
  baselineSummary?: string;
  tightenedSummary?: string;
  evidenceFiles?: EvidenceFiles;
}

const tabs = [
  { id: "conclusion", label: "结论", icon: CheckCircle },
  { id: "metrics", label: "指标释义", icon: BarChart3 },
  { id: "replay", label: "流程回放", icon: RotateCcw },
  { id: "reading", label: "深读建议", icon: BookOpen },
  { id: "files", label: "本地文件", icon: FolderOpen },
] as const;

type TabId = (typeof tabs)[number]["id"];

export function ReportView({
  visible,
  reportText,
  decision,
  reportPath,
  baselineSummary,
  tightenedSummary,
  evidenceFiles,
}: ReportViewProps) {
  const [activeTab, setActiveTab] = useState<TabId>("conclusion");

  const sections = useMemo(() => {
    const text = String(reportText || "");
    return {
      conclusion: extractSection(text, "结论", "指标释义") || text,
      metrics: extractSection(text, "指标释义", "流程回放"),
      replay: extractSection(text, "流程回放", "6. 候选文献深读建议"),
      reading: extractSection(text, "6. 候选文献深读建议", "我查到的核心数量"),
      files: extractSection(text, "本地结果文件", ""),
    };
  }, [reportText]);

  const quick = useMemo(() => {
    const text = String(reportText || "");
    const grab = (patterns: RegExp[]): string => {
      for (const p of patterns) {
        const m = text.match(p);
        if (m && m[1]) return String(m[1]).trim();
      }
      return "-";
    };

    const decisionText =
      decision === "go"
        ? "建议推进（Go）"
        : decision === "revise-go"
          ? "建议先收窄再推进（Revise-Go）"
          : decision === "no-go"
            ? "当前不建议推进（No-Go）"
            : "建议结合关键指标判断";

    const dedup = grab([/去重后候选[：:]\s*([0-9]+)/, /候选唯一记录[：:]\s*([0-9]+)/]);
    const strict = grab([/严格匹配候选[：:]\s*([0-9]+)/, /strict_candidates[=：:]\s*([0-9]+)/i]);
    const medium = grab([/中等放宽候选[^\n：:]*[：:]\s*([0-9]+)/, /medium_plus_candidates[=：:]\s*([0-9]+)/i]);
    const includable = grab([/预计最终可纳入区间[：:]\s*([0-9]+\s*[~～-]\s*[0-9]+)/]);

    const nextActions =
      decision === "go"
        ? [
            "先读 A/B 优先级文献摘要，锁定纳入标准。",
            "立刻做 20 篇全文试筛，验证提取表是否跑得通。",
            "确认效应量口径后再扩大到完整检索。",
          ]
        : decision === "no-go"
          ? [
              "先缩小题目范围（人群/干预/结局至少收紧 1 项）。",
              "把机制研究和干预效果研究分开，不要混在同一题里。",
              "重跑后优先看中等放宽候选是否明显上升。",
            ]
          : [
              "先把 PICO 写成一句话（人群+干预+主结局）。",
              "严格候选偏少时，先从中等放宽候选里筛可纳入研究。",
              "若已有同主题 Meta 过多，优先改成更窄的子问题。",
            ];

    return {
      decisionText,
      metrics: [
        { label: "候选总量", value: dedup, hint: "去重后" },
        { label: "严格命中", value: strict, hint: "全组命中" },
        { label: "放宽命中", value: medium, hint: "N-1 组命中" },
        { label: "可纳入预估", value: includable, hint: "区间" },
      ],
      nextActions,
    };
  }, [decision, reportText]);

  if (!visible) return null;

  return (
    <motion.div
      initial={{ opacity: 0, y: 16 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.6, delay: 0.2 }}
    >
      <div className="flex items-center gap-2 mb-4">
        <span
          style={{
            fontSize: "12px",
            fontWeight: 500,
            color: "var(--muted-foreground)",
            letterSpacing: "0.06em",
            textTransform: "uppercase",
          }}
        >
          分析报告
        </span>
        <span className="flex-1 h-px" style={{ background: "var(--border)" }} />
      </div>

      <GlassCard className="overflow-hidden" delay={0.3}>
        <div
          className="flex overflow-x-auto border-b"
          style={{ borderColor: "var(--border)", scrollbarWidth: "none" }}
        >
          {tabs.map((tab) => {
            const Icon = tab.icon;
            const isActive = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id)}
                className="flex items-center gap-1.5 px-4 py-3 whitespace-nowrap transition-all duration-200 relative cursor-pointer"
                style={{
                  fontSize: "13px",
                  fontWeight: isActive ? 500 : 400,
                  color: isActive ? "var(--mp-cyan)" : "var(--muted-foreground)",
                  background: isActive ? "var(--mp-glass-glow)" : "transparent",
                }}
              >
                <Icon className="w-3.5 h-3.5" />
                {tab.label}
                {isActive && (
                  <motion.div
                    className="absolute bottom-0 left-0 right-0 h-[2px]"
                    style={{ background: "linear-gradient(90deg, var(--mp-cyan), var(--mp-green))" }}
                    layoutId="report-tab-indicator"
                  />
                )}
              </button>
            );
          })}
        </div>

        <div className="p-5 md:p-6">
          <AnimatePresence mode="wait">
            {activeTab === "conclusion" && (
              <motion.div
                key="conclusion"
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -8 }}
                transition={{ duration: 0.3 }}
                className="space-y-4"
              >
                <div
                  className="p-3 rounded-lg"
                  style={{
                    background: "var(--secondary)",
                    border: "1px solid var(--border)",
                  }}
                >
                  <div className="flex items-center justify-between gap-3">
                    <div className="flex items-center gap-2">
                      <Lightbulb className="w-4 h-4" style={{ color: "var(--mp-cyan)" }} />
                      <span style={{ fontSize: "14px", color: "var(--foreground)", fontWeight: 600 }}>
                        {quick.decisionText}
                      </span>
                    </div>
                    <ConclusionBadge conclusion={decision} size="md" />
                  </div>
                  <div className="mt-3 grid grid-cols-2 md:grid-cols-4 gap-2">
                    {quick.metrics.map((m) => (
                      <div
                        key={m.label}
                        className="rounded-lg px-3 py-2"
                        style={{
                          background: "var(--input-background)",
                          border: "1px solid var(--border)",
                        }}
                      >
                        <div style={{ fontSize: "11px", color: "var(--muted-foreground)" }}>
                          {m.label}
                        </div>
                        <div style={{ fontSize: "16px", color: "var(--foreground)", fontWeight: 700 }}>
                          {m.value}
                        </div>
                        <div style={{ fontSize: "10px", color: "var(--muted-foreground)" }}>{m.hint}</div>
                      </div>
                    ))}
                  </div>
                </div>

                <div
                  className="p-3 rounded-lg"
                  style={{
                    background: "var(--secondary)",
                    border: "1px solid var(--border)",
                  }}
                >
                  <div className="flex items-center gap-2 mb-2">
                    <ListTodo className="w-4 h-4" style={{ color: "var(--mp-green)" }} />
                    <span style={{ fontSize: "13px", color: "var(--foreground)", fontWeight: 600 }}>
                      下一步怎么做（给研究者的操作建议）
                    </span>
                  </div>
                  <ol style={{ margin: 0, paddingLeft: "1rem", color: "var(--foreground)", fontSize: "13px", lineHeight: 1.7 }}>
                    {quick.nextActions.map((x) => (
                      <li key={x}>{x}</li>
                    ))}
                  </ol>
                </div>

                <details
                  style={{
                    background: "var(--secondary)",
                    border: "1px solid var(--border)",
                    borderRadius: "10px",
                    padding: "10px 12px",
                  }}
                >
                  <summary style={{ cursor: "pointer", color: "var(--foreground)", fontSize: "13px", fontWeight: 600 }}>
                    查看原始结论文本（展开）
                  </summary>
                  <div style={{ marginTop: "10px" }}>
                    <ReportBlock text={sections.conclusion || "暂无结论内容。"} />
                  </div>
                </details>
              </motion.div>
            )}

            {activeTab === "metrics" && (
              <motion.div
                key="metrics"
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -8 }}
                transition={{ duration: 0.3 }}
              >
                <ReportBlock text={sections.metrics || "本轮未提取到指标释义段落。"} />
              </motion.div>
            )}

            {activeTab === "replay" && (
              <motion.div
                key="replay"
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -8 }}
                transition={{ duration: 0.3 }}
              >
                <ReportBlock text={sections.replay || "本轮未提取到流程回放段落。"} />
              </motion.div>
            )}

            {activeTab === "reading" && (
              <motion.div
                key="reading"
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -8 }}
                transition={{ duration: 0.3 }}
              >
                <ReportBlock text={sections.reading || "本轮未提取到深读建议段落。"} />
              </motion.div>
            )}

            {activeTab === "files" && (
              <motion.div
                key="files"
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: -8 }}
                transition={{ duration: 0.3 }}
                className="space-y-3"
              >
                {renderFileLine("深度报告", reportPath)}
                {renderFileLine("baseline summary", baselineSummary)}
                {renderFileLine("tightened summary", tightenedSummary)}
                {renderFileLine("priority csv", evidenceFiles?.priority_csv)}
                {renderFileLine("priority md", evidenceFiles?.priority_md)}
                {sections.files && <ReportBlock text={sections.files} />}
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      </GlassCard>
    </motion.div>
  );
}

function renderFileLine(label: string, value?: string) {
  if (!value) return null;
  return (
    <div
      className="p-3 rounded-lg"
      style={{
        background: "var(--secondary)",
        border: "1px solid var(--border)",
      }}
    >
      <div style={{ fontSize: "11px", color: "var(--muted-foreground)", marginBottom: "4px" }}>{label}</div>
      <div style={{ fontSize: "12px", color: "var(--foreground)", fontFamily: "'JetBrains Mono', monospace", wordBreak: "break-word" }}>
        {value}
      </div>
    </div>
  );
}

function ReportBlock({ text }: { text: string }) {
  return (
    <pre
      style={{
        margin: 0,
        whiteSpace: "pre-wrap",
        wordBreak: "break-word",
        fontSize: "13px",
        lineHeight: 1.7,
        color: "var(--muted-foreground)",
      }}
    >
      {text}
    </pre>
  );
}

function extractSection(text: string, startTitle: string, endTitle: string): string {
  if (!text || !startTitle) return "";
  const startIdx = text.indexOf(startTitle);
  if (startIdx < 0) return "";
  const sliced = text.slice(startIdx + startTitle.length);
  if (!endTitle) return sliced.trim();
  const endIdx = sliced.indexOf(endTitle);
  if (endIdx < 0) return sliced.trim();
  return sliced.slice(0, endIdx).trim();
}
