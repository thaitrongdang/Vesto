"use client";

import React, { useMemo, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  Building2,
  Filter,
  Search,
  ShieldAlert,
  TrendingUp,
  X,
} from "lucide-react";
import {
  formatPct,
  formatRatio,
  getQuadrantMeta,
} from "@/lib/format";
import type {
  RRGTrailPoint,
  ScreenerItem,
  SectorRRGItem,
} from "@/lib/types";

interface SectorRRGTabProps {
  snapshotDate: string | null;
  sectors: SectorRRGItem[];
  screenerItems: ScreenerItem[];
  selectedSector: string | null;
  onSelectSector: (sector: string | null) => void;
  onAnalyzeTicker: (ticker: string) => void;
  isLoading: boolean;
}

const SVG_W = 560;
const SVG_H = 396;
const PAD_X = 48;
const PAD_Y = 44;

function normalizeTrail(
  trail: RRGTrailPoint[],
  currentX: number,
  currentY: number
): [number, number][] {
  const pts: [number, number][] = [];
  for (const pt of trail) {
    if (Array.isArray(pt) && pt.length >= 2) {
      pts.push([Number(pt[0]), Number(pt[1])]);
    } else if (pt && typeof pt === "object" && "rs_ratio" in pt) {
      pts.push([Number(pt.rs_ratio), Number(pt.rs_momentum)]);
    }
  }
  const last = pts[pts.length - 1];
  if (
    !last ||
    Math.abs(last[0] - currentX) > 0.01 ||
    Math.abs(last[1] - currentY) > 0.01
  ) {
    pts.push([currentX, currentY]);
  }
  return pts;
}

function shortenSvgLabel(name: string): string {
  if (name.length <= 20) return name;
  return name
    .replace("Hàng hóa không thiết yếu", "Hàng không thiết yếu")
    .replace("Tài nguyên Cơ bản (Thép)", "Tài nguyên (Thép)");
}

