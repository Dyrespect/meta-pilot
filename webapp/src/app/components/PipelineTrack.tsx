import { motion } from "motion/react";
import { StatusDot, getStatusLabel, getStatusColor } from "./StatusDot";
import type { StageStatus } from "./StatusDot";
import {
  Search,
  Filter,
  ShieldCheck,
  Layers,
  FileText,
  FileOutput,
  ScanLine,
} from "lucide-react";
import type { ReactNode } from "react";

export interface PipelineStage {
  id: string;
  name: string;
  description: string;
  status: StageStatus;
  detail?: string;
}

interface PipelineTrackProps {
  stages: PipelineStage[];
  isVisible: boolean;
}

const stageIcons: Record<string, ReactNode> = {
  parse: <ScanLine className="w-3.5 h-3.5" />,
  broad_search: <Search className="w-3.5 h-3.5" />,
  narrow_search: <Filter className="w-3.5 h-3.5" />,
  denoise: <ShieldCheck className="w-3.5 h-3.5" />,
  meta_overlap: <Layers className="w-3.5 h-3.5" />,
  abstract_extract: <FileText className="w-3.5 h-3.5" />,
  report_gen: <FileOutput className="w-3.5 h-3.5" />,
};

export function PipelineTrack({ stages, isVisible }: PipelineTrackProps) {
  if (!isVisible) return null;

  const activeCount = stages.filter((s) => s.status === "completed" || s.status === "running").length;
  const activeProgressPercent =
    stages.length > 1
      ? Math.max(0, Math.min(100, ((activeCount - 0.5) / (stages.length - 1)) * 100))
      : 0;
  const hasRunning = stages.some((s) => s.status === "running");

  return (
    <motion.div
      className="w-full"
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      transition={{ duration: 0.6 }}
    >
      <div className="flex items-center gap-2 mb-4">
        <span style={{ fontSize: "12px", fontWeight: 500, color: "var(--muted-foreground)", letterSpacing: "0.06em", textTransform: "uppercase" }}>
          流程可视化
        </span>
        <span className="flex-1 h-px" style={{ background: "var(--border)" }} />
        <span style={{ fontSize: "11px", color: "var(--muted-foreground)", opacity: 0.8 }}>
          淡色实时
        </span>
      </div>

      {/* Desktop: Horizontal Track */}
      <div className="hidden md:block">
        <div className="relative flex items-start justify-between gap-1">
          {/* Connector Line */}
          <div
            className="absolute top-[19px] left-[24px] right-[24px] h-px"
            style={{ background: "var(--border)" }}
          />
          {/* Animated progress line */}
          <motion.div
            className="absolute top-[19px] left-[24px] h-px"
            style={{ background: "linear-gradient(90deg, var(--mp-cyan), var(--mp-green))" }}
            initial={{ width: 0 }}
            animate={{
              width: `${activeProgressPercent}%`,
            }}
            transition={{ duration: 0.8, ease: "easeOut" }}
          />
          {hasRunning && activeProgressPercent > 4 && (
            <div
              className="absolute top-[15px] left-[24px] h-[8px] pointer-events-none"
              style={{ width: `${activeProgressPercent}%` }}
            >
              <motion.div
                className="absolute top-0 w-2 h-2 rounded-full"
                style={{
                  background: "var(--mp-green)",
                  boxShadow: "0 0 10px var(--mp-green)",
                }}
                animate={{ left: ["0%", "100%"], opacity: [0.35, 1, 0.35] }}
                transition={{ duration: 1.2, repeat: Infinity, ease: "linear" }}
              />
            </div>
          )}

          {stages.map((stage, i) => (
            <motion.div
              key={stage.id}
              className="relative flex flex-col items-center flex-1 min-w-0"
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: i * 0.08, duration: 0.4 }}
            >
              {/* Stage Dot */}
              <div className="relative z-10 mb-2">
                <StatusDot status={stage.status} size={12} />
              </div>

              {/* Stage Icon + Name */}
              <div
                className="flex flex-col items-center gap-1 px-1 py-1.5 rounded-lg w-full"
                style={{
                  background:
                    stage.status === "running"
                      ? "var(--mp-glass-glow)"
                      : "transparent",
                }}
              >
                <div
                  style={{
                    color:
                      stage.status === "running"
                        ? "var(--mp-green)"
                        : stage.status === "completed"
                          ? "var(--mp-cyan)"
                          : stage.status === "failed"
                            ? "var(--mp-orange)"
                            : "var(--muted-foreground)",
                  }}
                >
                  {stageIcons[stage.id] || <ScanLine className="w-3.5 h-3.5" />}
                </div>
                <span
                  className="text-center truncate w-full"
                  style={{
                    fontSize: "11px",
                    fontWeight: 500,
                    color:
                      stage.status === "pending" ? "var(--muted-foreground)" : "var(--foreground)",
                  }}
                >
                  {stage.name}
                </span>
                <span
                  className="text-center w-full"
                  style={{
                    fontSize: "10px",
                    color: getStatusColor(stage.status),
                    opacity: stage.status === "pending" ? 0.5 : 0.8,
                  }}
                >
                  {getStatusLabel(stage.status)}
                </span>
              </div>

              {/* Detail text */}
              {stage.detail && stage.status !== "pending" && (
                <motion.span
                  className="text-center mt-1 px-1"
                  style={{
                    fontSize: "10px",
                    color: "var(--muted-foreground)",
                    lineHeight: 1.3,
                  }}
                  initial={{ opacity: 0 }}
                  animate={{ opacity: 1 }}
                  transition={{ delay: 0.3 }}
                >
                  {stage.detail}
                </motion.span>
              )}
            </motion.div>
          ))}
        </div>
      </div>

      {/* Mobile: Vertical Timeline */}
      <div className="md:hidden">
        <div className="relative pl-6">
          {/* Vertical Line */}
          <div
            className="absolute left-[11px] top-0 bottom-0 w-px"
            style={{ background: "var(--border)" }}
          />
          <motion.div
            className="absolute left-[11px] top-0 w-px"
            style={{ background: "linear-gradient(180deg, var(--mp-cyan), var(--mp-green))" }}
            initial={{ height: 0 }}
            animate={{ height: `${activeProgressPercent}%` }}
            transition={{ duration: 0.8, ease: "easeOut" }}
          />
          {hasRunning && activeProgressPercent > 4 && (
            <motion.div
              className="absolute left-[8px] w-2 h-2 rounded-full"
              style={{
                background: "var(--mp-green)",
                boxShadow: "0 0 10px var(--mp-green)",
              }}
              animate={{ top: ["0%", `${activeProgressPercent}%`], opacity: [0.35, 1, 0.35] }}
              transition={{ duration: 1.2, repeat: Infinity, ease: "linear" }}
            />
          )}
          {stages.map((stage, i) => (
            <motion.div
              key={stage.id}
              className="relative flex items-start gap-3 pb-4"
              initial={{ opacity: 0, x: -8 }}
              animate={{ opacity: 1, x: 0 }}
              transition={{ delay: i * 0.06, duration: 0.4 }}
            >
              <div className="absolute left-[-19px] top-[2px] z-10">
                <StatusDot status={stage.status} size={10} />
              </div>
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2">
                  <span
                    style={{
                      color:
                        stage.status === "running"
                          ? "var(--mp-green)"
                          : stage.status === "completed"
                            ? "var(--mp-cyan)"
                            : stage.status === "failed"
                              ? "var(--mp-orange)"
                              : "var(--muted-foreground)",
                    }}
                  >
                    {stageIcons[stage.id] || <ScanLine className="w-3.5 h-3.5" />}
                  </span>
                  <span
                    style={{
                      fontSize: "13px",
                      fontWeight: 500,
                      color: stage.status === "pending" ? "var(--muted-foreground)" : "var(--foreground)",
                    }}
                  >
                    {stage.name}
                  </span>
                  <span
                    className="px-1.5 py-0.5 rounded"
                    style={{
                      fontSize: "10px",
                      background:
                        stage.status === "running"
                          ? "var(--mp-glass-glow)"
                          : "var(--muted)",
                      color: getStatusColor(stage.status),
                    }}
                  >
                    {getStatusLabel(stage.status)}
                  </span>
                </div>
                {stage.detail && stage.status !== "pending" && (
                  <span
                    className="block mt-1"
                    style={{ fontSize: "11px", color: "var(--muted-foreground)" }}
                  >
                    {stage.detail}
                  </span>
                )}
              </div>
            </motion.div>
          ))}
        </div>
      </div>
    </motion.div>
  );
}
