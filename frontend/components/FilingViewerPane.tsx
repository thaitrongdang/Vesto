"use client";

import React from "react";
import {
  CheckCircle2,
  FileSearch,
  FileText,
  MapPin,
  X,
} from "lucide-react";
import { SafeMarkdown } from "./SafeMarkdown";
import type { FilingChunkResponse } from "@/lib/types";

interface FilingViewerPaneProps {
  chunk: FilingChunkResponse | null;
  isLoading: boolean;
  error: string | null;
  onClear?: () => void;
}

export function FilingViewerPane({
  chunk,
  isLoading,
  error,
  onClear,
}: FilingViewerPaneProps) {
  if (isLoading) {
    return (
      <div
        role="status"
        aria-busy="true"
        aria-label="Đang tải trang BCTC kiểm toán"
        className="flex h-full min-h-[420px] flex-col rounded border border-borderSubtle bg-surface p-4"
      >
        <div className="h-5 w-48 animate-pulse rounded bg-elevated" />
        <div className="mt-4 h-36 animate-pulse rounded bg-elevated" />
        <div className="mt-3 h-48 animate-pulse rounded bg-elevated" />
      </div>
    );
  }

  if (error) {
    return (
      <div className="flex h-full min-h-[420px] flex-col items-center justify-center rounded border border-bear/40 bg-surface p-6 text-center">
        <FileSearch className="h-8 w-8 text-bear" aria-hidden="true" />
        <h3 className="mt-2 text-sm font-semibold text-inkPrimary">
          Không tìm thấy đoạn trích BCTC
        </h3>
        <p className="mt-1 max-w-sm text-xs text-inkSecondary">{error}</p>
      </div>
    );
  }

  if (!chunk) {
    return (
      <div className="flex h-full min-h-[420px] flex-col items-center justify-center rounded border border-borderSubtle bg-surface p-6 text-center">
        <div className="flex h-11 w-11 items-center justify-center rounded border border-brand/30 bg-brand/10 text-brand">
          <FileText className="h-5 w-5" aria-hidden="true" />
        </div>
        <h3 className="mt-3 text-sm font-semibold text-inkPrimary">
          Click-to-Verify · Đối chiếu BCTC Gốc
        </h3>
        <p className="mt-1.5 max-w-xs text-xs leading-relaxed text-inkMuted">
          Bấm vào bất kỳ thẻ trích dẫn{" "}
          <span className="rounded border border-brand/40 bg-brand/10 px-1 py-0.5 font-mono text-[11px] text-brand">
            [1]
          </span>{" "}
          nào trong Báo cáo Thẩm định hoặc Copilot Chat để mở ngay bảng số liệu
          BCTC kiểm toán và tọa độ trang PDF tương ứng.
        </p>
      </div>
    );
  }

  // Normalize PDF A4 bbox [x0, y0, x1, y1] into percentage overlay on minimap
  const bbox =
    Array.isArray(chunk.bbox) && chunk.bbox.length === 4 ? chunk.bbox : null;
  const pageW = 595;
  const pageH = 842;

  const isEngineProof = chunk.content_type === "deterministic_engine";

  return (
    <aside
      aria-label="Khung đối chiếu chứng từ BCTC gốc"
      className="flex h-full min-h-[420px] flex-col rounded border border-brand/40 bg-surface"
    >
      <div className="flex items-start justify-between gap-2 border-b border-borderSubtle bg-elevated/60 px-4 py-3">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-1.5">
            <span
              className={`inline-flex items-center gap-1 rounded border px-1.5 py-0.5 font-mono text-[10px] font-semibold ${
                isEngineProof
                  ? "border-brand/40 bg-brand/15 text-brand"
                  : "border-bull/40 bg-bull/15 text-bull"
              }`}
            >
              <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
              {isEngineProof ? "DETERMINISTIC ENGINE PROOF" : "VERIFIED BCTC SOURCE"}
            </span>
            <span className="rounded border border-borderStrong bg-canvas px-1.5 py-0.5 font-mono text-[10px] text-inkPrimary">
              {chunk.ticker} · FY{chunk.fiscal_year}
              {chunk.page_number > 0 ? ` · Trang ${chunk.page_number}` : " · Live Quant DB"}
            </span>
          </div>
          <h3 className="mt-1.5 text-xs font-semibold text-inkPrimary">
            {chunk.section_title}
          </h3>
          <div className="mt-0.5 font-mono text-[10px] text-inkMuted">
            ID: {chunk.chunk_id} · Engine: {chunk.parser_engine}
          </div>
        </div>

        {onClear && (
          <button
            type="button"
            onClick={onClear}
            aria-label="Đóng khung trích dẫn"
            className="rounded p-1 text-inkMuted hover:bg-canvas hover:text-inkPrimary"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        )}
      </div>

      <div className="flex-1 space-y-3 overflow-y-auto p-4">
        {/* Contextual Enrichment Header */}
        <div className="rounded border border-brand/30 bg-brand/5 px-3 py-2 text-[11px] leading-relaxed text-inkSecondary">
          <span className="font-semibold text-brand">Ngữ cảnh đoạn trích: </span>
          {chunk.context_prefix}
        </div>

        {/* Highlighted Intact Table / Text Content */}
        <div className="rounded border border-warn/40 bg-canvas p-3">
          <div className="mb-2 flex items-center justify-between text-[10px] font-semibold uppercase tracking-wider text-warn">
            <span>
              {isEngineProof
                ? "Bảng kiểm chứng từ Engine Định lượng"
                : `Trích xuất nguyên bản (${chunk.content_type})`}
            </span>
            <span>
              {chunk.page_number > 0 ? `Trang ${chunk.page_number}` : "Zero LLM Math"}
            </span>
          </div>
          <SafeMarkdown content={chunk.content_markdown} />
        </div>

        {/* Visual PDF Bounding-Box Minimap */}
        {bbox && (
          <div className="flex items-center gap-3 rounded border border-borderSubtle bg-canvas/70 p-3">
            <div
              className="relative h-24 w-16 shrink-0 rounded-sm border border-borderStrong bg-surface"
              aria-label={`Vị trí vùng bôi vàng trên trang ${chunk.page_number}`}
            >
              <div
                className="absolute rounded-[1px] border border-warn bg-warn/30"
                style={{
                  left: `${Math.max(0, Math.min(90, (bbox[0]! / pageW) * 100))}%`,
                  top: `${Math.max(0, Math.min(90, (bbox[1]! / pageH) * 100))}%`,
                  width: `${Math.max(10, Math.min(100, ((bbox[2]! - bbox[0]!) / pageW) * 100))}%`,
                  height: `${Math.max(8, Math.min(100, ((bbox[3]! - bbox[1]!) / pageH) * 100))}%`,
                }}
              />
            </div>
            <div className="text-[11px] text-inkSecondary">
              <div className="flex items-center gap-1 font-semibold text-inkPrimary">
                <MapPin className="h-3.5 w-3.5 text-warn" aria-hidden="true" />
                Tọa độ PDF Bounding-Box (Trang {chunk.page_number})
              </div>
              <div className="mt-1 font-mono text-[10px] text-inkMuted tabular-nums">
                [{bbox.map((v) => v.toFixed(1)).join(", ")}] pt
              </div>
              <p className="mt-1 text-[10px] text-inkMuted">
                Khóa phạm vi chống IDOR theo cặp ({chunk.ticker}, FY
                {chunk.fiscal_year}, {chunk.chunk_id}).
              </p>
            </div>
          </div>
        )}
      </div>
    </aside>
  );
}
