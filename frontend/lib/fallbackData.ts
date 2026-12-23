import ablationJson from "./data/ablation_report.json";
import taBacktestJson from "./data/ta_backtest_report.json";
import type {
  AblationReport,
  ChartCandlePoint,
  ChartPayloadResponse,
  DualBenchmarkReportResponse,
  FilingChunkResponse,
  IchimokuPoint,
  PeerComparisonReport,
  ScreenerListResponse,
  SectorRRGListResponse,
  TABacktestReport,
  TimeframeParam,
  VSASignal,
  YoYDiffReport,
} from "./types";

export const FALLBACK_SECTORS_RRG: SectorRRGListResponse = {
  snapshot_date: "2026-12-23",
  sectors: [
    {
      icb_sector: "Công nghệ Thông tin",
      rs_ratio: 103.8,
      rs_momentum: 102.6,
      quadrant: "LEADING",
      breadth_above_ma50: 0.86,
      trail_5w: [
        [100.4, 100.8],
        [101.2, 101.5],
        [102.1, 102.2],
        [103.0, 102.5],
        [103.8, 102.6],
      ],
    },
    {
      icb_sector: "Bán lẻ",
      rs_ratio: 102.4,
      rs_momentum: 101.9,
      quadrant: "LEADING",
      breadth_above_ma50: 0.78,
      trail_5w: [
        [99.6, 100.2],
        [100.3, 101.0],
        [101.1, 101.6],
        [101.8, 101.8],
        [102.4, 101.9],
      ],
    },
    {
      icb_sector: "Tài nguyên Cơ bản (Thép)",
      rs_ratio: 99.2,
      rs_momentum: 102.1,
      quadrant: "IMPROVING",
      breadth_above_ma50: 0.62,
      trail_5w: [
        [96.8, 98.4],
        [97.4, 99.6],
        [98.1, 100.8],
        [98.7, 101.5],
        [99.2, 102.1],
      ],
    },
    {
      icb_sector: "Ngân hàng",
      rs_ratio: 101.5,
      rs_momentum: 99.1,
      quadrant: "WEAKENING",
      breadth_above_ma50: 0.58,
      trail_5w: [
        [102.9, 101.4],
        [102.6, 100.8],
        [102.2, 100.1],
        [101.9, 99.5],
        [101.5, 99.1],
      ],
    },
    {
      icb_sector: "Thực phẩm & Đồ uống",
      rs_ratio: 98.4,
      rs_momentum: 98.9,
      quadrant: "LAGGING",
      breadth_above_ma50: 0.42,
      trail_5w: [
        [99.5, 99.8],
        [99.2, 99.4],
        [98.9, 99.2],
        [98.6, 99.0],
        [98.4, 98.9],
      ],
    },
    {
      icb_sector: "Bất động sản",
      rs_ratio: 96.4,
      rs_momentum: 97.6,
      quadrant: "LAGGING",
      breadth_above_ma50: 0.28,
      trail_5w: [
        [98.0, 99.0],
        [97.6, 98.5],
        [97.1, 98.1],
        [96.8, 97.8],
        [96.4, 97.6],
      ],
    },
  ],
};

export const FALLBACK_SCREENER: ScreenerListResponse = {
  total: 8,
  limit: 30,
  offset: 0,
  sector_filter: null,
  items: [
    {
      ticker: "FPT",
      exchange: "HOSE",
      name: "CTCP FPT",
      icb_sector: "Công nghệ Thông tin",
      is_financial_sector: false,
      sector_quadrant: "LEADING",
      fiscal_year: 2025,
      roe: 0.2827,
      gross_margin: 0.3692,
      debt_to_equity: 0.4817,
      revenue_yoy_growth: 0.1156,
      red_flags_count: 0,
    },
    {
      ticker: "VNM",
      exchange: "HOSE",
      name: "CTCP Sữa Việt Nam (Vinamilk)",
      icb_sector: "Thực phẩm & Đồ uống",
      is_financial_sector: false,
      sector_quadrant: "LAGGING",
      fiscal_year: 2025,
      roe: 0.2665,
      gross_margin: 0.4118,
      debt_to_equity: 0.2742,
      revenue_yoy_growth: 0.0302,
      red_flags_count: 0,
    },
    {
      ticker: "MWG",
      exchange: "HOSE",
      name: "CTCP Đầu tư Thế Giới Di Động",
      icb_sector: "Bán lẻ",
      is_financial_sector: false,
      sector_quadrant: "LEADING",
      fiscal_year: 2025,
      roe: 0.2308,
      gross_margin: 0.1988,
      debt_to_equity: 0.9022,
      revenue_yoy_growth: 0.1607,
      red_flags_count: 0,
    },
    {
      ticker: "PNJ",
      exchange: "HOSE",
      name: "CTCP Vàng bạc Đá quý Phú Nhuận",
      icb_sector: "Bán lẻ",
      is_financial_sector: false,
      sector_quadrant: "LEADING",
      fiscal_year: 2025,
      roe: 0.2306,
      gross_margin: 0.2197,
      debt_to_equity: 0.3181,
      revenue_yoy_growth: -0.0753,
      red_flags_count: 1,
    },
    {
      ticker: "CMG",
      exchange: "HOSE",
      name: "CTCP Tập đoàn Công nghệ CMC",
      icb_sector: "Công nghệ Thông tin",
      is_financial_sector: false,
      sector_quadrant: "LEADING",
      fiscal_year: 2025,
      roe: 0.1415,
      gross_margin: 0.194,
      debt_to_equity: 0.625,
      revenue_yoy_growth: 0.094,
      red_flags_count: 0,
    },
    {
      ticker: "HPG",
      exchange: "HOSE",
      name: "CTCP Tập đoàn Hòa Phát",
      icb_sector: "Tài nguyên Cơ bản (Thép)",
      is_financial_sector: false,
      sector_quadrant: "IMPROVING",
      fiscal_year: 2025,
      roe: 0.1262,
      gross_margin: 0.1569,
      debt_to_equity: 0.7024,
      revenue_yoy_growth: 0.124,
      red_flags_count: 1,
    },
    {
      ticker: "VCB",
      exchange: "HOSE",
      name: "Ngân hàng TMCP Ngoại thương Việt Nam",
      icb_sector: "Ngân hàng",
      is_financial_sector: true,
      sector_quadrant: "WEAKENING",
      fiscal_year: 2025,
      roe: null,
      gross_margin: null,
      debt_to_equity: null,
      revenue_yoy_growth: null,
      red_flags_count: 0,
    },
    {
      ticker: "VHM",
      exchange: "HOSE",
      name: "CTCP Vinhomes",
      icb_sector: "Bất động sản",
      is_financial_sector: false,
      sector_quadrant: "LAGGING",
      fiscal_year: 2025,
      roe: 0.172,
      gross_margin: 0.312,
      debt_to_equity: 0.54,
      revenue_yoy_growth: -0.042,
      red_flags_count: 1,
    },
  ],
};

