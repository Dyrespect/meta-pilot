import { motion } from "motion/react";
import type { ReactNode } from "react";

interface GlassCardProps {
  children: ReactNode;
  className?: string;
  glowColor?: string;
  animate?: boolean;
  delay?: number;
}

export function GlassCard({
  children,
  className = "",
  glowColor = "var(--mp-glass-glow)",
  animate = true,
  delay = 0,
}: GlassCardProps) {
  const content = (
    <div
      className={`relative rounded-xl border backdrop-blur-xl ${className}`}
      style={{
        background: "var(--mp-glass)",
        borderColor: "var(--mp-glass-border)",
        boxShadow: `0 0 24px ${glowColor}, inset 0 1px 0 var(--mp-glass-border)`,
      }}
    >
      {children}
    </div>
  );

  if (!animate) return content;

  return (
    <motion.div
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.5, delay, ease: [0.22, 1, 0.36, 1] }}
    >
      {content}
    </motion.div>
  );
}
