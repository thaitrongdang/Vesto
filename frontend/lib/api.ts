import type {
  ChartPayloadResponse,
  DocumentIngestAcceptedResponse,
  DualBenchmarkReportResponse,
  FilingChunkResponse,
  HealthResponse,
  PeerComparisonReport,
  ScreenerListResponse,
  SectorRRGListResponse,
  SSECriticAuditEvent,
  SSEErrorEvent,
  SSEFinalReportEvent,
  SSEJobStartedEvent,
  SSENodeUpdateEvent,
  TimeframeParam,
  YoYDiffReport,
} from "./types";

const RAW_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";
export const API_BASE_URL = RAW_BASE_URL.replace(/\/+$/, "");

export const IS_REMOTE_BACKEND =
  !API_BASE_URL.includes("localhost") && !API_BASE_URL.includes("127.0.0.1");

const DEFAULT_TIMEOUT_MS = IS_REMOTE_BACKEND ? 45000 : 8000;
const HEALTH_TIMEOUT_MS = IS_REMOTE_BACKEND ? 45000 : 4000;

const OPTIONAL_API_KEY = process.env.NEXT_PUBLIC_VESTO_API_KEY ?? "";

function buildHeaders(extra?: Record<string, string>): Record<string, string> {
  const headers: Record<string, string> = {
    Accept: "application/json",
    ...extra,
  };
  if (OPTIONAL_API_KEY.trim()) {
    headers["X-API-Key"] = OPTIONAL_API_KEY.trim();
  }
  return headers;
}

export class ApiRequestError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = "ApiRequestError";
    this.status = status;
    this.detail = detail;
  }
}

async function fetchJson<T>(
  path: string,
  init?: RequestInit & { timeoutMs?: number }
): Promise<T> {
  const controller = new AbortController();
  const timeout = setTimeout(
    () => controller.abort(),
    init?.timeoutMs ?? DEFAULT_TIMEOUT_MS
  );

  try {
    const res = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      headers: buildHeaders(
        init?.headers as Record<string, string> | undefined
      ),
      signal: init?.signal ?? controller.signal,
    });

    if (!res.ok) {
      let detail = `HTTP ${res.status}`;
      try {
        const body = (await res.json()) as {
          detail?: string;
          error?: { message?: string };
        };
        if (typeof body.error?.message === "string") {
          detail = body.error.message;
        } else if (typeof body.detail === "string") {
          detail = body.detail;
        }
      } catch {
        // Keep generic status detail
      }
      throw new ApiRequestError(res.status, detail);
    }

    return (await res.json()) as T;
  } finally {
    clearTimeout(timeout);
  }
}

export function fetchHealth(): Promise<HealthResponse> {
  return fetchJson<HealthResponse>("/health", { timeoutMs: HEALTH_TIMEOUT_MS });
}

export function fetchSectorsRRG(): Promise<SectorRRGListResponse> {
  return fetchJson<SectorRRGListResponse>("/api/v1/sectors/rrg");
}

export function fetchScreener(params?: {
  sector?: string | null;
  limit?: number;
  offset?: number;
}): Promise<ScreenerListResponse> {
  const qs = new URLSearchParams();
  if (params?.sector) qs.set("sector", params.sector);
  if (params?.limit) qs.set("limit", String(params.limit));
  if (params?.offset) qs.set("offset", String(params.offset));
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return fetchJson<ScreenerListResponse>(`/api/v1/screener${suffix}`);
}

export function fetchChartPayload(
  ticker: string,
  tf: TimeframeParam = "1D"
): Promise<ChartPayloadResponse> {
  const safeTicker = encodeURIComponent(ticker.trim().toUpperCase());
  return fetchJson<ChartPayloadResponse>(
    `/api/v1/chart/${safeTicker}?tf=${tf}`,
    { timeoutMs: IS_REMOTE_BACKEND ? 45000 : 12000 }
  );
}

export function fetchFilingChunk(
  ticker: string,
  year: number,
  chunkId: string
): Promise<FilingChunkResponse> {
  const safeTicker = encodeURIComponent(ticker.trim().toUpperCase());
  const safeChunk = encodeURIComponent(chunkId.trim());
  return fetchJson<FilingChunkResponse>(
    `/api/v1/filings/${safeTicker}/${year}/chunk/${safeChunk}`
  );
}

export function fetchForensicYoYDiff(
  ticker: string,
  baseYear = 2024,
  compareYear = 2025
): Promise<YoYDiffReport> {
  const safeTicker = encodeURIComponent(ticker.trim().toUpperCase());
  return fetchJson<YoYDiffReport>(
    `/api/v1/forensic/${safeTicker}/diff?base_year=${baseYear}&compare_year=${compareYear}`,
    { timeoutMs: IS_REMOTE_BACKEND ? 45000 : 15000 }
  );
}

export function fetchPeerComparison(
  tickers: string[],
  year = 2025,
  period = "FY"
): Promise<PeerComparisonReport> {
  const joined = encodeURIComponent(
    tickers.map((t) => t.trim().toUpperCase()).join(",")
  );
  return fetchJson<PeerComparisonReport>(
    `/api/v1/forensic/peers?tickers=${joined}&year=${year}&period=${period}`
  );
}

export function fetchDualBenchmarks(): Promise<DualBenchmarkReportResponse> {
  return fetchJson<DualBenchmarkReportResponse>("/api/v1/benchmarks/report");
}