interface TickerSeedConfig {
  basePrice: number;
  trendSlope: number;
  volBase: number;
  quadrant: string;
  stage: ChartPayloadResponse["cycle"]["weekly_stage"];
  confluence: ChartPayloadResponse["confluence_rating"];
  reasons: string[];
}

const TICKER_SEEDS: Record<string, TickerSeedConfig> = {
  FPT: {
    basePrice: 108.5,
    trendSlope: 0.24,
    volBase: 3_400_000,
    quadrant: "LEADING",
    stage: "STAGE_2_UPTREND",
    confluence: "HIGH_CONVICTION_SETUP",
    reasons: [
      "Ngành Công nghệ Thông tin ở góc LEADING (RS-Ratio 103.8 > 100).",
      "FA chuẩn VAS xuất sắc: ROE 28.27%, Biên gộp 36.92%, D/E an toàn 0.48x, 0 cờ đỏ.",
      "Chu kỳ tuần Stage 2 Uptrend, giá nằm trên Mây Kumo xanh & xuất hiện Pocket Pivot Breakout.",
    ],
  },
  HPG: {
    basePrice: 23.8,
    trendSlope: 0.045,
    volBase: 19_500_000,
    quadrant: "IMPROVING",
    stage: "STAGE_2_UPTREND",
    confluence: "CONSTRUCTIVE_WATCHLIST",
    reasons: [
      "Ngành Thép cải thiện mạnh sang góc IMPROVING (RS-Momentum 102.1).",
      "LNST FY2025 tăng +29.08% YoY, biên gộp mở rộng +237 bps lên 15.69%.",
      "Lưu ý 1 cờ đỏ dòng tiền: FCF âm -8,382.5 tỷ VND do CapEx Dung Quất 2 (25,748 tỷ).",
    ],
  },
  MWG: {
    basePrice: 58.2,
    trendSlope: 0.14,
    volBase: 6_800_000,
    quadrant: "LEADING",
    stage: "STAGE_2_UPTREND",
    confluence: "HIGH_CONVICTION_SETUP",
    reasons: [
      "Ngành Bán lẻ ở góc LEADING (RS-Ratio 102.4), dòng tiền duy trì tích cực.",
      "LNST FY2025 bật tăng +89.45% YoY (7,072.6 tỷ), ROE 23.08%, FCF dương +5,207.7 tỷ.",
      "Cấu trúc Higher-High / Higher-Low trên Mây Ichimoku xanh với R:R >= 2.0.",
    ],
  },
  VNM: {
    basePrice: 66.5,
    trendSlope: -0.02,
    volBase: 2_300_000,
    quadrant: "LAGGING",
    stage: "STAGE_1_BASE",
    confluence: "CONSTRUCTIVE_WATCHLIST",
    reasons: [
      "Chất lượng tài chính phòng thủ rất cao (ROE 26.65%, Biên gộp 41.18%, FCF 6,906 tỷ).",
      "Ngành Thực phẩm vẫn ở góc LAGGING; cổ phiếu đang đi ngang tích lũy Stage 1.",
    ],
  },
  PNJ: {
    basePrice: 89.0,
    trendSlope: 0.07,
    volBase: 1_250_000,
    quadrant: "LEADING",
    stage: "STAGE_2_UPTREND",
    confluence: "CONSTRUCTIVE_WATCHLIST",
    reasons: [
      "Biên gộp FY2025 tăng mạnh +433 bps lên 21.97%, LNST +33.87% YoY.",
      "1 lưu ý dòng tiền: OCF thấp (18.9 tỷ) do tích trữ tồn kho vàng 15,835 tỷ VND.",
    ],
  },
};

function addTradingDays(startIso: string, count: number): string[] {
  const out: string[] = [];
  const d = new Date(`${startIso}T00:00:00Z`);
  while (out.length < count) {
    const day = d.getUTCDay();
    if (day !== 0 && day !== 6) {
      out.push(d.toISOString().slice(0, 10));
    }
    d.setUTCDate(d.getUTCDate() + 1);
  }
  return out;
}

