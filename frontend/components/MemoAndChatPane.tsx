"use client";

import React, { useState } from "react";
import {
  FileText,
  Loader2,
  MessageSquare,
  Send,
  Sparkles,
} from "lucide-react";
import { SafeMarkdown } from "./SafeMarkdown";

export interface ChatTurn {
  id: string;
  role: "user" | "assistant";
  content: string;
  timestamp: string;
  criticPassed?: boolean | null;
}

interface MemoAndChatPaneProps {
  ticker: string;
  threadId: string;
  memoMarkdown: string;
  isMemoStreaming?: boolean;
  activeChunkId: string | null;
  onCitationClick: (chunkId: string) => void;
  chatTurns: ChatTurn[];
  isChatStreaming: boolean;
  onSendChat: (query: string) => void;
}

const QUICK_PROMPTS = [
  "Kiểm tra chất lượng dòng tiền (OCF vs FCF) và đòn bẩy D/E năm 2025?",
  "Thuyết minh BCTC có rủi ro trọng yếu nào về tỷ giá hay CapEx không?",
  "Đánh giá vùng Entry, Stop-Loss và Mây Ichimoku hiện tại?",
];

export function MemoAndChatPane({
  ticker,
  threadId,
  memoMarkdown,
  isMemoStreaming = false,
  activeChunkId,
  onCitationClick,
  chatTurns,
  isChatStreaming,
  onSendChat,
}: MemoAndChatPaneProps) {
  const [subMode, setSubMode] = useState<"memo" | "chat">("memo");
  const [draftQuery, setDraftQuery] = useState("");

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = draftQuery.trim();
    if (!trimmed || isChatStreaming) return;
    onSendChat(trimmed);
    setDraftQuery("");
  };

  return (
    <div className="flex h-full min-h-[420px] flex-col rounded border border-borderSubtle bg-surface">
      {/* Sub-navigation Header */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-borderSubtle px-4 py-2.5">
        <div className="inline-flex rounded border border-borderSubtle bg-canvas p-0.5">
          <button
            type="button"
            onClick={() => setSubMode("memo")}
            className={`inline-flex items-center gap-1.5 rounded px-2.5 py-1 text-xs font-medium transition-colors ${
              subMode === "memo"
                ? "bg-elevated text-inkPrimary"
                : "text-inkMuted hover:text-inkPrimary"
            }`}
          >
            <FileText className="h-3.5 w-3.5 text-brand" aria-hidden="true" />
            <span>Báo cáo Thẩm định Memo</span>
          </button>
          <button
            type="button"
            onClick={() => setSubMode("chat")}
            className={`inline-flex items-center gap-1.5 rounded px-2.5 py-1 text-xs font-medium transition-colors ${
              subMode === "chat"
                ? "bg-elevated text-inkPrimary"
                : "text-inkMuted hover:text-inkPrimary"
            }`}
          >
            <MessageSquare
              className="h-3.5 w-3.5 text-brand"
              aria-hidden="true"
            />
            <span>Copilot Chat ({chatTurns.length})</span>
          </button>
        </div>

        <span
          className="font-mono text-[10px] text-inkMuted"
          title="PostgreSQL LangGraph Checkpointer Thread ID"
        >
          thread: {threadId.slice(0, 14)}…
        </span>
      </div>

      {/* Mode A: Institutional Memo */}
      {subMode === "memo" ? (
        <div className="flex-1 overflow-y-auto px-5 py-4">
          {isMemoStreaming ? (
            <div
              role="status"
              aria-busy="true"
              className="space-y-3 py-4"
            >
              <div className="flex items-center gap-2 text-xs font-medium text-brand">
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                <span>
                  LangGraph đang tổng hợp Báo cáo FA × TA và kiểm toán 2-Stage
                  Critic cho {ticker}…
                </span>
              </div>
              <div className="h-4 w-2/3 animate-pulse rounded bg-elevated" />
              <div className="h-24 w-full animate-pulse rounded bg-elevated/80" />
              <div className="h-20 w-5/6 animate-pulse rounded bg-elevated/60" />
            </div>
          ) : (
            <SafeMarkdown
              content={memoMarkdown}
              activeChunkId={activeChunkId}
              onCitationClick={onCitationClick}
            />
          )}
        </div>
      ) : (
        /* Mode B: Stateful Multi-Turn Copilot Chat */
        <div className="flex flex-1 flex-col">
          <div className="flex-1 space-y-3 overflow-y-auto p-4">
            {chatTurns.length === 0 ? (
              <div className="rounded border border-borderSubtle bg-canvas/60 p-4">
                <div className="flex items-center gap-1.5 text-xs font-semibold text-inkPrimary">
                  <Sparkles className="h-3.5 w-3.5 text-brand" aria-hidden="true" />
                  <span>Hỏi đáp chuyên sâu FA × TA cho {ticker}</span>
                </div>
                <p className="mt-1 text-[11px] text-inkMuted">
                  Mỗi câu hỏi đa lượt lưu trạng thái theo{" "}
                  <code className="text-brand">thread_id</code> trên LangGraph
                  Checkpointer và đi qua lớp kiểm toán 2-Stage Critic.
                </p>
                <div className="mt-3 flex flex-wrap gap-1.5">
                  {QUICK_PROMPTS.map((prompt) => (
                    <button
                      key={prompt}
                      type="button"
                      onClick={() => onSendChat(prompt)}
                      className="rounded border border-borderStrong bg-elevated/70 px-2.5 py-1.5 text-left text-[11px] text-inkSecondary transition-colors hover:border-brand/50 hover:text-inkPrimary"
                    >
                      {prompt}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              chatTurns.map((turn) => (
                <div
                  key={turn.id}
                  className={`rounded border p-3 ${
                    turn.role === "user"
                      ? "ml-6 border-brand/30 bg-brand/10"
                      : "mr-4 border-borderSubtle bg-canvas/80"
                  }`}
                >
                  <div className="mb-1 flex items-center justify-between text-[10px] text-inkMuted">
                    <span className="font-semibold uppercase tracking-wider text-inkSecondary">
                      {turn.role === "user" ? "Bạn" : "Vesto Copilot"}
                    </span>
                    <span className="font-mono">{turn.timestamp}</span>
                  </div>
                  {turn.role === "user" ? (
                    <p className="text-xs text-inkPrimary">{turn.content}</p>
                  ) : (
                    <SafeMarkdown
                      content={turn.content}
                      activeChunkId={activeChunkId}
                      onCitationClick={onCitationClick}
                    />
                  )}
                </div>
              ))
            )}
            {isChatStreaming && (
              <div className="flex items-center gap-2 text-xs text-brand">
                <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                <span>
                  Vesto đang chạy truy vấn Hybrid RAG &amp; 2-Stage Critic…
                </span>
              </div>
            )}
          </div>

          <form
            onSubmit={handleSubmit}
            className="flex items-center gap-2 border-t border-borderSubtle bg-canvas/60 p-3"
          >
            <input
              type="text"
              value={draftQuery}
              onChange={(e) => setDraftQuery(e.target.value)}
              placeholder={`Hỏi tiếp về BCTC hoặc TA của ${ticker} (VD: So sánh ROE với CMG)...`}
              aria-label="Nhập câu hỏi cho Vesto Copilot"
              className="flex-1 rounded border border-borderSubtle bg-surface px-3 py-2 text-xs text-inkPrimary placeholder:text-inkMuted focus:border-brand focus:outline-none"
            />
            <button
              type="submit"
              disabled={isChatStreaming || !draftQuery.trim()}
              className="inline-flex items-center gap-1.5 rounded bg-brand px-3.5 py-2 text-xs font-semibold text-canvas transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40"
            >
              <Send className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Gửi</span>
            </button>
          </form>
        </div>
      )}
    </div>
  );
}
