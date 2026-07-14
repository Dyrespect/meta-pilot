import { CheckCircle, AlertTriangle, XCircle } from "lucide-react";

export type ConclusionType = "go" | "revise-go" | "no-go" | null;

interface ConclusionBadgeProps {
  conclusion: ConclusionType;
  size?: "sm" | "md";
}

const config: Record<
  Exclude<ConclusionType, null>,
  {
    label: string;
    color: string;
    bg: string;
    border: string;
    icon: typeof CheckCircle;
  }
> = {
  go: {
    label: "Go",
    color: "var(--mp-green)",
    bg: "var(--mp-glass-glow)",
    border: "var(--border)",
    icon: CheckCircle,
  },
  "revise-go": {
    label: "Revise-Go",
    color: "var(--mp-orange)",
    bg: "var(--mp-glass-glow)",
    border: "var(--border)",
    icon: AlertTriangle,
  },
  "no-go": {
    label: "No-Go",
    color: "var(--destructive)",
    bg: "var(--destructive-muted)",
    border: "var(--destructive-border)",
    icon: XCircle,
  },
};

export function ConclusionBadge({ conclusion, size = "sm" }: ConclusionBadgeProps) {
  if (!conclusion) return null;

  const c = config[conclusion];
  const Icon = c.icon;
  const isSm = size === "sm";

  return (
    <span
      className="inline-flex items-center gap-1 rounded-full"
      style={{
        padding: isSm ? "1px 6px" : "2px 10px",
        fontSize: isSm ? "10px" : "12px",
        fontWeight: 600,
        color: c.color,
        background: c.bg,
        border: `1px solid ${c.border}`,
      }}
    >
      <Icon style={{ width: isSm ? 10 : 13, height: isSm ? 10 : 13 }} />
      {c.label}
    </span>
  );
}