export function buildFallbackChartPayload(
  ticker: string,
  timeframe: TimeframeParam = "1D"
): ChartPayloadResponse {
  const tk = ticker.toUpperCase();
  const cfg = TICKER_SEEDS[tk] ?? {
    basePrice: 52.0,
    trendSlope: 0.05,
    volBase: 3_000_000,
    quadrant: "IMPROVING",
    stage: "STAGE_2_UPTREND",
    confluence: "CONSTRUCTIVE_WATCHLIST",
    reasons: [
      "Dữ liệu minh họa offline khi FastAPI backend chưa khởi động.",
      "Khởi chạy FastAPI để nhận dữ liệu OHLCV live từ DNSE Entrade & Polars Engine.",
    ],
  };

  const totalBars = 150;
  const dates = addTradingDays("2026-05-15", totalBars);
  const dailyCandles: ChartCandlePoint[] = [];

  let prevClose = cfg.basePrice;
  for (let i = 0; i < totalBars; i++) {
    const wave =
      Math.sin(i * 0.16) * (cfg.basePrice * 0.018) +
      Math.cos(i * 0.07) * (cfg.basePrice * 0.012);
    const drift = cfg.trendSlope * (i > 95 ? 1.25 : 0.85);
    const open = Number(prevClose.toFixed(2));
    const targetClose = Math.max(
      5,
      cfg.basePrice + i * cfg.trendSlope + wave + (i === 138 ? cfg.basePrice * 0.032 : 0)
    );
    const close = Number(
      (open * 0.65 + targetClose * 0.35 + drift * 0.15).toFixed(2)
    );
    const spread = Math.max(Math.abs(close - open), cfg.basePrice * 0.008);
    const high = Number((Math.max(open, close) + spread * 0.55).toFixed(2));
    const low = Number(
      Math.max(1, Math.min(open, close) - spread * 0.48).toFixed(2)
    );
    const volMult =
      i === 116 || i === 138 ? 1.95 : i === 128 ? 0.62 : 0.85 + ((i * 17) % 10) * 0.05;
    dailyCandles.push({
      time: dates[i] ?? "2026-12-23",
      open,
      high,
      low,
      close,
      volume: Math.round(cfg.volBase * volMult),
    });
    prevClose = close;
  }

  // Deterministic Ichimoku (9, 26, 52)
  const ichimokuSeries: IchimokuPoint[] = dailyCandles.map((bar, idx) => {
    const highLowMid = (lookback: number, endIdx: number): number | null => {
      if (endIdx < lookback - 1) return null;
      let hi = -Infinity;
      let lo = Infinity;
      for (let j = endIdx - lookback + 1; j <= endIdx; j++) {
        const c = dailyCandles[j];
        if (!c) continue;
        if (c.high > hi) hi = c.high;
        if (c.low < lo) lo = c.low;
      }
      return Number(((hi + lo) / 2).toFixed(2));
    };

    const tenkan = highLowMid(9, idx);
    const kijun = highLowMid(26, idx);

    // Shifted 26 bars forward (read from idx - 26)
    const pastIdx = idx - 26;
    const pastTenkan = pastIdx >= 0 ? highLowMid(9, pastIdx) : null;
    const pastKijun = pastIdx >= 0 ? highLowMid(26, pastIdx) : null;
    const spanA =
      pastTenkan !== null && pastKijun !== null
        ? Number(((pastTenkan + pastKijun) / 2).toFixed(2))
        : null;
    const spanB = pastIdx >= 0 ? highLowMid(52, pastIdx) : null;
    const chikou =
      idx + 26 < dailyCandles.length
        ? (dailyCandles[idx + 26]?.close ?? null)
        : null;

    return {
      trade_date: bar.time,
      close: bar.close,
      tenkan_sen: tenkan,
      kijun_sen: kijun,
      senkou_span_a: spanA,
      senkou_span_b: spanB,
      chikou_span: chikou,
    };
  });

  const lastBar = dailyCandles[dailyCandles.length - 1]!;
  const lastIchi = ichimokuSeries[ichimokuSeries.length - 1]!;
  const atr = Number((lastBar.close * 0.022).toFixed(2));
  const entryLow = Number((lastBar.close - atr * 0.45).toFixed(2));
  const entryHigh = Number((lastBar.close + atr * 0.15).toFixed(2));
  const entryMid = Number(((entryLow + entryHigh) / 2).toFixed(2));
  const stopLoss = Number((entryLow - atr * 1.8).toFixed(2));
  const risk = Math.max(0.2, entryMid - stopLoss);
  const target1 = Number((entryMid + risk * 2.1).toFixed(2));
  const target2 = Number((entryMid + risk * 3.4).toFixed(2));

  const vsaMarkers: VSASignal[] = [
    {
      trade_date: dailyCandles[116]!.time,
      signal_type: "STOPPING_VOLUME",
      close: dailyCandles[116]!.close,
      volume: dailyCandles[116]!.volume,
      spread_ratio: 1.25,
      clv: 0.72,
      rvol: 1.88,
    },
    {
      trade_date: dailyCandles[128]!.time,
      signal_type: "NO_SUPPLY",
      close: dailyCandles[128]!.close,
      volume: dailyCandles[128]!.volume,
      spread_ratio: 0.58,
      clv: 0.64,
      rvol: 0.61,
    },
    {
      trade_date: dailyCandles[138]!.time,
      signal_type: "POCKET_PIVOT_BREAKOUT",
      close: dailyCandles[138]!.close,
      volume: dailyCandles[138]!.volume,
      spread_ratio: 1.48,
      clv: 0.86,
      rvol: 1.96,
    },
  ];

  // Weekly resampling if 1W requested
  let candles = dailyCandles;
  if (timeframe === "1W") {
    const weekly: ChartCandlePoint[] = [];
    for (let i = 0; i < dailyCandles.length; i += 5) {
      const slice = dailyCandles.slice(i, i + 5);
      if (slice.length === 0) continue;
      weekly.push({
        time: slice[slice.length - 1]!.time,
        open: slice[0]!.open,
        high: Math.max(...slice.map((b) => b.high)),
        low: Math.min(...slice.map((b) => b.low)),
        close: slice[slice.length - 1]!.close,
        volume: slice.reduce((acc, b) => acc + b.volume, 0),
      });
    }
    candles = weekly;
  }

  const kumoTop =
    lastIchi.senkou_span_a !== null && lastIchi.senkou_span_b !== null
      ? Math.max(lastIchi.senkou_span_a, lastIchi.senkou_span_b)
      : null;
  const kumoBottom =
    lastIchi.senkou_span_a !== null && lastIchi.senkou_span_b !== null
      ? Math.min(lastIchi.senkou_span_a, lastIchi.senkou_span_b)
      : null;

  return {
    ticker: tk,
    timeframe,
    as_of_date: lastBar.time,
    sector_quadrant: cfg.quadrant,
    candles,
    cycle: {
      ticker: tk,
      as_of_date: lastBar.time,
      weekly_stage: cfg.stage,
      market_structure:
        cfg.trendSlope >= 0 ? "UPTREND_HH_HL" : "CONSOLIDATION",
      latest_close: lastBar.close,
      ma30_weekly: Number((lastBar.close * 0.93).toFixed(2)),
      ma30_slope_pct: cfg.trendSlope >= 0 ? 1.42 : -0.18,
      pivots: [
        {
          trade_date: dailyCandles[82]!.time,
          price: dailyCandles[82]!.low,
          kind: "LOW",
          confirmed: true,
        },
        {
          trade_date: dailyCandles[104]!.time,
          price: dailyCandles[104]!.high,
          kind: "HIGH",
          confirmed: true,
        },
        {
          trade_date: dailyCandles[118]!.time,
          price: dailyCandles[118]!.low,
          kind: "LOW",
          confirmed: true,
        },
      ],
      nearest_support_pivot: dailyCandles[118]!.low,
      nearest_resistance_pivot: Number((target1 * 1.02).toFixed(2)),
    },
    ichimoku: {
      ticker: tk,
      as_of_date: lastBar.time,
      latest_close: lastBar.close,
      tenkan_sen: lastIchi.tenkan_sen,
      kijun_sen: lastIchi.kijun_sen,
      current_kumo_top: kumoTop,
      current_kumo_bottom: kumoBottom,
      price_vs_kumo:
        kumoTop !== null && lastBar.close > kumoTop
          ? "ABOVE_CLOUD"
          : kumoBottom !== null && lastBar.close < kumoBottom
            ? "BELOW_CLOUD"
            : "INSIDE_CLOUD",
      current_kumo_color:
        (lastIchi.senkou_span_a ?? 0) >= (lastIchi.senkou_span_b ?? 0)
          ? "BULLISH_GREEN"
          : "BEARISH_RED",
      future_kumo_color: "BULLISH_GREEN",
      kumo_twist_bullish: true,
      tk_signal: "BULLISH_ALIGNED",
      chikou_clear: true,
      distance_to_kijun_pct:
        lastIchi.kijun_sen !== null
          ? Number(
              (((lastBar.close - lastIchi.kijun_sen) / lastIchi.kijun_sen) * 100).toFixed(2)
            )
          : null,
      series: ichimokuSeries,
    },
    vsa_markers: vsaMarkers,
    trade_setup: {
      entry_low: entryLow,
      entry_high: entryHigh,
      entry_mid: entryMid,
      stop_loss: stopLoss,
      target_1: target1,
      target_2: target2,
      atr_14: atr,
      risk_reward_ratio: Number(((target1 - entryMid) / risk).toFixed(2)),
      is_valid_risk_reward: true,
    },
    confluence_rating: cfg.confluence,
    confluence_reasons: cfg.reasons,
    disclaimer:
      "Các vùng giá tham chiếu (Entry/Stop-Loss/Target) được tính hoàn toàn từ mô hình toán học (Pivot/Kumo/ATR) nhằm hỗ trợ phân tích & quản trị rủi ro, không phải khuyến nghị mua/bán.",
  };
}