export async function uploadByodPdfDocument(payload: {
  ticker: string;
  companyName: string;
  fiscalYear: number;
  reportType: "AUDITED_ANNUAL" | "QUARTERLY_BCTC" | "SEMI_ANNUAL";
  file: File;
}): Promise<DocumentIngestAcceptedResponse> {
  const form = new FormData();
  form.append("ticker", payload.ticker.trim().toUpperCase());
  form.append("company_name", payload.companyName.trim());
  form.append("fiscal_year", String(payload.fiscalYear));
  form.append("report_type", payload.reportType);
  form.append("file", payload.file);

  const headers: Record<string, string> = { Accept: "application/json" };
  if (OPTIONAL_API_KEY.trim()) {
    headers["X-API-Key"] = OPTIONAL_API_KEY.trim();
  }

  const res = await fetch(`${API_BASE_URL}/api/v1/ingest/document`, {
    method: "POST",
    headers,
    body: form,
  });

  if (!res.ok) {
    let detail = `Upload thất bại (HTTP ${res.status})`;
    try {
      const body = (await res.json()) as {
        detail?: string;
        error?: { message?: string };
      };
      if (typeof body.error?.message === "string") detail = body.error.message;
      else if (typeof body.detail === "string") detail = body.detail;
    } catch {
      // Keep default detail
    }
    throw new ApiRequestError(res.status, detail);
  }
  return (await res.json()) as DocumentIngestAcceptedResponse;
}

export interface StreamCallbacks {
  onJobStarted?: (event: SSEJobStartedEvent) => void;
  onNodeUpdate?: (event: SSENodeUpdateEvent) => void;
  onCriticAudit?: (event: SSECriticAuditEvent) => void;
  onFinalReport?: (event: SSEFinalReportEvent) => void;
  onError?: (event: SSEErrorEvent) => void;
}

async function consumeSSEStream(
  url: string,
  body: Record<string, unknown>,
  callbacks: StreamCallbacks,
  signal?: AbortSignal
): Promise<void> {
  const res = await fetch(`${API_BASE_URL}${url}`, {
    method: "POST",
    headers: buildHeaders({
      "Content-Type": "application/json",
      Accept: "text/event-stream",
    }),
    body: JSON.stringify(body),
    signal,
  });

  if (!res.ok || !res.body) {
    let detail = `SSE stream error (HTTP ${res.status})`;
    try {
      const json = (await res.json()) as {
        detail?: string;
        error?: { message?: string };
      };
      if (typeof json.error?.message === "string") detail = json.error.message;
      else if (typeof json.detail === "string") detail = json.detail;
    } catch {
      // ignore
    }
    throw new ApiRequestError(res.status, detail);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";

  const dispatchBlock = (rawBlock: string) => {
    const lines = rawBlock.split(/\r?\n/);
    let eventName = "message";
    const dataParts: string[] = [];

    for (const line of lines) {
      if (line.startsWith("event:")) {
        eventName = line.slice(6).trim();
      } else if (line.startsWith("data:")) {
        dataParts.push(line.slice(5).trimStart());
      }
    }

    if (dataParts.length === 0) return;
    const rawData = dataParts.join("\n");
    let parsed: unknown;
    try {
      parsed = JSON.parse(rawData);
    } catch {
      return;
    }

    switch (eventName) {
      case "job_started":
        callbacks.onJobStarted?.(parsed as SSEJobStartedEvent);
        break;
      case "node_update":
        callbacks.onNodeUpdate?.(parsed as SSENodeUpdateEvent);
        break;
      case "critic_audit":
        callbacks.onCriticAudit?.(parsed as SSECriticAuditEvent);
        break;
      case "final_report":
        callbacks.onFinalReport?.(parsed as SSEFinalReportEvent);
        break;
      case "error":
        callbacks.onError?.(parsed as SSEErrorEvent);
        break;
      default:
        break;
    }
  };

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    let splitIdx = buffer.indexOf("\n\n");
    let sepLen = 2;
    const crlfIdx = buffer.indexOf("\r\n\r\n");
    if (crlfIdx !== -1 && (splitIdx === -1 || crlfIdx < splitIdx)) {
      splitIdx = crlfIdx;
      sepLen = 4;
    }

    while (splitIdx !== -1) {
      const block = buffer.slice(0, splitIdx).trim();
      buffer = buffer.slice(splitIdx + sepLen);
      if (block) dispatchBlock(block);

      splitIdx = buffer.indexOf("\n\n");
      sepLen = 2;
      const nextCrlf = buffer.indexOf("\r\n\r\n");
      if (nextCrlf !== -1 && (splitIdx === -1 || nextCrlf < splitIdx)) {
        splitIdx = nextCrlf;
        sepLen = 4;
      }
    }
  }

  if (buffer.trim()) {
    dispatchBlock(buffer.trim());
  }
}

export function streamFullAnalysis(
  payload: {
    ticker: string;
    target_year?: number;
    peer_ticker?: string | null;
    user_query?: string;
    thread_id?: string | null;
  },
  callbacks: StreamCallbacks,
  signal?: AbortSignal
): Promise<void> {
  return consumeSSEStream("/api/v1/analyze/stream", payload, callbacks, signal);
}

export function streamCopilotChat(
  payload: {
    thread_id: string;
    user_query: string;
    ticker?: string | null;
    target_year?: number;
  },
  callbacks: StreamCallbacks,
  signal?: AbortSignal
): Promise<void> {
  return consumeSSEStream("/api/v1/chat/stream", payload, callbacks, signal);
}
