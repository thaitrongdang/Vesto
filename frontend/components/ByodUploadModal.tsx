"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  FileUp,
  Loader2,
  X,
} from "lucide-react";
import { uploadByodPdfDocument } from "@/lib/api";
import type { DocumentIngestAcceptedResponse } from "@/lib/types";

interface ByodUploadModalProps {
  isOpen: boolean;
  defaultTicker: string;
  onClose: () => void;
}

const MAX_BYTES = 25 * 1024 * 1024;

export function ByodUploadModal({
  isOpen,
  defaultTicker,
  onClose,
}: ByodUploadModalProps) {
  const closeBtnRef = useRef<HTMLButtonElement | null>(null);
  const [ticker, setTicker] = useState(defaultTicker);
  const [companyName, setCompanyName] = useState(`CTCP ${defaultTicker}`);
  const [fiscalYear, setFiscalYear] = useState(2025);
  const [reportType, setReportType] = useState<
    "AUDITED_ANNUAL" | "QUARTERLY_BCTC" | "SEMI_ANNUAL"
  >("AUDITED_ANNUAL");
  const [file, setFile] = useState<File | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<DocumentIngestAcceptedResponse | null>(
    null
  );

  useEffect(() => {
    if (!isOpen) return;
    closeBtnRef.current?.focus();
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [isOpen, onClose]);

  if (!isOpen) return null;

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    setError(null);
    setResult(null);
    const chosen = e.target.files?.[0] ?? null;
    if (!chosen) {
      setFile(null);
      return;
    }
    if (!chosen.name.toLowerCase().endsWith(".pdf")) {
      setError("Chỉ chấp nhận tệp định dạng PDF (.pdf).");
      setFile(null);
      return;
    }
    if (chosen.size > MAX_BYTES) {
      setError("Tệp vượt quá giới hạn tối đa 25 MB.");
      setFile(null);
      return;
    }
    setFile(chosen);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) {
      setError("Vui lòng chọn tệp BCTC PDF trước khi tải lên.");
      return;
    }
    setIsSubmitting(true);
    setError(null);
    setResult(null);
    try {
      const accepted = await uploadByodPdfDocument({
        ticker,
        companyName,
        fiscalYear,
        reportType,
        file,
      });
      setResult(accepted);
    } catch (err) {
      const msg =
        err instanceof Error
          ? err.message
          : "Không thể kết nối FastAPI để xử lý PDF (cần backend đang chạy).";
      setError(msg);
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-labelledby="byod-modal-title"
    >
      <div className="w-full max-w-md rounded border border-borderStrong bg-surface shadow-2xl">
        <div className="flex items-center justify-between border-b border-borderSubtle px-4 py-3">
          <div className="flex items-center gap-2">
            <FileUp className="h-4 w-4 text-brand" aria-hidden="true" />
            <h2
              id="byod-modal-title"
              className="text-sm font-semibold text-inkPrimary"
            >
              Tải lên BCTC PDF bổ sung (BYOD)
            </h2>
          </div>
          <button
            ref={closeBtnRef}
            type="button"
            onClick={onClose}
            aria-label="Đóng hộp thoại tải lên PDF"
            className="rounded p-1 text-inkMuted hover:bg-elevated hover:text-inkPrimary"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-3 p-4 text-xs">
          <p className="text-[11px] leading-relaxed text-inkMuted">
            Hệ thống kiểm tra magic bytes <code className="text-brand">%PDF-</code>,
            cấu trúc PyMuPDF (&le;150 trang, &le;25 MB, không mã hóa) và cô lập
            namespace <code className="text-brand">byod_&lt;sha256&gt;</code> để
            không bao giờ ghi đè BCTC chính thức.
          </p>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label
                htmlFor="byod-ticker"
                className="mb-1 block font-medium text-inkSecondary"
              >
                Mã cổ phiếu
              </label>
              <input
                id="byod-ticker"
                type="text"
                required
                value={ticker}
                onChange={(e) => setTicker(e.target.value.toUpperCase())}
                className="w-full rounded border border-borderSubtle bg-canvas px-2.5 py-1.5 font-mono text-xs text-inkPrimary focus:border-brand focus:outline-none"
              />
            </div>
            <div>
              <label
                htmlFor="byod-year"
                className="mb-1 block font-medium text-inkSecondary"
              >
                Năm tài chính
              </label>
              <input
                id="byod-year"
                type="number"
                min={2015}
                max={2035}
                required
                value={fiscalYear}
                onChange={(e) => setFiscalYear(Number(e.target.value))}
                className="w-full rounded border border-borderSubtle bg-canvas px-2.5 py-1.5 font-mono text-xs text-inkPrimary focus:border-brand focus:outline-none"
              />
            </div>
          </div>

          <div>
            <label
              htmlFor="byod-company"
              className="mb-1 block font-medium text-inkSecondary"
            >
              Tên doanh nghiệp
            </label>
            <input
              id="byod-company"
              type="text"
              required
              value={companyName}
              onChange={(e) => setCompanyName(e.target.value)}
              className="w-full rounded border border-borderSubtle bg-canvas px-2.5 py-1.5 text-xs text-inkPrimary focus:border-brand focus:outline-none"
            />
          </div>

          <div>
            <label
              htmlFor="byod-type"
              className="mb-1 block font-medium text-inkSecondary"
            >
              Loại báo cáo
            </label>
            <select
              id="byod-type"
              value={reportType}
              onChange={(e) =>
                setReportType(
                  e.target.value as
                    | "AUDITED_ANNUAL"
                    | "QUARTERLY_BCTC"
                    | "SEMI_ANNUAL"
                )
              }
              className="w-full rounded border border-borderSubtle bg-canvas px-2.5 py-1.5 text-xs text-inkPrimary focus:border-brand focus:outline-none"
            >
              <option value="AUDITED_ANNUAL">BCTC Kiểm toán Năm</option>
              <option value="SEMI_ANNUAL">BCTC Soát xét Bán niên</option>
              <option value="QUARTERLY_BCTC">BCTC Quý</option>
            </select>
          </div>

          <div>
            <span className="mb-1 block font-medium text-inkSecondary">
              Tệp PDF BCTC (Tối đa 25 MB)
            </span>
            <label
              htmlFor="byod-file"
              className="flex cursor-pointer items-center justify-between gap-2 rounded border border-dashed border-borderStrong bg-canvas px-3 py-2.5 text-xs transition-colors hover:border-brand/60"
            >
              <span className="truncate text-inkSecondary">
                {file
                  ? `${file.name} (${(file.size / (1024 * 1024)).toFixed(2)} MB)`
                  : "Chọn tệp BCTC định dạng .pdf từ máy của bạn…"}
              </span>
              <span className="shrink-0 rounded border border-brand/40 bg-brand/15 px-2.5 py-1 text-[11px] font-semibold text-brand">
                Chọn PDF
              </span>
            </label>
            <input
              id="byod-file"
              type="file"
              required
              accept="application/pdf,.pdf"
              onChange={handleFileChange}
              className="sr-only"
            />
          </div>

          {error && (
            <div
              role="alert"
              className="flex items-start gap-2 rounded border border-bear/40 bg-bear/10 px-3 py-2 text-bear"
            >
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {result && (
            <div
              role="status"
              className="flex items-start gap-2 rounded border border-bull/40 bg-bull/10 px-3 py-2 text-bull"
            >
              <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <div>
                <div className="font-semibold">
                  Đã tiếp nhận (202 Accepted) · {result.page_count} trang
                </div>
                <div className="mt-0.5 font-mono text-[10px] text-inkSecondary">
                  SHA-256: {result.sha256.slice(0, 16)}… · Dual-Mode Parser đang
                  nạp nền vào Qdrant Hybrid RAG.
                </div>
              </div>
            </div>
          )}

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded border border-borderSubtle bg-canvas px-3 py-1.5 text-xs font-medium text-inkSecondary hover:text-inkPrimary"
            >
              Đóng
            </button>
            <button
              type="submit"
              disabled={isSubmitting || !file}
              className="inline-flex items-center gap-1.5 rounded bg-brand px-3.5 py-1.5 text-xs font-semibold text-canvas transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-40"
            >
              {isSubmitting && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
              <span>Nạp vào Hybrid RAG</span>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