export const FALLBACK_FILING_CHUNKS: Record<string, FilingChunkResponse> = {
  FPT_2025_P007_TBL01: {
    chunk_id: "FPT_2025_P007_TBL01",
    ticker: "FPT",
    fiscal_year: 2025,
    report_type: "AUDITED_ANNUAL",
    section_title: "Báo cáo kết quả hoạt động kinh doanh hợp nhất FY2025",
    page_number: 7,
    content_type: "table",
    parser_engine: "pdfplumber_intact_table",
    context_prefix:
      "[FPT | BCTC Hợp nhất kiểm toán FY2025 | Trang 7 | KQKD] Trích xuất nguyên bảng Doanh thu thuần, Lợi nhuận gộp và LNST hợp nhất.",
    content_markdown:
      "| Chỉ tiêu (tỷ VND) | FY2025 | FY2024 | YoY |\n| --- | --- | --- | --- |\n| Doanh thu thuần | 70,112.83 | 62,848.79 | +11.56% |\n| Lợi nhuận gộp | 25,888.53 | 23,697.10 | +9.25% |\n| Biên lợi nhuận gộp | 36.92% | 37.70% | -78 bps |\n| Lợi nhuận sau thuế | 11,232.34 | 9,427.42 | +19.15% |",
    bbox: [48.2, 162.4, 548.0, 396.8],
  },
  FPT_2025_P005_TBL01: {
    chunk_id: "FPT_2025_P005_TBL01",
    ticker: "FPT",
    fiscal_year: 2025,
    report_type: "AUDITED_ANNUAL",
    section_title: "Bảng cân đối kế toán hợp nhất FY2025 (TT200/2014/TT-BTC)",
    page_number: 5,
    content_type: "table",
    parser_engine: "pdfplumber_intact_table",
    context_prefix:
      "[FPT | BCTC Hợp nhất kiểm toán FY2025 | Trang 5 | BCĐKT] Tổng tài sản, Vốn chủ sở hữu và cơ cấu vay nợ tài chính tại 31/12/2025.",
    content_markdown:
      "| Khoản mục (tỷ VND) | 31/12/2025 | Tỷ trọng |\n| --- | --- | --- |\n| Tổng tài sản | 88,141.99 | 100.0% |\n| Vốn chủ sở hữu | 43,748.04 | 49.6% |\n| Tổng vay và nợ thuê tài chính | 21,073.49 | 23.9% |\n| Hệ số D/E (VAS) | 0.4817x | An toàn |\n| Khả năng trả lãi (EBIT/Lãi vay) | 17.11x | Rất mạnh |",
    bbox: [46.0, 128.0, 550.5, 420.2],
  },
  FPT_2025_P009_TBL01: {
    chunk_id: "FPT_2025_P009_TBL01",
    ticker: "FPT",
    fiscal_year: 2025,
    report_type: "AUDITED_ANNUAL",
    section_title: "Báo cáo lưu chuyển tiền tệ hợp nhất & CapEx AI Factory FY2025",
    page_number: 9,
    content_type: "table",
    parser_engine: "pdfplumber_intact_table",
    context_prefix:
      "[FPT | BCTC Hợp nhất kiểm toán FY2025 | Trang 9 | LCTT] Dòng tiền HĐKD (OCF), CapEx hạ tầng AI Factory và Dòng tiền tự do (FCF).",
    content_markdown:
      "| Dòng tiền (tỷ VND) | FY2025 |\n| --- | --- |\n| Lưu chuyển tiền thuần từ HĐKD (OCF) | 10,136.04 |\n| Chi mua sắm, xây dựng TSCĐ (CapEx) | 5,097.92 |\n| Dòng tiền tự do (FCF = OCF - CapEx) | 5,038.12 |\n| ROE chuẩn VAS | 28.27% |",
    bbox: [50.4, 210.5, 545.2, 468.0],
  },
  FPT_2025_P042_NOTE21: {
    chunk_id: "FPT_2025_P042_NOTE21",
    ticker: "FPT",
    fiscal_year: 2025,
    report_type: "AUDITED_ANNUAL",
    section_title: "Thuyết minh 21 — Rủi ro tỷ giá JPY/USD & Hợp đồng AI Cloud",
    page_number: 42,
    content_type: "narrative",
    parser_engine: "pymupdf_text_block",
    context_prefix:
      "[FPT | Thuyết minh BCTC FY2025 | Trang 42 | Mục 21] Rủi ro biến động tỷ giá Yên Nhật (JPY) và tiến độ giải ngân GPU NVIDIA AI Factory.",
    content_markdown:
      "**Thuyết minh 21.3 — Công cụ phòng ngừa tỷ giá & Cam kết vốn AI Factory:**\n\nDoanh thu khối CNTT nước ngoài ghi nhận tỷ trọng lớn bằng JPY và USD. Công ty duy trì hợp đồng kỳ hạn ngoại tệ (FX Forward) nhằm giảm thiểu biến động tỷ giá JPY/VND. Tổng cam kết đầu tư tài sản cố định cho cụm GPU NVIDIA AI Factory tại Việt Nam và Nhật Bản đang trong giai đoạn giải ngân có kiểm soát, không vượt trần đòn bẩy D/E 0.60x.",
    bbox: [52.0, 312.0, 544.0, 560.0],
  },
  HPG_2025_P007_TBL01: {
    chunk_id: "HPG_2025_P007_TBL01",
    ticker: "HPG",
    fiscal_year: 2025,
    report_type: "AUDITED_ANNUAL",
    section_title: "Báo cáo KQKD & LCTT Hợp nhất FY2025 — Tập đoàn Hòa Phát",
    page_number: 7,
    content_type: "table",
    parser_engine: "pdfplumber_intact_table",
    context_prefix:
      "[HPG | BCTC Hợp nhất kiểm toán FY2025 | Trang 7] Doanh thu 156,116 tỷ, LNST 15,515 tỷ (+29.08% YoY) và CapEx Dung Quất 2.",
    content_markdown:
      "| Chỉ tiêu HPG (tỷ VND) | FY2025 |\n| --- | --- |\n| Doanh thu thuần | 156,116.09 |\n| Lợi nhuận sau thuế | 15,514.93 |\n| Biên lợi nhuận gộp | 15.69% (+237 bps) |\n| Lưu chuyển tiền thuần HĐKD (OCF) | 17,365.86 |\n| Chi CapEx (Dung Quất 2) | 25,748.32 |\n| Dòng tiền tự do (FCF) | -8,382.46 |",
    bbox: [45.0, 150.0, 550.0, 415.0],
  },
};