export function SectorRRGTab({
  snapshotDate,
  sectors,
  screenerItems,
  selectedSector,
  onSelectSector,
  onAnalyzeTicker,
  isLoading,
}: SectorRRGTabProps) {
  const [searchQuery, setSearchQuery] = useState("");
  const [hoveredSector, setHoveredSector] = useState<string | null>(null);

  const filteredStocks = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return screenerItems.filter((item) => {
      if (selectedSector && item.icb_sector !== selectedSector) return false;
      if (!q) return true;
      return (
        item.ticker.toLowerCase().includes(q) ||
        item.name.toLowerCase().includes(q) ||
        item.icb_sector.toLowerCase().includes(q)
      );
    });
  }, [screenerItems, selectedSector, searchQuery]);

  // Dynamic symmetric domain centered at (100, 100) so no sector ever clamps or clips
  const rrgLayout = useMemo(() => {
    let maxDevX = 5;
    let maxDevY = 5;
    const trailsBySector = new Map<string, [number, number][]>();

    for (const sec of sectors) {
      const pts = normalizeTrail(sec.trail_5w, sec.rs_ratio, sec.rs_momentum);
      trailsBySector.set(sec.icb_sector, pts);
      for (const [rx, ry] of pts) {
        maxDevX = Math.max(maxDevX, Math.abs(rx - 100));
        maxDevY = Math.max(maxDevY, Math.abs(ry - 100));
      }
    }

    const halfX = Math.max(6, Math.ceil(maxDevX) + 2);
    const halfY = Math.max(6, Math.ceil(maxDevY) + 2);
    const minX = 100 - halfX;
    const maxX = 100 + halfX;
    const minY = 100 - halfY;
    const maxY = 100 + halfY;

    const mapX = (val: number) =>
      PAD_X + ((val - minX) / (maxX - minX)) * (SVG_W - PAD_X * 2);
    const mapY = (val: number) =>
      SVG_H - PAD_Y - ((val - minY) / (maxY - minY)) * (SVG_H - PAD_Y * 2);

    const cx = mapX(100);
    const cy = mapY(100);

    // Deterministic label placement with vertical de-collision & inward anchoring
    const rawLabels = sectors.map((sec) => {
      const headX = mapX(sec.rs_ratio);
      const headY = mapY(sec.rs_momentum);
      const onRightSide = headX >= SVG_W - PAD_X - 130;
      const anchor: "start" | "end" = onRightSide ? "end" : "start";
      const labelX = onRightSide ? headX - 10 : headX + 10;
      const initialY = Math.max(
        PAD_Y + 28,
        Math.min(SVG_H - PAD_Y - 18, headY + (headY < PAD_Y + 46 ? 15 : -9))
      );
      return {
        sector: sec.icb_sector,
        anchor,
        labelX,
        labelY: initialY,
      };
    });

    // Separate overlapping labels within the same horizontal band
    rawLabels.sort((a, b) => a.labelY - b.labelY);
    for (let i = 1; i < rawLabels.length; i++) {
      const prev = rawLabels[i - 1]!;
      const curr = rawLabels[i]!;
      if (
        Math.abs(curr.labelX - prev.labelX) < 130 &&
        curr.labelY - prev.labelY < 14
      ) {
        curr.labelY = Math.min(SVG_H - PAD_Y - 18, prev.labelY + 14);
      }
    }

    const labelBySector = new Map(rawLabels.map((l) => [l.sector, l]));
    const tickStepX = Math.max(2, Math.round(halfX / 2));
    const tickStepY = Math.max(2, Math.round(halfY / 2));
    const xTicks = [100 - tickStepX, 100 + tickStepX];
    const yTicks = [100 - tickStepY, 100 + tickStepY];

    return {
      mapX,
      mapY,
      cx,
      cy,
      xTicks,
      yTicks,
      trailsBySector,
      labelBySector,
    };
  }, [sectors]);

  if (isLoading) {
    return (
      <div
        role="status"
        aria-busy="true"
        aria-label="Đang tải dữ liệu Radar Ngành RRG"
        className="grid grid-cols-1 gap-4 lg:grid-cols-12"
      >
        <div className="h-[480px] animate-pulse rounded border border-borderSubtle bg-surface lg:col-span-5" />
        <div className="h-[480px] animate-pulse rounded border border-borderSubtle bg-surface lg:col-span-7" />
      </div>
    );
  }

  const { mapX, mapY, cx, cy, xTicks, yTicks, trailsBySector, labelBySector } =
    rrgLayout;

  return (
    <section
      id="panel-rrg"
      role="tabpanel"
      aria-labelledby="tab-rrg"
      className="grid grid-cols-1 gap-4 lg:grid-cols-12"
    >
      {/* Left: Interactive Dynamic JdK Relative Rotation Graph */}
      <div className="flex flex-col rounded border border-borderSubtle bg-surface lg:col-span-5">
        <div className="flex items-center justify-between border-b border-borderSubtle px-4 py-3">
          <div>
            <h2 className="text-sm font-semibold text-inkPrimary">
              Radar Sức mạnh Ngành ICB (JdK RRG vs VN-Index)
            </h2>
            <p className="mt-0.5 text-[11px] text-inkMuted">
              Đuôi 5 tuần · Bấm vào nhóm ngành để lọc danh sách cổ phiếu
            </p>
          </div>
          {snapshotDate && (
            <span className="shrink-0 rounded border border-borderSubtle bg-canvas px-2 py-0.5 font-mono text-[11px] text-inkSecondary">
              {snapshotDate}
            </span>
          )}
        </div>

        <div className="p-3">
          <div className="overflow-hidden rounded border border-borderSubtle bg-canvas">
            <svg
              viewBox={`0 0 ${SVG_W} ${SVG_H}`}
              className="h-auto w-full select-none"
              role="img"
              aria-label="Biểu đồ Relative Rotation Graph 4 góc phần tư so sánh sức mạnh các ngành ICB với VN-Index"
            >
              {/* Quadrant Tints */}
              <rect
                x={cx}
                y={PAD_Y}
                width={SVG_W - PAD_X - cx}
                height={cy - PAD_Y}
                fill="#10b981"
                fillOpacity={0.07}
              />
              <rect
                x={PAD_X}
                y={PAD_Y}
                width={cx - PAD_X}
                height={cy - PAD_Y}
                fill="#0ea5e9"
                fillOpacity={0.06}
              />
              <rect
                x={cx}
                y={cy}
                width={SVG_W - PAD_X - cx}
                height={SVG_H - PAD_Y - cy}
                fill="#f59e0b"
                fillOpacity={0.06}
              />
              <rect
                x={PAD_X}
                y={cy}
                width={cx - PAD_X}
                height={SVG_H - PAD_Y - cy}
                fill="#ef4444"
                fillOpacity={0.07}
              />

              {/* Dynamic Grid Lines & Axis Ticks */}
              {xTicks.map((tick) => (
                <g key={`xt-${tick}`}>
                  <line
                    x1={mapX(tick)}
                    y1={PAD_Y}
                    x2={mapX(tick)}
                    y2={SVG_H - PAD_Y}
                    stroke="#1e293b"
                    strokeDasharray="3 3"
                  />
                  <text
                    x={mapX(tick)}
                    y={SVG_H - PAD_Y + 13}
                    textAnchor="middle"
                    className="fill-inkMuted font-mono text-[9px]"
                  >
                    {tick}
                  </text>
                </g>
              ))}
              {yTicks.map((tick) => (
                <g key={`yt-${tick}`}>
                  <line
                    x1={PAD_X}
                    y1={mapY(tick)}
                    x2={SVG_W - PAD_X}
                    y2={mapY(tick)}
                    stroke="#1e293b"
                    strokeDasharray="3 3"
                  />
                  <text
                    x={PAD_X - 6}
                    y={mapY(tick) + 3}
                    textAnchor="end"
                    className="fill-inkMuted font-mono text-[9px]"
                  >
                    {tick}
                  </text>
                </g>
              ))}

              {/* Center Axes (100, 100) */}
              <line
                x1={cx}
                y1={PAD_Y}
                x2={cx}
                y2={SVG_H - PAD_Y}
                stroke="#475569"
                strokeWidth={1.25}
              />
              <line
                x1={PAD_X}
                y1={cy}
                x2={SVG_W - PAD_X}
                y2={cy}
                stroke="#475569"
                strokeWidth={1.25}
              />
              <text
                x={cx}
                y={SVG_H - PAD_Y + 13}
                textAnchor="middle"
                className="fill-inkSecondary font-mono text-[9.5px] font-semibold"
              >
                100
              </text>
              <text
                x={PAD_X - 6}
                y={cy + 3}
                textAnchor="end"
                className="fill-inkSecondary font-mono text-[9.5px] font-semibold"
              >
                100
              </text>

              {/* Quadrant Corner Labels (safely padded inside) */}
              <text
                x={SVG_W - PAD_X - 6}
                y={PAD_Y + 14}
                textAnchor="end"
                className="fill-bull text-[9.5px] font-semibold uppercase tracking-wider"
              >
                Dẫn dắt · Leading
              </text>
              <text
                x={PAD_X + 6}
                y={PAD_Y + 14}
                textAnchor="start"
                className="fill-brand text-[9.5px] font-semibold uppercase tracking-wider"
              >
                Cải thiện · Improving
              </text>
              <text
                x={SVG_W - PAD_X - 6}
                y={SVG_H - PAD_Y - 6}
                textAnchor="end"
                className="fill-warn text-[9.5px] font-semibold uppercase tracking-wider"
              >
                Suy yếu · Weakening
              </text>
              <text
                x={PAD_X + 6}
                y={SVG_H - PAD_Y - 6}
                textAnchor="start"
                className="fill-bear text-[9.5px] font-semibold uppercase tracking-wider"
              >
                Tụt hậu · Lagging
              </text>

              {/* Axis Titles */}
              <text
                x={SVG_W / 2}
                y={SVG_H - 9}
                textAnchor="middle"
                className="fill-inkMuted font-mono text-[9.5px]"
              >
                JdK RS-Ratio (Sức mạnh tương đối vs VN-Index = 100)
              </text>
              <text
                x={13}
                y={SVG_H / 2}
                textAnchor="middle"
                transform={`rotate(-90 13 ${SVG_H / 2})`}
                className="fill-inkMuted font-mono text-[9.5px]"
              >
                JdK RS-Momentum (Động lượng = 100)
              </text>

              {/* Sector 5-Week Trails & De-Collided Head Dots */}
              {sectors.map((sec) => {
                const meta = getQuadrantMeta(sec.quadrant);
                const pts = trailsBySector.get(sec.icb_sector) ?? [
                  [sec.rs_ratio, sec.rs_momentum],
                ];
                const polyline = pts
                  .map(
                    ([rx, ry]) => `${mapX(rx).toFixed(1)},${mapY(ry).toFixed(1)}`
                  )
                  .join(" ");
                const headX = mapX(sec.rs_ratio);
                const headY = mapY(sec.rs_momentum);
                const labelPos = labelBySector.get(sec.icb_sector);
                const isSelected = selectedSector === sec.icb_sector;
                const isHovered = hoveredSector === sec.icb_sector;
                const dimmed =
                  selectedSector !== null && !isSelected && !isHovered;

                return (
                  <g
                    key={sec.icb_sector}
                    className="cursor-pointer transition-opacity"
                    opacity={dimmed ? 0.25 : 1}
                    onMouseEnter={() => setHoveredSector(sec.icb_sector)}
                    onMouseLeave={() => setHoveredSector(null)}
                    onClick={() =>
                      onSelectSector(isSelected ? null : sec.icb_sector)
                    }
                  >
                    <polyline
                      points={polyline}
                      fill="none"
                      stroke={meta.stroke}
                      strokeWidth={isSelected || isHovered ? 2.6 : 1.7}
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      strokeOpacity={0.82}
                    />
                    {pts.slice(0, -1).map(([px, py], idx) => (
                      <circle
                        key={idx}
                        cx={mapX(px)}
                        cy={mapY(py)}
                        r={2.5}
                        fill={meta.stroke}
                        fillOpacity={0.35 + idx * 0.12}
                      />
                    ))}
                    <circle
                      cx={headX}
                      cy={headY}
                      r={isSelected || isHovered ? 7.5 : 5.8}
                      fill={meta.stroke}
                      stroke="#080c14"
                      strokeWidth={2}
                    />
                    {labelPos && (
                      <text
                        x={labelPos.labelX}
                        y={labelPos.labelY}
                        textAnchor={labelPos.anchor}
                        paintOrder="stroke"
                        stroke="#080c14"
                        strokeWidth={3}
                        strokeLinejoin="round"
                        className="fill-inkPrimary text-[10px] font-semibold"
                      >
                        {shortenSvgLabel(sec.icb_sector)}
                      </text>
                    )}
                  </g>
                );
              })}
            </svg>
          </div>

          {/* Keyboard-accessible Sector Filter Chips */}
          <div className="mt-3">
            <div className="mb-1.5 flex items-center justify-between text-[11px] text-inkMuted">
              <span className="flex items-center gap-1">
                <Filter className="h-3 w-3" aria-hidden="true" />
                Chọn nhanh nhóm ngành ICB (hỗ trợ bàn phím):
              </span>
              {selectedSector && (
                <button
                  type="button"
                  onClick={() => onSelectSector(null)}
                  className="inline-flex items-center gap-1 text-brand hover:underline"
                >
                  <X className="h-3 w-3" aria-hidden="true" />
                  Bỏ lọc
                </button>
              )}
            </div>
            <div className="grid grid-cols-1 gap-1.5 sm:grid-cols-2">
              {sectors.map((sec) => {
                const meta = getQuadrantMeta(sec.quadrant);
                const active = selectedSector === sec.icb_sector;
                return (
                  <button
                    key={sec.icb_sector}
                    type="button"
                    aria-pressed={active}
                    onClick={() =>
                      onSelectSector(active ? null : sec.icb_sector)
                    }
                    className={`flex items-center justify-between rounded border px-2.5 py-2 text-left text-xs transition-colors focus:outline-none focus:ring-2 focus:ring-brand ${
                      active
                        ? "border-brand bg-brand/15 text-inkPrimary"
                        : "border-borderSubtle bg-canvas/70 text-inkSecondary hover:border-borderStrong hover:text-inkPrimary"
                    }`}
                  >
                    <div className="min-w-0 pr-2">
                      <div className="truncate font-medium text-inkPrimary">
                        {sec.icb_sector}
                      </div>
                      <div className="mt-0.5 font-mono text-[10px] text-inkMuted tabular-nums">
                        RS {sec.rs_ratio.toFixed(1)} · Mom{" "}
                        {sec.rs_momentum.toFixed(1)}
                        {sec.breadth_above_ma50 !== null &&
                          ` · >MA50 ${Math.round(sec.breadth_above_ma50 * 100)}%`}
                      </div>
                    </div>
                    <span
                      className={`shrink-0 rounded border px-1.5 py-0.5 text-[10px] font-medium ${meta.badgeClass}`}
                    >
                      {meta.labelVi}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      </div>

      {/* Right: Quantitative VN30 / HOSE Screener (Desktop Table + Mobile Cards) */}
      <div className="flex flex-col rounded border border-borderSubtle bg-surface lg:col-span-7">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-borderSubtle px-4 py-3">
          <div>
            <h2 className="text-sm font-semibold text-inkPrimary">
              Bộ lọc Định lượng VN30 / HOSE (Chuẩn VAS TT200)
            </h2>
            <p className="mt-0.5 text-[11px] text-inkMuted">
              {selectedSector
                ? `Đang lọc theo ngành: ${selectedSector} (${filteredStocks.length} mã)`
                : `Hiển thị ${filteredStocks.length} cổ phiếu trọng điểm · 100% tỷ số tính từ Python VAS Engine`}
            </p>
          </div>
          <div className="relative w-full sm:w-56">
            <Search
              className="pointer-events-none absolute top-1/2 left-2.5 h-3.5 w-3.5 -translate-y-1/2 text-inkMuted"
              aria-hidden="true"
            />
            <input
              type="search"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Tìm mã CP (FPT, HPG...)"
              aria-label="Tìm kiếm mã cổ phiếu hoặc ngành"
              className="w-full rounded border border-borderSubtle bg-canvas py-1.5 pr-3 pl-8 text-xs text-inkPrimary placeholder:text-inkMuted focus:border-brand focus:outline-none"
            />
          </div>
        </div>

        <div className="flex-1">
          {filteredStocks.length === 0 ? (
            <div
              role="status"
              className="flex flex-col items-center justify-center px-6 py-16 text-center"
            >
              <Building2 className="h-8 w-8 text-inkMuted" aria-hidden="true" />
              <p className="mt-2 text-sm font-medium text-inkPrimary">
                Không có cổ phiếu phù hợp bộ lọc
              </p>
              <p className="mt-1 text-xs text-inkMuted">
                Thử xóa từ khóa tìm kiếm hoặc chọn lại toàn bộ nhóm ngành ICB.
              </p>
              <button
                type="button"
                onClick={() => {
                  setSearchQuery("");
                  onSelectSector(null);
                }}
                className="mt-3 rounded border border-brand/40 bg-brand/15 px-3 py-1.5 text-xs font-medium text-brand hover:bg-brand/25"
              >
                Hiển thị tất cả cổ phiếu
              </button>
            </div>
          ) : (
            <>
              {/* Mobile Card View (<768px) — zero horizontal overflow, 1-tap Analyze */}
              <div className="divide-y divide-borderSubtle/70 md:hidden">
                {filteredStocks.map((item) => {
                  const qMeta = getQuadrantMeta(item.sector_quadrant);
                  return (
                    <div key={item.ticker} className="space-y-2 p-3.5">
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <span className="font-mono text-sm font-bold text-inkPrimary">
                              {item.ticker}
                            </span>
                            <span
                              className={`inline-flex items-center gap-1 rounded border px-1.5 py-0.5 text-[10px] font-medium ${qMeta.badgeClass}`}
                            >
                              {qMeta.labelVi}
                            </span>
                            {item.is_financial_sector && (
                              <span className="rounded border border-warn/30 bg-warn/10 px-1.5 py-0.5 text-[10px] text-warn">
                                VAS Bank
                              </span>
                            )}
                          </div>
                          <p className="mt-0.5 truncate text-[11px] text-inkSecondary">
                            {item.name} · {item.icb_sector}
                          </p>
                        </div>
                        <button
                          type="button"
                          onClick={() => onAnalyzeTicker(item.ticker)}
                          className="inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded border border-brand/40 bg-brand/15 px-2.5 py-1.5 text-[11px] font-semibold text-brand"
                        >
                          <span>Phân tích</span>
                          <ArrowRight className="h-3 w-3" aria-hidden="true" />
                        </button>
                      </div>
                      <div className="grid grid-cols-4 gap-2 rounded bg-canvas/70 px-2.5 py-1.5 text-[11px]">
                        <div>
                          <div className="text-[9.5px] text-inkMuted">ROE</div>
                          <div className="font-mono font-medium tabular-nums text-inkPrimary">
                            {formatPct(item.roe, {
                              fromDecimal: true,
                              digits: 1,
                            })}
                          </div>
                        </div>
                        <div>
                          <div className="text-[9.5px] text-inkMuted">Biên Gộp</div>
                          <div className="font-mono tabular-nums text-inkSecondary">
                            {formatPct(item.gross_margin, {
                              fromDecimal: true,
                              digits: 1,
                            })}
                          </div>
                        </div>
                        <div>
                          <div className="text-[9.5px] text-inkMuted">D/E</div>
                          <div className="font-mono tabular-nums text-inkSecondary">
                            {formatRatio(item.debt_to_equity, "x", 2)}
                          </div>
                        </div>
                        <div>
                          <div className="text-[9.5px] text-inkMuted">Cờ đỏ</div>
                          <div
                            className={`font-mono font-semibold ${
                              item.red_flags_count > 0
                                ? "text-bear"
                                : "text-bull"
                            }`}
                          >
                            {item.red_flags_count}
                          </div>
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>

              {/* Desktop / Tablet Table View (>=768px) */}
              <div className="hidden overflow-x-auto md:block">
                <table className="w-full border-collapse text-left text-xs">
                  <thead>
                    <tr className="border-b border-borderSubtle bg-elevated/60 text-[11px] font-semibold uppercase tracking-wide text-inkMuted">
                      <th className="px-3.5 py-2.5">Mã CP &amp; Doanh nghiệp</th>
                      <th className="whitespace-nowrap px-2.5 py-2.5">Góc RRG</th>
                      <th className="whitespace-nowrap px-2.5 py-2.5 text-right">
                        ROE
                      </th>
                      <th className="whitespace-nowrap px-2.5 py-2.5 text-right">
                        Biên Gộp
                      </th>
                      <th className="whitespace-nowrap px-2.5 py-2.5 text-right">
                        D/E
                      </th>
                      <th className="whitespace-nowrap px-2.5 py-2.5 text-right">
                        DT YoY
                      </th>
                      <th className="whitespace-nowrap px-2 py-2.5 text-center">
                        Cờ đỏ
                      </th>
                      <th className="whitespace-nowrap px-3.5 py-2.5 text-right">
                        Hành động
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-borderSubtle/70">
                    {filteredStocks.map((item) => {
                      const qMeta = getQuadrantMeta(item.sector_quadrant);
                      return (
                        <tr
                          key={item.ticker}
                          className="transition-colors hover:bg-elevated/45"
                        >
                          <td className="px-3.5 py-2.5">
                            <div className="flex items-center gap-1.5">
                              <span className="font-mono text-xs font-bold text-inkPrimary">
                                {item.ticker}
                              </span>
                              <span className="rounded bg-canvas px-1.5 py-0.5 font-mono text-[10px] text-inkMuted">
                                {item.exchange}
                              </span>
                              {item.is_financial_sector && (
                                <span
                                  title="Tổ chức tín dụng áp dụng chuẩn TT49/2014/TT-NHNN (tách riêng với TT200)"
                                  className="inline-flex items-center gap-1 rounded border border-warn/30 bg-warn/10 px-1.5 py-0.5 text-[10px] text-warn"
                                >
                                  <ShieldAlert
                                    className="h-2.5 w-2.5"
                                    aria-hidden="true"
                                  />
                                  VAS Bank
                                </span>
                              )}
                            </div>
                            <div className="mt-0.5 max-w-[200px] truncate text-[11px] text-inkSecondary">
                              {item.name} ·{" "}
                              <span className="text-inkMuted">
                                {item.icb_sector}
                              </span>
                            </div>
                          </td>

                          <td className="whitespace-nowrap px-2.5 py-2.5">
                            <span
                              className={`inline-flex items-center gap-1 rounded border px-1.5 py-0.5 text-[10px] font-medium ${qMeta.badgeClass}`}
                            >
                              <TrendingUp
                                className="h-2.5 w-2.5"
                                aria-hidden="true"
                              />
                              {qMeta.labelVi}
                            </span>
                          </td>

                          <td className="whitespace-nowrap px-2.5 py-2.5 text-right font-mono tabular-nums text-inkPrimary">
                            {formatPct(item.roe, {
                              fromDecimal: true,
                              digits: 1,
                            })}
                          </td>
                          <td className="whitespace-nowrap px-2.5 py-2.5 text-right font-mono tabular-nums text-inkSecondary">
                            {formatPct(item.gross_margin, {
                              fromDecimal: true,
                              digits: 1,
                            })}
                          </td>
                          <td className="whitespace-nowrap px-2.5 py-2.5 text-right font-mono tabular-nums text-inkSecondary">
                            {formatRatio(item.debt_to_equity, "x", 2)}
                          </td>
                          <td
                            className={`whitespace-nowrap px-2.5 py-2.5 text-right font-mono tabular-nums ${
                              item.revenue_yoy_growth !== null &&
                              item.revenue_yoy_growth > 0
                                ? "text-bull"
                                : item.revenue_yoy_growth !== null &&
                                    item.revenue_yoy_growth < 0
                                  ? "text-bear"
                                  : "text-inkMuted"
                            }`}
                          >
                            {formatPct(item.revenue_yoy_growth, {
                              fromDecimal: true,
                              signed: true,
                              digits: 1,
                            })}
                          </td>

                          <td className="whitespace-nowrap px-2 py-2.5 text-center">
                            {item.red_flags_count > 0 ? (
                              <span className="inline-flex items-center gap-1 rounded border border-bear/35 bg-bear/15 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-bear">
                                <AlertTriangle
                                  className="h-2.5 w-2.5"
                                  aria-hidden="true"
                                />
                                {item.red_flags_count}
                              </span>
                            ) : (
                              <span className="font-mono text-[11px] text-bull">
                                0
                              </span>
                            )}
                          </td>

                          <td className="whitespace-nowrap px-3.5 py-2.5 text-right">
                            <button
                              type="button"
                              onClick={() => onAnalyzeTicker(item.ticker)}
                              className="inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded border border-brand/40 bg-brand/15 px-2.5 py-1 text-[11px] font-semibold text-brand transition-colors hover:bg-brand/25 focus:outline-none focus:ring-2 focus:ring-brand"
                            >
                              <span>Phân tích</span>
                              <ArrowRight
                                className="h-3 w-3"
                                aria-hidden="true"
                              />
                            </button>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </div>
      </div>
    </section>
  );
}
