import { Fragment, useMemo, useState } from "react";
import { motion } from "motion/react";
import { GlassCard } from "./GlassCard";
import {
  Filter,
  ExternalLink,
  BookOpen,
  ChevronRight,
  ChevronDown,
  Languages,
  CheckCircle2,
  AlertTriangle,
  CircleSlash,
} from "lucide-react";

export interface PriorityLiteratureItem {
  priority?: string;
  class_label?: string;
  verdict?: string;
  verdict_confidence?: string;
  title: string;
  title_zh?: string;
  year?: string;
  journal?: string;
  pmid?: string;
  doi?: string;
  url?: string;
  abstract?: string;
  abstract_zh?: string;
  action?: string;
  reason?: string;
  reason_zh?: string;
}

export interface StrictPreviewItem {
  title: string;
  year?: string;
  journal?: string;
  url?: string;
}

type FilterType = "all" | "A" | "include" | "exclude";

interface LiteratureTableProps {
  visible: boolean;
  priorityItems: PriorityLiteratureItem[];
  strictPreview: StrictPreviewItem[];
}

const CLASS_LABEL_ZH: Record<string, string> = {
  likely_intervention_effect: "干预效果研究",
  uncertain_need_abstract: "证据边缘（已给出倾向）",
  observational_or_non_effect: "观察/非效果研究",
  review_or_protocol: "综述/方案文",
  strict_preview: "候选命中预览",
};

const VERDICT_LABEL: Record<string, string> = {
  include_candidate: "可纳入候选",
  background_only: "背景阅读",
  exclude: "建议排除",
};

const VERDICT_STYLE: Record<string, { color: string; bg: string; icon: any }> = {
  include_candidate: { color: "var(--mp-green)", bg: "rgba(0, 156, 106, 0.15)", icon: CheckCircle2 },
  background_only: { color: "var(--mp-cyan)", bg: "rgba(0, 151, 178, 0.14)", icon: AlertTriangle },
  exclude: { color: "var(--destructive)", bg: "var(--destructive-muted)", icon: CircleSlash },
};

function zhClassLabel(raw?: string): string {
  const key = String(raw || "").trim();
  if (!key) return "待判断";
  return CLASS_LABEL_ZH[key] || key;
}

function verdictLabel(item: PriorityLiteratureItem): string {
  const key = String(item.verdict || "").trim();
  if (key && VERDICT_LABEL[key]) return VERDICT_LABEL[key];
  const cls = String(item.class_label || "");
  if (cls === "likely_intervention_effect") return "可纳入候选";
  if (cls === "review_or_protocol" || cls === "observational_or_non_effect") return "建议排除";
  return "背景阅读";
}

function verdictKey(item: PriorityLiteratureItem): string {
  const key = String(item.verdict || "").trim();
  if (VERDICT_STYLE[key]) return key;
  const cls = String(item.class_label || "");
  if (cls === "likely_intervention_effect") return "include_candidate";
  if (cls === "review_or_protocol" || cls === "observational_or_non_effect") return "exclude";
  return "background_only";
}

function confidenceZh(raw?: string): string {
  const c = String(raw || "").toLowerCase();
  if (c === "high") return "高";
  if (c === "low") return "低";
  return "中";
}

function brief(text?: string, n: number = 150): string {
  const s = String(text || "").replace(/\s+/g, " ").trim();
  if (!s) return "";
  return s.length > n ? `${s.slice(0, n)}...` : s;
}

function normalizeZhTitle(item: PriorityLiteratureItem): string {
  const zh = String(item.title_zh || "").trim();
  if (zh) return zh;
  return "（暂无中文标题）";
}

function normalizeZhAbstract(item: PriorityLiteratureItem): string {
  const zh = String(item.abstract_zh || "").trim();
  if (zh) return zh;
  const auto = String(item.reason_zh || "").trim();
  if (auto) return `中文判断：${auto}`;
  return "（暂无中文摘要，建议查看原文摘要）";
}

function makeRowKey(item: PriorityLiteratureItem, idx: number): string {
  return `${item.title || "row"}_${item.year || ""}_${idx}`;
}