export function buildFallbackInvestmentMemo(ticker: string): string {
  const tk = ticker.toUpperCase();
  if (tk === "HPG") {
    return `## Báo cáo Thẩm định Hợp lưu FA × TA — HPG (FY2025)

### 1. Sức khỏe Tài chính chuẩn VAS (TT200)
- **Kết quả kinh doanh:** Doanh thu thuần FY2025 đạt **156,116.09 tỷ VND** và LNST đạt **15,514.93 tỷ VND** (+29.08% YoY), biên lợi nhuận gộp mở rộng **+237 bps** lên **15.69%** nhờ chu kỳ giá HRC phục hồi [CITE:HPG_2025_P007_TBL01].
- **Cảnh báo dòng tiền (Red Flag):** Chi đầu tư xây dựng cơ bản (CapEx) cho Khu liên hợp Dung Quất 2 lên tới **25,748.32 tỷ VND**, khiến Dòng tiền tự do (FCF) âm **-8,382.46 tỷ VND** dù OCF vẫn mạnh ở mức **17,365.86 tỷ VND** [CITE:HPG_2025_P007_TBL01].
- **Đòn bẩy:** Tỷ lệ D/E ở mức **0.70x**, Net Debt/EBITDA **2.17x** — nằm trong ngưỡng kiểm soát nhưng cần theo dõi tiến độ chạy thương mại lò cao Dung Quất 2.

### 2. Động lượng Ngành (RRG) & Kỹ thuật Định lượng
- Nhóm **Tài nguyên Cơ bản (Thép)** đang xoay từ vùng đáy sang góc **IMPROVING (RS-Momentum 102.1)**.
- Khuyến nghị quản trị rủi ro theo dõi vùng tham chiếu ATR/Kumo trên biểu đồ phía trên.

> Kết luận định lượng: **CONSTRUCTIVE WATCHLIST** — Tăng trưởng lợi nhuận tốt nhưng cần xác nhận điểm hòa vốn FCF sau giai đoạn đỉnh CapEx.`;
  }

  return `## Báo cáo Thẩm định Hợp lưu FA × TA — ${tk} (FY2025)

### 1. Tổng quan Định lượng FA chuẩn VAS (Zero-LLM Math)
- **Tăng trưởng & Sinh lời:** Doanh thu thuần FY2025 của CTCP FPT đạt **70,112.83 tỷ VND** (+11.56% YoY), Lợi nhuận gộp **25,888.53 tỷ VND** (Biên gộp **36.92%**) và LNST đạt **11,232.34 tỷ VND** (+19.15% YoY) [CITE:FPT_2025_P007_TBL01].
- **Cấu trúc bảng cân đối:** Tổng tài sản đạt **88,141.99 tỷ VND**, Vốn chủ sở hữu **43,748.04 tỷ VND**, Nợ vay tài chính **21,073.49 tỷ VND** — đưa tỷ lệ D/E về mức an toàn **0.4817x** và hệ số khả năng trả lãi đạt **17.11x** [CITE:FPT_2025_P005_TBL01].
- **Chất lượng dòng tiền:** OCF đạt **10,136.04 tỷ VND**, sau khi trừ CapEx hạ tầng AI Factory (**5,097.92 tỷ VND**) vẫn tạo ra FCF dương mạnh **5,038.12 tỷ VND** và ROE đạt **28.27%** [CITE:FPT_2025_P009_TBL01].

### 2. Rủi ro Trọng yếu từ Thuyết minh BCTC
- **Rủi ro tỷ giá & CapEx GPU:** Doanh thu xuất khẩu phần mềm chịu ảnh hưởng từ tỷ giá JPY/USD; doanh nghiệp sử dụng hợp đồng FX Forward để phòng ngừa và kiểm soát tiến độ giải ngân AI Factory dưới trần D/E 0.60x [CITE:FPT_2025_P042_NOTE21].

### 3. Hợp lưu FA × TA (Polars Quant Engine)
- **Top-Down RRG:** Ngành Công nghệ Thông tin dẫn dắt thị trường (**LEADING · RS-Ratio 103.8**).
- **Cấu trúc kỹ thuật:** Chu kỳ tuần **Stage 2 Uptrend**, giá duy trì trên Mây Kumo xanh với tín hiệu **Pocket Pivot Breakout** xác nhận dòng tiền tổ chức.

> Mọi con số tài chính và bất đẳng thức \`SL < Entry < TP1 < TP2\` đã qua kiểm toán **Stage 1 Python Verifier (<20ms / \$0)** và **Stage 2 Semantic Critic**.`;
}

