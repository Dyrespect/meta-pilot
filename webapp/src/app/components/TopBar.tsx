import { useState } from "react";
import { motion } from "motion/react";
import { Settings2, Activity, Play, CheckCircle2, AlertCircle, PanelLeft, Pencil, Check } from "lucide-react";

type AnalysisMode = "lite" | "standard" | "deep";

interface TopBarProps {
  mode: AnalysisMode;
  onModeChange: (mode: AnalysisMode) => void;
  isRunning: boolean;
  sessionTitle: string;
  onSessionTitleChange: (title: string) => void;
  onToggleDrawer: () => void;
  onToggleSidebar: () => void;
  sidebarOpen: boolean;
}

const modeConfig: Record<
  AnalysisMode,
  { label: string; time: string }
> = {
  lite: { label: "Lite", time: "1-2m" },
  standard: { label: "Standard", time: "3-6m" },
  deep: { label: "Deep", time: "8-15m" },
};

export function TopBar({
  mode,
  onModeChange,
  isRunning,
  sessionTitle,
  onSessionTitleChange,
  onToggleDrawer,
  onToggleSidebar,
  sidebarOpen,
}: TopBarProps) {
  const [isEditing, setIsEditing] = useState(false);
  const [editValue, setEditValue] = useState(sessionTitle);

  const handleStartEdit = () => {
    setEditValue(sessionTitle);
    setIsEditing(true);
  };

  const handleSaveEdit = () => {
    if (editValue.trim()) {
      onSessionTitleChange(editValue.trim());
    }
    setIsEditing(false);
  };

  return (
    <motion.header
      className="h-12 flex items-center justify-between px-3 md:px-4 shrink-0"
      style={{
        background: "var(--card)",
        backdropFilter: "blur(16px)",
        WebkitBackdropFilter: "blur(16px)",
        borderBottom: "1px solid var(--border)",
      }}
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      transition={{ duration: 0.4 }}
    >
      {/* Left: sidebar toggle + session title */}
      <div className="flex items-center gap-2 min-w-0 flex-1">
        {!sidebarOpen && (
          <button
            onClick={onToggleSidebar}
            className="shrink-0 w-8 h-8 rounded-lg flex items-center justify-center transition-colors duration-200 cursor-pointer hover:bg-muted"
            style={{
              color: "var(--muted-foreground)",
            }}
            title="打开会话栏"
          >
            <PanelLeft className="w-4 h-4" />
          </button>
        )}

        {/* Editable title */}
        <div className="flex items-center gap-1.5 min-w-0">
          {isEditing ? (
            <div className="flex items-center gap-1.5">
              <input
                value={editValue}
                onChange={(e) => setEditValue(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter") handleSaveEdit();
                  if (e.key === "Escape") setIsEditing(false);
                }}
                onBlur={handleSaveEdit}
                autoFocus
                className="bg-transparent border-none outline-none"
                style={{
                  fontSize: "14px",
                  fontWeight: 500,
                  color: "var(--foreground)",
                  borderBottom: "1px solid var(--mp-cyan)",
                  width: "200px",
                }}
              />
              <button
                onClick={handleSaveEdit}
                className="cursor-pointer"
                style={{ color: "var(--mp-green)" }}
              >
                <Check className="w-3.5 h-3.5" />
              </button>
            </div>
          ) : (
            <div className="flex items-center gap-1.5 min-w-0 group">
              <span
                className="truncate"
                style={{
                  fontSize: "14px",
                  fontWeight: 500,
                  color: "var(--foreground)",
                  maxWidth: "260px",
                }}
              >
                {sessionTitle}
              </span>
              <button
                onClick={handleStartEdit}
                className="shrink-0 cursor-pointer opacity-40 group-hover:opacity-100 transition-opacity"
                style={{ color: "var(--muted-foreground)" }}
              >
                <Pencil className="w-3 h-3" />
              </button>
            </div>
          )}
        </div>
      </div>

      {/* Center: Mode switcher */}
      <div className="hidden md:flex items-center gap-0.5">
        <div
          className="flex items-center rounded-lg p-0.5"
          style={{
            background: "var(--input-background)",
            border: "1px solid var(--border)",
          }}
        >
          {(["lite", "standard", "deep"] as AnalysisMode[]).map((m) => {
            const isActive = mode === m;
            const cfg = modeConfig[m];
            return (
              <button
                key={m}
                onClick={() => onModeChange(m)}
                className="relative flex items-center gap-1.5 px-3 py-1 rounded-md transition-all duration-200 cursor-pointer"
                style={{
                  fontSize: "12px",
                  fontWeight: isActive ? 500 : 400,
                  color: isActive ? "var(--mp-cyan)" : "var(--muted-foreground)",
                  background: isActive
                    ? "var(--mp-glass-glow)"
                    : "transparent",
                }}
              >
                {isActive && (
                  <motion.div
                    className="absolute inset-0 rounded-md"
                    style={{
                      background: "var(--mp-glass-border)",
                      border: "1px solid var(--border)",
                    }}
                    layoutId="mode-indicator"
                    transition={{ duration: 0.25 }}
                  />
                )}
                <span className="relative z-10">{cfg.label}</span>
                <span
                  className="relative z-10"
                  style={{
                    fontSize: "10px",
                    color: isActive ? "var(--mp-cyan)" : "var(--muted-foreground)",
                    opacity: isActive ? 1 : 0.7,
                  }}
                >
                  {cfg.time}
                </span>
              </button>
            );
          })}
        </div>

        {/* Running indicator */}
        {isRunning && (
          <motion.div
            className="flex items-center gap-1.5 px-2 py-1 rounded-lg ml-2"
            style={{
              background: "var(--mp-glass-glow)",
              border: "1px solid var(--border)",
            }}
            initial={{ opacity: 0, scale: 0.9 }}
            animate={{ opacity: 1, scale: 1 }}
          >
            <motion.span
              className="w-1.5 h-1.5 rounded-full"
              style={{ background: "var(--mp-green)" }}
              animate={{ opacity: [1, 0.3, 1] }}
              transition={{ duration: 1.5, repeat: Infinity }}
            />
            <span style={{ fontSize: "11px", color: "var(--mp-green)" }}>
              运行中
            </span>
          </motion.div>
        )}
      </div>

      {/* Right: Config button */}
      <div className="flex items-center gap-2">
        {/* Mobile mode badge */}
        <div
          className="md:hidden flex items-center gap-1 px-2 py-1 rounded-md"
          style={{
            background: "var(--mp-glass-glow)",
            border: "1px solid var(--border)",
          }}
        >
          <span style={{ fontSize: "11px", fontWeight: 500, color: "var(--mp-cyan)" }}>
            {modeConfig[mode].label}
          </span>
          {isRunning && (
            <motion.span
              className="w-1.5 h-1.5 rounded-full"
              style={{ background: "var(--mp-green)" }}
              animate={{ opacity: [1, 0.3, 1] }}
              transition={{ duration: 1.5, repeat: Infinity }}
            />
          )}
        </div>

        <button
          onClick={onToggleDrawer}
          className="shrink-0 w-8 h-8 rounded-lg flex items-center justify-center transition-all duration-200 cursor-pointer"
          style={{
            background: "var(--secondary)",
            color: "var(--muted-foreground)",
            border: "1px solid var(--border)",
          }}
          onMouseEnter={(e) => {
            e.currentTarget.style.borderColor = "var(--mp-cyan)";
            e.currentTarget.style.color = "var(--mp-cyan)";
          }}
          onMouseLeave={(e) => {
            e.currentTarget.style.borderColor = "var(--border)";
            e.currentTarget.style.color = "var(--muted-foreground)";
          }}
          title="打开配置面板"
        >
          <Settings2 className="w-4 h-4" />
        </button>
      </div>
    </motion.header>
  );
}