export function LiteratureTable({
  visible,
  priorityItems,
  strictPreview,
}: LiteratureTableProps) {
  const [filter, setFilter] = useState<FilterType>("all");
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});

  const rows = useMemo(() => {
    if (priorityItems.length > 0) return priorityItems;
    return strictPreview.map((r) => ({
      priority: "B",
      class_label: "strict_preview",
      verdict: "background_only",
      verdict_confidence: "low",
      title: r.title,
      title_zh: "",
      year: r.year,
      journal: r.journal,
      url: r.url,
      abstract: "",
      abstract_zh: "",
      action: "建议先读摘要",
      reason: "来自候选命中预览",
      reason_zh: "来自候选命中预览",
    }));
  }, [priorityItems, strictPreview]);

  const filtered = rows.filter((item) => {
    const p = String(item.priority || "").toUpperCase();
    const verdict = verdictKey(item);
    if (filter === "all") return true;
    if (filter === "A") return p === "A";
    if (filter === "include") return verdict === "include_candidate";
    if (filter === "exclude") return verdict === "exclude";
    return true;
  });

  const toggleExpand = (k: string) => {
    setExpanded((prev) => ({ ...prev, [k]: !prev[k] }));
  };

  if (!visible) return null;

  return (
    <motion.div
      initial={{ opacity: 0, y: 16 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.6, delay: 0.4 }}
    >
      <div className="flex items-center gap-2 mb-4">
        <BookOpen className="w-4 h-4" style={{ color: "var(--mp-cyan)" }} />
        <span
          style={{
            fontSize: "12px",
            fontWeight: 500,
            color: "var(--muted-foreground)",
            letterSpacing: "0.06em",
            textTransform: "uppercase",
          }}
        >
          候选文献深读建议
        </span>
        <span className="flex-1 h-px" style={{ background: "var(--border)" }} />
        <span style={{ fontSize: "11px", color: "var(--muted-foreground)" }}>共 {rows.length} 篇</span>
      </div>

      <GlassCard className="overflow-hidden" delay={0.5}>
        <div
          className="flex items-center gap-2 p-3 border-b flex-wrap"
          style={{ borderColor: "var(--border)" }}
        >
          <Filter className="w-3.5 h-3.5" style={{ color: "var(--muted-foreground)" }} />
          <span style={{ fontSize: "12px", color: "var(--muted-foreground)" }}>筛选：</span>
          {(
            [
              { key: "all", label: "全部" },
              { key: "A", label: "仅看 A 级" },
              { key: "include", label: "仅看可能纳入" },
              { key: "exclude", label: "仅看排除项" },
            ] as { key: FilterType; label: string }[]
          ).map((f) => (
            <button
              key={f.key}
              onClick={() => setFilter(f.key)}
              className="px-2.5 py-1 rounded-md transition-all duration-200 cursor-pointer"
              style={{
                fontSize: "12px",
                fontWeight: filter === f.key ? 500 : 400,
                color: filter === f.key ? "var(--mp-cyan)" : "var(--muted-foreground)",
                background: filter === f.key ? "var(--mp-glass-glow)" : "transparent",
                border: filter === f.key ? "1px solid var(--mp-glass-border)" : "1px solid transparent",
              }}
            >
              {f.label}
            </button>
          ))}
          <span style={{ fontSize: "11px", color: "var(--muted-foreground)", marginLeft: "auto" }}>
            展开行可查看完整摘要与判定依据
          </span>
        </div>

        {filtered.length === 0 && (
          <div className="p-6 text-center" style={{ fontSize: "13px", color: "var(--muted-foreground)" }}>
            当前筛选条件下无文献。
          </div>
        )}

        <div className="p-3 space-y-2">
          {filtered.map((item, i) => {
            const k = makeRowKey(item, i);
            const open = Boolean(expanded[k]);
            const vKey = verdictKey(item);
            const vStyle = VERDICT_STYLE[vKey];
            const VIcon = vStyle.icon;

            return (
              <Fragment key={k}>
                <motion.div
                  initial={{ opacity: 0, y: 6 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: i * 0.02 }}
                  className="rounded-lg border p-3"
                  style={{
                    borderColor: "var(--border)",
                    background: "var(--secondary)",
                  }}
                >
                  <div className="flex items-start gap-2">
                    <button
                      onClick={() => toggleExpand(k)}
                      className="mt-0.5 w-6 h-6 rounded flex items-center justify-center cursor-pointer shrink-0"
                      style={{
                        border: "1px solid var(--border)",
                        color: "var(--muted-foreground)",
                        background: "var(--input-background)",
                      }}
                      title={open ? "收起详情" : "展开详情"}
                    >
                      {open ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}
                    </button>

                    <div className="flex-1 min-w-0">
                      <div className="flex flex-wrap items-center gap-2 mb-1.5">
                        <span
                          className="inline-flex items-center justify-center w-6 h-6 rounded shrink-0"
                          style={{
                            fontSize: "12px",
                            fontWeight: 700,
                            color: String(item.priority || "").toUpperCase() === "A" ? "var(--mp-green)" : "var(--mp-cyan)",
                            background: String(item.priority || "").toUpperCase() === "A" ? "rgba(0, 156, 106, 0.15)" : "rgba(0, 151, 178, 0.14)",
                          }}
                        >
                          {String(item.priority || "B").toUpperCase()}
                        </span>

                        <span
                          className="inline-flex items-center gap-1 px-2 py-0.5 rounded"
                          style={{ fontSize: "11px", color: vStyle.color, background: vStyle.bg }}
                        >
                          <VIcon className="w-3.5 h-3.5" />
                          {verdictLabel(item)}（置信度{confidenceZh(item.verdict_confidence)}）
                        </span>

                        <span
                          className="px-2 py-0.5 rounded"
                          style={{ fontSize: "11px", color: "var(--muted-foreground)", background: "var(--muted)" }}
                        >
                          {zhClassLabel(item.class_label)}
                        </span>
                      </div>

                      <div
                        style={{
                          fontSize: "15px",
                          color: "var(--foreground)",
                          lineHeight: 1.6,
                          fontWeight: 700,
                          wordBreak: "break-word",
                          overflowWrap: "anywhere",
                        }}
                      >
                        {normalizeZhTitle(item)}
                      </div>
                      <div
                        style={{
                          marginTop: "4px",
                          fontSize: "12px",
                          color: "var(--muted-foreground)",
                          lineHeight: 1.55,
                          wordBreak: "break-word",
                          overflowWrap: "anywhere",
                        }}
                      >
                        {item.title}
                      </div>

                      <div className="mt-2 grid grid-cols-1 md:grid-cols-3 gap-2">
                        <div
                          className="rounded-md px-2.5 py-2"
                          style={{ border: "1px solid var(--border)", background: "var(--input-background)" }}
                        >
                          <div style={{ fontSize: "10px", color: "var(--muted-foreground)" }}>中文速览</div>
                          <div
                            style={{
                              marginTop: "3px",
                              fontSize: "12px",
                              color: "var(--foreground)",
                              lineHeight: 1.6,
                              wordBreak: "break-word",
                              overflowWrap: "anywhere",
                            }}
                          >
                            {brief(normalizeZhAbstract(item), 100)}
                          </div>
                        </div>
                        <div
                          className="rounded-md px-2.5 py-2"
                          style={{ border: "1px solid var(--border)", background: "var(--input-background)" }}
                        >
                          <div style={{ fontSize: "10px", color: "var(--muted-foreground)" }}>年份 / 期刊</div>
                          <div
                            style={{
                              marginTop: "3px",
                              fontSize: "12px",
                              color: "var(--foreground)",
                              lineHeight: 1.6,
                              wordBreak: "break-word",
                              overflowWrap: "anywhere",
                            }}
                          >
                            {(item.year || "-") + " / " + (item.journal || "-")}
                          </div>
                        </div>
                        <div
                          className="rounded-md px-2.5 py-2"
                          style={{ border: "1px solid var(--border)", background: "var(--input-background)" }}
                        >
                          <div style={{ fontSize: "10px", color: "var(--muted-foreground)" }}>建议动作</div>
                          <div
                            style={{
                              marginTop: "3px",
                              fontSize: "12px",
                              color: "var(--foreground)",
                              lineHeight: 1.6,
                              wordBreak: "break-word",
                              overflowWrap: "anywhere",
                            }}
                          >
                            {item.action || "-"}
                          </div>
                        </div>
                      </div>

                      <div className="mt-2 flex items-center gap-3 flex-wrap">
                        {item.url && (
                          <a
                            href={item.url}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1 hover:opacity-80"
                            style={{ fontSize: "12px", color: "var(--mp-cyan)" }}
                          >
                            查看原文
                            <ExternalLink className="w-3 h-3" />
                          </a>
                        )}
                        <span
                          style={{
                            fontSize: "11px",
                            color: "var(--muted-foreground)",
                            wordBreak: "break-all",
                            overflowWrap: "anywhere",
                          }}
                        >
                          {item.pmid ? `PMID: ${item.pmid}` : ""}
                          {item.pmid && item.doi ? " ｜ " : ""}
                          {item.doi ? `DOI: ${item.doi}` : item.pmid ? "" : "PMID/DOI 暂无"}
                        </span>
                      </div>
                    </div>
                  </div>
                </motion.div>

                {open && (
                  <div
                    className="rounded-lg border px-3 py-2.5 overflow-hidden"
                    style={{ borderColor: "var(--border)", background: "var(--input-background)" }}
                  >
                    <div className="mb-2">
                      <div className="flex items-center gap-1.5 mb-1">
                        <Languages className="w-3.5 h-3.5" style={{ color: "var(--muted-foreground)" }} />
                        <span style={{ fontSize: "11px", color: "var(--muted-foreground)" }}>中文摘要</span>
                      </div>
                      <div
                        style={{
                          fontSize: "13px",
                          color: "var(--foreground)",
                          lineHeight: 1.75,
                          wordBreak: "break-word",
                          overflowWrap: "anywhere",
                        }}
                      >
                        {normalizeZhAbstract(item)}
                      </div>
                    </div>

                    <div className="mb-2">
                      <div style={{ fontSize: "11px", color: "var(--muted-foreground)", marginBottom: "4px" }}>
                        原文摘要
                      </div>
                      <div
                        style={{
                          fontSize: "13px",
                          color: "var(--foreground)",
                          lineHeight: 1.75,
                          wordBreak: "break-word",
                          overflowWrap: "anywhere",
                        }}
                      >
                        {item.abstract ? item.abstract : "未抓到摘要"}
                      </div>
                    </div>

                    <div>
                      <div style={{ fontSize: "11px", color: "var(--muted-foreground)", marginBottom: "4px" }}>
                        判定依据
                      </div>
                      <div
                        style={{
                          fontSize: "12px",
                          color: "var(--foreground)",
                          lineHeight: 1.7,
                          wordBreak: "break-word",
                          overflowWrap: "anywhere",
                        }}
                      >
                        {item.reason_zh || item.reason || "暂无额外依据"}
                      </div>
                    </div>
                  </div>
                )}
              </Fragment>
            );
          })}
        </div>
      </GlassCard>
    </motion.div>
  );
}