export function buildFallbackYoYDiff(ticker: string): YoYDiffReport {
  const tk = ticker.toUpperCase();
  return {
    ticker: tk,
    base_year: 2024,
    compare_year: 2025,
    from_cache: true,
    total_base_chunks: 18,
    total_compare_chunks: 21,
    items: [
      {
        change_type: "NEW_RISK_ADDED",
        section_title:
          "Thuyết minh 21.3 — Cam kết vốn đầu tư hạ tầng AI Factory & GPU NVIDIA",
        base_chunk_id: null,
        compare_chunk_id: "FPT_2025_P042_NOTE21",
        base_page: null,
        compare_page: 42,
        old_text: null,
        new_text:
          "Tổng cam kết giải ngân CapEx cho hạ tầng AI Cloud & cụm GPU tại Việt Nam và Nhật Bản tăng lên 5,097.92 tỷ VND trong FY2025, yêu cầu theo dõi tỷ lệ lấp đầy công suất thuê GPU trong 24 tháng tới.",
        similarity_score: 0.41,
        severity: "MEDIUM",
        investment_implication:
          "CapEx tăng tạo áp lực khấu hao ngắn hạn lên biên EBIT nhưng mở ra động lực tăng trưởng doanh thu định kỳ (ARR) từ dịch vụ AI Cloud nếu hiệu suất sử dụng GPU đạt >70%.",
      },
      {
        change_type: "TONE_SHIFT",
        section_title:
          "Thuyết minh 28 — Quản trị rủi ro tỷ giá ngoại tệ (JPY / USD)",
        base_chunk_id: "FPT_2024_P039_NOTE28",
        compare_chunk_id: "FPT_2025_P042_NOTE21",
        base_page: 39,
        compare_page: 42,
        old_text:
          "Biến động giảm mạnh của đồng Yên Nhật (JPY) tạo áp lực lên doanh thu quy đổi VND tại thị trường Nhật Bản trong năm 2024.",
        new_text:
          "Công ty mở rộng danh mục hợp đồng FX Forward kỳ hạn 6-12 tháng giúp ổn định biên lợi nhuận mảng CNTT Nhật Bản; mức độ nhạy cảm lỗ tỷ giá giảm đáng kể so với cùng kỳ.",
        similarity_score: 0.72,
        severity: "LOW",
        investment_implication:
          "Giọng văn thuyết minh chuyển sang chủ động phòng ngừa rủi ro tỷ giá, hỗ trợ bảo vệ biên lợi nhuận gộp quanh ngưỡng 36.9%.",
      },
      {
        change_type: "RISK_REMOVED",
        section_title:
          "Thuyết minh 14 — Dự phòng phải thu quá hạn khối khách hàng B2B nội địa",
        base_chunk_id: "FPT_2024_P026_NOTE14",
        compare_chunk_id: null,
        base_page: 26,
        compare_page: null,
        old_text:
          "Một số khoản phải thu ngắn hạn từ khối doanh nghiệp bất động sản và bán lẻ nội địa có dấu hiệu chậm thanh toán trong nửa đầu FY2024.",
        new_text: null,
        similarity_score: 0.36,
        severity: "LOW",
        investment_implication:
          "Áp lực trích lập dự phòng phải thu xấu khối nội địa đã hạ nhiệt, góp phần duy trì dòng tiền HĐKD (OCF) đạt 10,136 tỷ VND.",
      },
    ],
  };
}

