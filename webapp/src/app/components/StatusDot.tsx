import { motion } from "motion/react";

export type StageStatus = "pending" | "running" | "completed" | "failed";

interface StatusDotProps {
  status: StageStatus;
  size?: number;
}

const statusConfig: Record<
  StageStatus,
  { color: string; label: string; pulse: boolean }
> = {
  pending: { color: "var(--muted-foreground)", label: "待开始", pulse: false },
  running: { color: "var(--mp-green)", label: "进行中", pulse: true },
  completed: { color: "var(--mp-cyan)", label: "完成", pulse: false },
  failed: { color: "var(--mp-orange)", label: "失败", pulse: false },
};

export function StatusDot({ status, size = 10 }: StatusDotProps) {
  const config = statusConfig[status];

  return (
    <span className="relative inline-flex items-center justify-center" style={{ width: size + 8, height: size + 8 }}>
      {config.pulse && (
        <motion.span
          className="absolute rounded-full"
          style={{
            width: size + 6,
            height: size + 6,
            backgroundColor: config.color,
          }}
          animate={{ opacity: [0.4, 0.1, 0.4], scale: [1, 1.6, 1] }}
          transition={{ duration: 2, repeat: Infinity, ease: "easeInOut" }}
        />
      )}
      <span
        className="relative rounded-full"
        style={{
          width: size,
          height: size,
          backgroundColor: config.color,
          boxShadow: status !== "pending" ? `0 0 8px ${config.color}` : "none",
        }}
      />
    </span>
  );
}

export function getStatusLabel(status: StageStatus): string {
  return statusConfig[status].label;
}

export function getStatusColor(status: StageStatus): string {
  return statusConfig[status].color;
}
