/**
 * Deterministic formatting and semantic badge metadata for Vesto UI.
 * Never relies on color alone — every state maps to label + visual token.
 */

export function formatPct(
  value: number | null | undefined,
  opts?: { fromDecimal?: boolean; signed?: boolean; digits?: number }
): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "—";
  }
  const digits = opts?.digits ?? 2;
  const pct = opts?.fromDecimal ? value * 100 : value;
  const sign = opts?.signed && pct > 0 ? "+" : "";
  return `${sign}${pct.toFixed(digits)}%`;
}

export function formatRatio(
  value: number | null | undefined,
  suffix = "x",
  digits = 2
): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "—";
  }
  return `${value.toFixed(digits)}${suffix}`;
}

export function formatPriceVnd(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "—";
  }
  return value.toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

export function formatBillionVnd(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "—";
  }
  return `${value.toLocaleString("en-US", {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  })} tỷ`;
}

export interface QuadrantMeta {
  id: "LEADING" | "IMPROVING" | "WEAKENING" | "LAGGING";
  labelVi: string;
  labelEn: string;
  stroke: string;
  badgeClass: string;
}

export const QUADRANT_META: Record<string, QuadrantMeta> = {
  LEADING: {
    id: "LEADING",
    labelVi: "Dẫn dắt",
    labelEn: "Leading",
    stroke: "#10b981",
    badgeClass: "bg-bull/15 text-bull border-bull/30",
  },
  IMPROVING: {
    id: "IMPROVING",
    labelVi: "Cải thiện",
    labelEn: "Improving",
    stroke: "#0ea5e9",
    badgeClass: "bg-brand/15 text-brand border-brand/30",
  },
  WEAKENING: {
    id: "WEAKENING",
    labelVi: "Suy yếu",
    labelEn: "Weakening",
    stroke: "#f59e0b",
    badgeClass: "bg-warn/15 text-warn border-warn/30",
  },
  LAGGING: {
    id: "LAGGING",
    labelVi: "Tụt hậu",
    labelEn: "Lagging",
    stroke: "#ef4444",
    badgeClass: "bg-bear/15 text-bear border-bear/30",
  },
};

export function getQuadrantMeta(quadrant: string | null | undefined): QuadrantMeta {
  const key = (quadrant ?? "").toUpperCase();
  const matched = QUADRANT_META[key];
  if (matched) return matched;
  return {
    id: "LAGGING",
    labelVi: "Chưa xếp hạng",
    labelEn: "Unrated",
    stroke: "#64748b",
    badgeClass: "bg-elevated text-inkSecondary border-borderStrong",
  };
}

export function formatConfluenceRating(rating: string | null | undefined): {
  labelVi: string;
  badgeClass: string;
} {
  switch ((rating ?? "").toUpperCase()) {
    case "HIGH_CONVICTION_SETUP":
      return {
        labelVi: "Hợp lưu Mạnh (FA Tốt × TA Chu kỳ Tăng)",
        badgeClass: "bg-bull/15 text-bull border-bull/35",
      };
    case "CONSTRUCTIVE_WATCHLIST":
      return {
        labelVi: "Theo dõi Tích cực (Chờ xác nhận dòng tiền)",
        badgeClass: "bg-brand/15 text-brand border-brand/35",
      };
    case "WAIT_FOR_PULLBACK":
      return {
        labelVi: "Kéo dãn quá mức — Chờ nhịp chỉnh",
        badgeClass: "bg-warn/15 text-warn border-warn/35",
      };
    case "SPECULATIVE_TRAP_WARNING":
      return {
        labelVi: "Cảnh báo Bẫy đầu cơ (FA Rủi ro)",
        badgeClass: "bg-bear/15 text-bear border-bear/35",
      };
    default:
      return {
        labelVi: "Phòng thủ / Đứng ngoài",
        badgeClass: "bg-elevated text-inkSecondary border-borderStrong",
      };
  }
}

export function formatWeinsteinStage(stage: string | null | undefined): string {
  switch (stage) {
    case "STAGE_1_BASE":
      return "Giai đoạn 1 · Tích lũy đáy";
    case "STAGE_2_UPTREND":
      return "Giai đoạn 2 · Tăng trưởng (Uptrend)";
    case "STAGE_3_TOP":
      return "Giai đoạn 3 · Phân phối đỉnh";
    case "STAGE_4_DOWNTREND":
      return "Giai đoạn 4 · Suy giảm (Downtrend)";
    default:
      return "Chưa đủ dữ liệu chu kỳ tuần";
  }
}

export function formatVSASignalLabel(signalType: string): {
  short: string;
  labelVi: string;
  bullish: boolean;
} {
  switch (signalType) {
    case "POCKET_PIVOT_BREAKOUT":
      return {
        short: "PPB",
        labelVi: "Pocket Pivot Breakout (Bùng nổ dòng tiền)",
        bullish: true,
      };
    case "STOPPING_VOLUME":
      return {
        short: "SV",
        labelVi: "Stopping Volume (Cầu hấp thụ đáy)",
        bullish: true,
      };
    case "NO_SUPPLY":
      return {
        short: "NS",
        labelVi: "No Supply (Cạn cung kiểm định)",
        bullish: true,
      };
    case "UPTHRUST_DISTRIBUTION":
      return {
        short: "UT",
        labelVi: "Upthrust (Phân phối rút râu)",
        bullish: false,
      };
    default:
      return {
        short: "EVR",
        labelVi: "Effort vs Result (Cảnh báo suy yếu)",
        bullish: false,
      };
  }
}