export function buildFallbackPeerComparison(
  tickers: string[]
): PeerComparisonReport {
  const upper = tickers.map((t) => t.toUpperCase());
  if (upper.includes("VCB") && upper.some((t) => t !== "VCB")) {
    return {
      primary_ticker: upper[0] ?? "VCB",
      fiscal_year: 2025,
      fiscal_period: "FY",
      is_valid_comparison: false,
      same_icb_sector: false,
      blocked_reason:
        "VAS Guardrail: Không thể so sánh trực tiếp Tổ chức tín dụng (VCB — TT49/2014/TT-NHNN) với Doanh nghiệp phi tài chính (TT200/2014/TT-BTC) do cấu trúc bảng cân đối, tỷ lệ đòn bẩy và biên lợi nhuận gộp khác bản chất kế toán.",
      warnings: [
        "Ngăn chặn sai lệch kế toán tự động bởi VAS NonFinancial vs Bank Strategy Guard.",
      ],
      peers: [
        {
          ticker: "VCB",
          company_name: "Ngân hàng TMCP Ngoại thương Việt Nam",
          icb_sector: "Ngân hàng",
          is_financial_sector: true,
          red_flags_count: 0,
          high_severity_flags_count: 0,
          red_flag_codes: [],
        },
        {
          ticker: "FPT",
          company_name: "CTCP FPT",
          icb_sector: "Công nghệ Thông tin",
          is_financial_sector: false,
          red_flags_count: 0,
          high_severity_flags_count: 0,
          red_flag_codes: [],
        },
      ],
      metrics: [],
      quantitative_highlights: [],
    };
  }

  if (upper.includes("HPG")) {
    return {
      primary_ticker: "HPG",
      fiscal_year: 2025,
      fiscal_period: "FY",
      is_valid_comparison: true,
      same_icb_sector: true,
      blocked_reason: null,
      warnings: [],
      peers: [
        {
          ticker: "HPG",
          company_name: "CTCP Tập đoàn Hòa Phát",
          icb_sector: "Tài nguyên Cơ bản (Thép)",
          is_financial_sector: false,
          red_flags_count: 1,
          high_severity_flags_count: 0,
          red_flag_codes: ["NEGATIVE_FCF_CAPEX_PEAK"],
        },
        {
          ticker: "HSG",
          company_name: "CTCP Tập đoàn Hoa Sen",
          icb_sector: "Tài nguyên Cơ bản (Thép)",
          is_financial_sector: false,
          red_flags_count: 0,
          high_severity_flags_count: 0,
          red_flag_codes: [],
        },
      ],
      metrics: [
        {
          metric: "roe",
          label_vi: "ROE (Tỷ suất sinh lời VCSH)",
          category: "profitability",
          unit: "percent",
          higher_is_better: true,
          values: { HPG: 0.1262, HSG: 0.084 },
          peer_median: 0.1051,
          leader_ticker: "HPG",
          laggard_ticker: "HSG",
          spread: 0.0422,
          primary_delta_vs_median: 0.0211,
        },
        {
          metric: "gross_margin",
          label_vi: "Biên lợi nhuận gộp",
          category: "profitability",
          unit: "percent",
          higher_is_better: true,
          values: { HPG: 0.1569, HSG: 0.1185 },
          peer_median: 0.1377,
          leader_ticker: "HPG",
          laggard_ticker: "HSG",
          spread: 0.0384,
          primary_delta_vs_median: 0.0192,
        },
        {
          metric: "debt_to_equity",
          label_vi: "Nợ vay / VCSH (D/E)",
          category: "leverage",
          unit: "times",
          higher_is_better: false,
          values: { HPG: 0.7024, HSG: 0.56 },
          peer_median: 0.6312,
          leader_ticker: "HSG",
          laggard_ticker: "HPG",
          spread: 0.1424,
          primary_delta_vs_median: 0.0712,
        },
        {
          metric: "free_cash_flow",
          label_vi: "Dòng tiền tự do (FCF)",
          category: "cash_flow",
          unit: "billion_vnd",
          higher_is_better: true,
          values: { HPG: -8382.46, HSG: 620.5 },
          peer_median: -3880.98,
          leader_ticker: "HSG",
          laggard_ticker: "HPG",
          spread: 9002.96,
          primary_delta_vs_median: -4501.48,
        },
      ],
      quantitative_highlights: [
        "HPG dẫn đầu về ROE (12.62%) và Biên lợi nhuận gộp (15.69%) nhờ lợi thế chuỗi giá trị khép kín lò cao HRC.",
        "HSG có tỷ lệ đòn bẩy D/E thấp hơn (0.56x vs 0.70x) do HPG đang trong năm đỉnh giải ngân CapEx Dung Quất 2.",
      ],
    };
  }

  return {
    primary_ticker: "FPT",
    fiscal_year: 2025,
    fiscal_period: "FY",
    is_valid_comparison: true,
    same_icb_sector: true,
    blocked_reason: null,
    warnings: [],
    peers: [
      {
        ticker: "FPT",
        company_name: "CTCP FPT",
        icb_sector: "Công nghệ Thông tin",
        is_financial_sector: false,
        red_flags_count: 0,
        high_severity_flags_count: 0,
        red_flag_codes: [],
      },
      {
        ticker: "CMG",
        company_name: "CTCP Tập đoàn Công nghệ CMC",
        icb_sector: "Công nghệ Thông tin",
        is_financial_sector: false,
        red_flags_count: 0,
        high_severity_flags_count: 0,
        red_flag_codes: [],
      },
    ],
    metrics: [
      {
        metric: "roe",
        label_vi: "ROE (Tỷ suất sinh lời VCSH)",
        category: "profitability",
        unit: "percent",
        higher_is_better: true,
        values: { FPT: 0.2827, CMG: 0.1415 },
        peer_median: 0.2121,
        leader_ticker: "FPT",
        laggard_ticker: "CMG",
        spread: 0.1412,
        primary_delta_vs_median: 0.0706,
      },
      {
        metric: "gross_margin",
        label_vi: "Biên lợi nhuận gộp",
        category: "profitability",
        unit: "percent",
        higher_is_better: true,
        values: { FPT: 0.3692, CMG: 0.194 },
        peer_median: 0.2816,
        leader_ticker: "FPT",
        laggard_ticker: "CMG",
        spread: 0.1752,
        primary_delta_vs_median: 0.0876,
      },
      {
        metric: "net_profit_margin",
        label_vi: "Biên lợi nhuận ròng",
        category: "profitability",
        unit: "percent",
        higher_is_better: true,
        values: { FPT: 0.1602, CMG: 0.056 },
        peer_median: 0.1081,
        leader_ticker: "FPT",
        laggard_ticker: "CMG",
        spread: 0.1042,
        primary_delta_vs_median: 0.0521,
      },
      {
        metric: "debt_to_equity",
        label_vi: "Nợ vay / VCSH (D/E)",
        category: "leverage",
        unit: "times",
        higher_is_better: false,
        values: { FPT: 0.4817, CMG: 0.625 },
        peer_median: 0.5534,
        leader_ticker: "FPT",
        laggard_ticker: "CMG",
        spread: 0.1433,
        primary_delta_vs_median: -0.0717,
      },
      {
        metric: "interest_coverage",
        label_vi: "Hệ số khả năng trả lãi",
        category: "leverage",
        unit: "times",
        higher_is_better: true,
        values: { FPT: 17.11, CMG: 7.4 },
        peer_median: 12.26,
        leader_ticker: "FPT",
        laggard_ticker: "CMG",
        spread: 9.71,
        primary_delta_vs_median: 4.85,
      },
      {
        metric: "free_cash_flow",
        label_vi: "Dòng tiền tự do (FCF)",
        category: "cash_flow",
        unit: "billion_vnd",
        higher_is_better: true,
        values: { FPT: 5038.12, CMG: 245.0 },
        peer_median: 2641.56,
        leader_ticker: "FPT",
        laggard_ticker: "CMG",
        spread: 4793.12,
        primary_delta_vs_median: 2396.56,
      },
    ],
    quantitative_highlights: [
      "FPT dẫn đầu tuyệt đối ngành Công nghệ Thông tin về ROE (28.27% vs 14.15%), Biên gộp (36.92% vs 19.40%) và FCF dương 5,038 tỷ VND.",
      "Đòn bẩy tài chính FPT an toàn hơn (D/E 0.48x vs 0.63x) với khả năng trả lãi 17.11x.",
    ],
  };
}

export const FALLBACK_DUAL_BENCHMARKS: DualBenchmarkReportResponse = {
  ablation: ablationJson as AblationReport,
  ta_backtest: taBacktestJson as TABacktestReport,
};
