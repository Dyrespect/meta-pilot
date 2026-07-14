import { useState } from "react";
import { motion, AnimatePresence } from "motion/react";
import { ConclusionBadge } from "./ConclusionBadge";
import type { ConclusionType } from "./ConclusionBadge";
import {
  Plus,
  Search,
  Cpu,
  X,
  MessageSquare,
  PanelLeftClose,
  Trash2,
} from "lucide-react";

type AnalysisMode = "lite" | "standard" | "deep";

export interface SessionItem {
  id: string;
  title: string;
  lastTime: string;
  conclusion: ConclusionType;
  mode: AnalysisMode;
  messageCount: number;
}

interface SessionSidebarProps {
  sessions: SessionItem[];
  activeSessionId: string | null;
  onSelectSession: (id: string) => void;
  onNewSession: () => void;
  onDeleteSession: (id: string) => void;
  isOpen: boolean;
  onClose: () => void;
}

export function SessionSidebar({
  sessions,
  activeSessionId,
  onSelectSession,
  onNewSession,
  onDeleteSession,
  isOpen,
  onClose,
}: SessionSidebarProps) {
  const [searchQuery, setSearchQuery] = useState("");

  const filteredSessions = sessions.filter((s) =>
    s.title.toLowerCase().includes(searchQuery.toLowerCase())
  );

  const sidebarContent = (
    <div className="h-full flex flex-col">
      {/* Header / Brand */}
      <div
        className="px-4 pt-4 pb-3 border-b"
        style={{ borderColor: "var(--border)" }}
      >
        <div className="flex items-center justify-between mb-3">
          <div className="flex items-center gap-2">
            <div
              className="w-7 h-7 rounded-lg flex items-center justify-center shrink-0"
              style={{
                background: "linear-gradient(135deg, var(--mp-cyan) 0%, var(--mp-green) 100%)",
                boxShadow: "0 0 12px var(--ring)",
              }}
            >
              <Cpu className="w-4 h-4 text-background" />
            </div>
            <div>
              <span
                style={{
                  fontSize: "14px",
                  fontWeight: 600,
                  background: "linear-gradient(135deg, var(--mp-cyan), var(--mp-green))",
                  WebkitBackgroundClip: "text",
                  WebkitTextFillColor: "transparent",
                }}
              >
                镜谱 MetaPilot
              </span>
              <span
                className="block"
                style={{ fontSize: "10px", color: "var(--muted-foreground)", marginTop: "-2px" }}
              >
                Meta 选题可行性引擎
              </span>
            </div>
          </div>
          {/* Close button (mobile only) */}
          <button
            onClick={onClose}
            className="md:hidden w-7 h-7 rounded-lg flex items-center justify-center cursor-pointer"
            style={{
              background: "var(--secondary)",
              color: "var(--muted-foreground)",
            }}
          >
            <X className="w-4 h-4" />
          </button>
          {/* Collapse button (desktop only) */}
          <button
            onClick={onClose}
            className="hidden md:flex w-7 h-7 rounded-lg items-center justify-center cursor-pointer transition-colors duration-200"
            style={{
              background: "var(--secondary)",
              color: "var(--muted-foreground)",
            }}
            title="收起会话栏"
          >
            <PanelLeftClose className="w-3.5 h-3.5" />
          </button>
        </div>

        {/* Search + New */}
        <div className="flex items-center gap-2">
          <div
            className="flex-1 min-w-0 flex items-center gap-2 px-2.5 py-1.5 rounded-lg"
            style={{
              background: "var(--input-background)",
              border: "1px solid var(--border)",
            }}
          >
            <Search className="w-3.5 h-3.5 shrink-0" style={{ color: "var(--muted-foreground)" }} />
            <input
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="搜索会话标题"
              className="flex-1 min-w-0 bg-transparent border-none outline-none placeholder:text-muted-foreground"
              style={{ fontSize: "12px", color: "var(--foreground)" }}
            />
          </div>
          <button
            onClick={onNewSession}
            className="shrink-0 h-8 px-2.5 rounded-lg flex items-center gap-1 transition-all duration-200 cursor-pointer"
            style={{
              fontSize: "12px",
              fontWeight: 500,
              color: "var(--mp-cyan)",
              background: "var(--mp-glass-glow)",
              border: "1px solid var(--border)",
            }}
            onMouseEnter={(e) => {
              e.currentTarget.style.background = "var(--mp-glass-border)";
              e.currentTarget.style.boxShadow = "0 0 12px var(--mp-glass-border)";
            }}
            onMouseLeave={(e) => {
              e.currentTarget.style.background = "var(--mp-glass-glow)";
              e.currentTarget.style.boxShadow = "none";
            }}
          >
            <Plus className="w-3.5 h-3.5" />
            <span className="hidden sm:inline">新建</span>
          </button>
        </div>
      </div>

      {/* Session Title */}
      <div className="px-4 py-2">
        <span
          style={{
            fontSize: "11px",
            fontWeight: 600,
            color: "var(--muted-foreground)",
            letterSpacing: "0.08em",
            textTransform: "uppercase",
          }}
        >
          选题会话
        </span>
      </div>

      {/* Session List */}
      <div
        className="flex-1 overflow-y-auto px-2 pb-3 space-y-1"
        style={{ scrollbarWidth: "none" }}
      >
        {filteredSessions.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-12 px-4">
            <MessageSquare
              className="w-8 h-8 mb-3"
              style={{ color: "var(--muted-foreground)", opacity: 0.5 }}
            />
            <span
              className="text-center"
              style={{ fontSize: "12px", color: "var(--muted-foreground)" }}
            >
              {searchQuery ? "未找到匹配的会话" : "暂无会话，点击上方新建"}
            </span>
          </div>
        ) : (
          filteredSessions.map((session) => {
            const isActive = session.id === activeSessionId;
            return (
              <div key={session.id} className="relative group">
                <button
                  onClick={() => onSelectSession(session.id)}
                  className="w-full text-left px-3 py-2.5 rounded-lg transition-all duration-200 cursor-pointer"
                  style={{
                    background: isActive
                      ? "var(--mp-glass-glow)"
                      : "transparent",
                    border: isActive
                      ? "1px solid var(--border)"
                      : "1px solid transparent",
                    boxShadow: isActive
                      ? "0 0 16px var(--mp-glass-glow), inset 0 0 12px var(--mp-glass-glow)"
                      : "none",
                  }}
                  onMouseEnter={(e) => {
                    if (!isActive) {
                      e.currentTarget.style.background = "var(--secondary)";
                      e.currentTarget.style.border = "1px solid var(--border)";
                    }
                  }}
                  onMouseLeave={(e) => {
                    if (!isActive) {
                      e.currentTarget.style.background = "transparent";
                      e.currentTarget.style.border = "1px solid transparent";
                    }
                  }}
                >
                  {/* Title */}
                  <div
                    className="truncate pr-8"
                    style={{
                      fontSize: "13px",
                      fontWeight: isActive ? 500 : 400,
                      color: isActive ? "var(--foreground)" : "var(--muted-foreground)",
                      lineHeight: 1.4,
                    }}
                  >
                    {session.title}
                  </div>

                  {/* Meta line */}
                  <div className="flex items-center gap-2 mt-1.5 flex-wrap">
                    {/* Conclusion badge */}
                    <ConclusionBadge conclusion={session.conclusion} size="sm" />

                    {/* Mode tag */}
                    <span
                      className="px-1.5 py-0.5 rounded"
                      style={{
                        fontSize: "10px",
                        color: "var(--muted-foreground)",
                        background: "var(--muted)",
                      }}
                    >
                      {session.mode.charAt(0).toUpperCase() + session.mode.slice(1)}
                    </span>

                    {/* Time */}
                    <span style={{ fontSize: "10px", color: "var(--muted-foreground)", opacity: 0.8 }}>
                      {session.lastTime}
                    </span>
                  </div>
                </button>
                <button
                  onClick={(e) => {
                    e.stopPropagation();
                    onDeleteSession(session.id);
                  }}
                  className="absolute top-2 right-2 w-6 h-6 rounded-md flex items-center justify-center cursor-pointer opacity-0 group-hover:opacity-100 transition-opacity duration-150"
                  style={{
                    background: "var(--destructive-muted)",
                    border: "1px solid var(--destructive-border)",
                    color: "var(--destructive)",
                  }}
                  title="删除会话"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            );
          })
        )}
      </div>
    </div>
  );

  return (
    <>
      {/* Desktop sidebar */}
      <AnimatePresence>
        {isOpen && (
          <motion.aside
            className="hidden md:flex flex-col h-full shrink-0"
            style={{
              width: "280px",
              background: "var(--sidebar)",
              borderRight: "1px solid var(--border)",
            }}
            initial={{ width: 0, opacity: 0 }}
            animate={{ width: 280, opacity: 1 }}
            exit={{ width: 0, opacity: 0 }}
            transition={{ duration: 0.25, ease: [0.22, 1, 0.36, 1] }}
          >
            {sidebarContent}
          </motion.aside>
        )}
      </AnimatePresence>

      {/* Mobile overlay */}
      <AnimatePresence>
        {isOpen && (
          <>
            <motion.div
              className="md:hidden fixed inset-0 z-40"
              style={{ background: "var(--background-overlay)", backdropFilter: "blur(4px)" }}
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              onClick={onClose}
            />
            <motion.aside
              className="md:hidden fixed top-0 left-0 bottom-0 z-50 w-[300px] flex flex-col bg-background"
              style={{
                borderRight: "1px solid var(--border)",
                boxShadow: "20px 0 60px var(--mp-glass-glow)",
              }}
              initial={{ x: "-100%" }}
              animate={{ x: 0 }}
              exit={{ x: "-100%" }}
              transition={{ type: "spring", damping: 30, stiffness: 300 }}
            >
              {sidebarContent}
            </motion.aside>
          </>
        )}
      </AnimatePresence>
    </>
  );
}
