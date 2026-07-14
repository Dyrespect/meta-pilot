import { useState, useRef } from "react";
import { motion } from "motion/react";
import {
  MessageSquare,
  Search,
  Paperclip,
  Loader2,
  ImageIcon,
} from "lucide-react";
import { AttachmentBar } from "./AttachmentBar";
import type { Attachment } from "./AttachmentBar";

interface InputAreaProps {
  onContinue: (text: string) => void;
  onReSearch: (text: string) => void;
  onUploadFiles: (files: File[]) => void | Promise<void>;
  onRemoveAttachment?: (attachmentId: string) => void;
  isRunning: boolean;
  fileUploadEnabled: boolean;
  imageUnderstandingEnabled: boolean;
  attachments: Attachment[];
  enableImageUnderstandingForUpload: boolean;
  onToggleImageUnderstandingForUpload: (value: boolean) => void;
  hasReportContext: boolean;
}

export function InputArea({
  onContinue,
  onReSearch,
  onUploadFiles,
  onRemoveAttachment,
  isRunning,
  fileUploadEnabled,
  imageUnderstandingEnabled,
  attachments,
  enableImageUnderstandingForUpload,
  onToggleImageUnderstandingForUpload,
  hasReportContext,
}: InputAreaProps) {
  const [text, setText] = useState("");
  const fileInputRef = useRef<HTMLInputElement>(null);

  const hasContent = text.trim().length > 0 || attachments.length > 0;

  const handleContinue = () => {
    if (hasContent && !isRunning) {
      onContinue(text.trim() || "(附件提交)");
      setText("");
    }
  };

  const handleReSearch = () => {
    if (hasContent && !isRunning) {
      onReSearch(text.trim() || "(附件提交)");
      setText("");
    }
  };

  const handleFileSelect = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files;
    if (!files) return;
    await onUploadFiles(Array.from(files));
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
  };

  const canUpload = fileUploadEnabled || imageUnderstandingEnabled;
  const isInitialSearch = !hasReportContext;

  return (
    <div className="w-full">
      <div
        className="relative rounded-xl transition-all duration-300"
        style={{
          background: "var(--mp-glass)",
          border: "1px solid var(--mp-glass-border)",
          boxShadow: "0 0 20px var(--mp-glass-glow)",
        }}
      >
        {/* Textarea */}
        <div className="flex items-end gap-2 p-2 pb-0">
          <textarea
            value={text}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                if (isInitialSearch) {
                  handleReSearch();
                } else {
                  handleContinue();
                }
              }
            }}
            placeholder="输入你的选题或补充条件（例如：限定小学人群，排除仅横断研究）"
            disabled={isRunning}
            rows={2}
            className="flex-1 bg-transparent border-none outline-none resize-none placeholder:text-muted-foreground"
            style={{
              fontSize: "14px",
              color: "var(--foreground)",
              lineHeight: 1.6,
              padding: "8px 12px",
            }}
          />
        </div>

        {/* Attachment bar inside */}
        <div className="px-3">
          <AttachmentBar
            attachments={attachments}
            onRemove={onRemoveAttachment}
            fileUploadEnabled={fileUploadEnabled}
            imageUnderstandingEnabled={imageUnderstandingEnabled}
          />
        </div>

        {/* Action row */}
        <div className="flex items-center justify-between p-2 pt-1.5">
          {/* Left: upload button */}
          <div className="flex items-center gap-2">
            <input
              ref={fileInputRef}
              type="file"
              multiple
              accept=".pdf,.docx,.csv,.xlsx,.txt,.png,.jpg,.jpeg,.webp"
              onChange={handleFileSelect}
              className="hidden"
            />
            <button
              onClick={() => canUpload && fileInputRef.current?.click()}
              className="flex items-center gap-1.5 px-2 py-1.5 rounded-lg transition-all duration-200 cursor-pointer"
              style={{
                fontSize: "12px",
                color: canUpload ? "var(--muted-foreground)" : "var(--muted)",
                background: "transparent",
              }}
              disabled={!canUpload}
              title={canUpload ? "上传附件" : "文件上传和图片理解均已关闭"}
            >
              <Paperclip className="w-3.5 h-3.5" />
              <span className="hidden sm:inline">附件</span>
            </button>
            <span style={{ fontSize: "10px", color: "var(--mp-orange)" }}>
              已关闭
            </span>
            <button
              onClick={() =>
                imageUnderstandingEnabled &&
                onToggleImageUnderstandingForUpload(!enableImageUnderstandingForUpload)
              }
              className="flex items-center gap-1 px-2 py-1 rounded-md transition-all duration-200 cursor-pointer"
              style={{
                fontSize: "11px",
                color: imageUnderstandingEnabled
                  ? enableImageUnderstandingForUpload
                    ? "var(--mp-green)"
                    : "var(--muted-foreground)"
                  : "var(--muted)",
                background: enableImageUnderstandingForUpload
                  ? "var(--mp-glass-glow)"
                  : "var(--input-background)",
                border: enableImageUnderstandingForUpload
                  ? "1px solid var(--border)"
                  : "1px solid transparent",
              }}
              disabled={!imageUnderstandingEnabled}
              title={imageUnderstandingEnabled ? "本次上传图片启用结构化理解" : "图片理解功能已关闭"}
            >
              <ImageIcon className="w-3 h-3" />
              图像理解
            </button>
          </div>

          {/* Right: action buttons */}
          <div className="flex items-center gap-2">
            {isRunning ? (
              <div
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg"
                style={{
                  fontSize: "12px",
                  color: "var(--muted-foreground)",
                  background: "var(--secondary)",
                }}
              >
                <Loader2 className="w-3.5 h-3.5 animate-spin" />
                运行中…
              </div>
            ) : (
              isInitialSearch ? (
                <motion.button
                  onClick={handleReSearch}
                  disabled={!hasContent}
                  title="首次执行完整检索并生成报告（回车同样触发）"
                  className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg transition-all duration-200 cursor-pointer disabled:cursor-not-allowed"
                  style={{
                    fontSize: "12px",
                    fontWeight: 500,
                    color: hasContent ? "var(--background)" : "var(--muted-foreground)",
                    background: hasContent
                      ? "linear-gradient(135deg, var(--mp-cyan), var(--mp-green))"
                      : "var(--secondary)",
                    border: "1px solid transparent",
                    boxShadow: hasContent
                      ? "0 0 16px var(--mp-glass-glow)"
                      : "none",
                  }}
                  whileHover={
                    hasContent
                      ? { y: -1, boxShadow: "0 0 24px var(--mp-glass-glow)" }
                      : {}
                  }
                  whileTap={hasContent ? { scale: 0.97 } : {}}
                >
                  <Search className="w-3.5 h-3.5" />
                  检索
                </motion.button>
              ) : (
                <>
                  {/* Continue Discussion */}
                  <motion.button
                    onClick={handleContinue}
                    disabled={!hasContent}
                    title="在当前结果基础上补充条件，快速迭代，不重跑整轮检索（回车默认）"
                    className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg transition-all duration-200 cursor-pointer disabled:cursor-not-allowed"
                    style={{
                      fontSize: "12px",
                      fontWeight: 500,
                      color: hasContent ? "var(--mp-cyan)" : "var(--muted-foreground)",
                      background: hasContent
                        ? "var(--mp-glass-glow)"
                        : "var(--secondary)",
                      border: hasContent
                        ? "1px solid var(--border)"
                        : "1px solid transparent",
                    }}
                    whileHover={
                      hasContent
                        ? { y: -1, boxShadow: "0 0 14px var(--mp-glass-glow)" }
                        : {}
                    }
                    whileTap={hasContent ? { scale: 0.97 } : {}}
                  >
                    <MessageSquare className="w-3.5 h-3.5" />
                    继续讨论
                  </motion.button>

                  {/* Re-search */}
                  <motion.button
                    onClick={handleReSearch}
                    disabled={!hasContent}
                    title="按当前输入重新执行完整检索与评估"
                    className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg transition-all duration-200 cursor-pointer disabled:cursor-not-allowed"
                    style={{
                      fontSize: "12px",
                      fontWeight: 500,
                      color: hasContent ? "var(--background)" : "var(--muted-foreground)",
                      background: hasContent
                        ? "linear-gradient(135deg, var(--mp-cyan), var(--mp-green))"
                        : "var(--secondary)",
                      border: "1px solid transparent",
                      boxShadow: hasContent
                        ? "0 0 16px var(--mp-glass-glow)"
                        : "none",
                    }}
                    whileHover={
                      hasContent
                        ? { y: -1, boxShadow: "0 0 24px var(--mp-glass-glow)" }
                        : {}
                    }
                    whileTap={hasContent ? { scale: 0.97 } : {}}
                  >
                    <Search className="w-3.5 h-3.5" />
                    再检索
                  </motion.button>
                </>
              )
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
