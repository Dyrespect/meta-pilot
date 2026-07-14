import { motion, AnimatePresence } from "motion/react";
import {
  FileText,
  Image as ImageIcon,
  X,
  Loader2,
  CheckCircle,
  AlertCircle,
  Sparkles,
  FileSpreadsheet,
  File,
} from "lucide-react";

export interface Attachment {
  id: string;
  name: string;
  fileType: string;
  status: "uploading" | "uploaded" | "processing" | "failed";
  isImage: boolean;
  recognitionReady?: boolean;
  summary?: string;
  error?: string;
  sizeLabel?: string;
}

interface AttachmentBarProps {
  attachments: Attachment[];
  onRemove?: (id: string) => void;
  fileUploadEnabled: boolean;
  imageUnderstandingEnabled: boolean;
}

function getFileIcon(fileType: string, isImage: boolean) {
  if (isImage) return <ImageIcon className="w-3.5 h-3.5" />;
  if (fileType === "pdf" || fileType === "docx" || fileType === "txt")
    return <FileText className="w-3.5 h-3.5" />;
  if (fileType === "csv" || fileType === "xlsx")
    return <FileSpreadsheet className="w-3.5 h-3.5" />;
  return <File className="w-3.5 h-3.5" />;
}

function getStatusIndicator(attachment: Attachment) {
  switch (attachment.status) {
    case "uploading":
      return <Loader2 className="w-3 h-3 animate-spin" style={{ color: "var(--mp-cyan)" }} />;
    case "processing":
      return <Loader2 className="w-3 h-3 animate-spin" style={{ color: "var(--mp-green)" }} />;
    case "uploaded":
      return <CheckCircle className="w-3 h-3" style={{ color: "var(--mp-green)" }} />;
    case "failed":
      return <AlertCircle className="w-3 h-3" style={{ color: "var(--destructive)" }} />;
  }
}

function getStatusText(attachment: Attachment) {
  switch (attachment.status) {
    case "uploading":
      return "上传中";
    case "processing":
      return "处理中";
    case "uploaded":
      return "已上传";
    case "failed":
      return "失败";
  }
}

export function AttachmentBar({
  attachments,
  onRemove,
  fileUploadEnabled,
  imageUnderstandingEnabled,
}: AttachmentBarProps) {
  if (attachments.length === 0) return null;

  return (
    <div className="mt-2">
      <div className="flex items-center gap-1.5 mb-1.5">
        <span style={{ fontSize: "11px", color: "var(--muted-foreground)", fontWeight: 500 }}>
          研究附件
        </span>
        <span style={{ fontSize: "10px", color: "var(--muted-foreground)", opacity: 0.7 }}>
          ({attachments.length})
        </span>
      </div>
      <div className="flex flex-wrap gap-2">
        <AnimatePresence>
          {attachments.map((att) => {
            const isDisabledImage =
              att.isImage && !imageUnderstandingEnabled;
            const isDisabledFile = !att.isImage && !fileUploadEnabled;
            const isDisabled = isDisabledImage || isDisabledFile;

            return (
              <motion.div
                key={att.id}
                initial={{ opacity: 0, scale: 0.9 }}
                animate={{ opacity: isDisabled ? 0.5 : 1, scale: 1 }}
                exit={{ opacity: 0, scale: 0.9 }}
                transition={{ duration: 0.2 }}
                className="flex items-center gap-2 px-2.5 py-1.5 rounded-lg"
                style={{
                  background:
                    att.status === "failed"
                      ? "var(--destructive-muted)"
                      : "var(--secondary)",
                  border:
                    att.status === "failed"
                      ? "1px solid var(--destructive-border)"
                      : "1px solid var(--border)",
                }}
              >
                <span
                  style={{
                    color:
                      att.status === "failed"
                        ? "var(--destructive)"
                        : att.isImage
                          ? "var(--mp-green)"
                          : "var(--mp-cyan)",
                  }}
                >
                  {getFileIcon(att.fileType, att.isImage)}
                </span>
                <span
                  className="max-w-[120px] truncate"
                  style={{
                    fontSize: "12px",
                    color: "var(--foreground)",
                  }}
                >
                  {att.name}
                </span>
                <span className="flex items-center gap-1">
                  {getStatusIndicator(att)}
                  <span style={{ fontSize: "10px", color: "var(--muted-foreground)" }}>
                    {getStatusText(att)}
                  </span>
                </span>
                {att.isImage && att.recognitionReady && imageUnderstandingEnabled && (
                  <span
                    className="flex items-center gap-0.5 px-1.5 py-0.5 rounded"
                    style={{
                      fontSize: "10px",
                      color: "var(--mp-green)",
                      background: "var(--mp-glass-glow)",
                    }}
                  >
                    <Sparkles className="w-2.5 h-2.5" />
                    识别可用
                  </span>
                )}
                {isDisabled && (
                  <span
                    style={{ fontSize: "10px", color: "var(--mp-orange)" }}
                  >
                    已关闭
                  </span>
                )}
                {onRemove && (
                  <button
                    onClick={() => onRemove(att.id)}
                    className="cursor-pointer hover:opacity-80 transition-opacity"
                    style={{ color: "var(--muted-foreground)", opacity: 0.8 }}
                  >
                    <X className="w-3 h-3" />
                  </button>
                )}
              </motion.div>
            );
          })}
        </AnimatePresence>
      </div>
    </div>
  );
}
