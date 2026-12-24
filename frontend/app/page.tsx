"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import { BenchmarkTab } from "@/components/BenchmarkTab";
import { ErrorBoundary } from "@/components/ErrorBoundary";
import { ForensicTab } from "@/components/ForensicTab";
import { HeaderBar } from "@/components/HeaderBar";
import { SectorRRGTab } from "@/components/SectorRRGTab";
import { WorkstationTab } from "@/components/WorkstationTab";
import {
  fetchHealth,
  fetchScreener,
  fetchSectorsRRG,
} from "@/lib/api";
import {
  FALLBACK_SCREENER,
  FALLBACK_SECTORS_RRG,
} from "@/lib/fallbackData";
import type {
  ActiveTabId,
  HealthResponse,
  ScreenerItem,
  SectorRRGItem,
  SSECriticAuditEvent,
} from "@/lib/types";

export default function HomePage() {
  const [activeTab, setActiveTab] = useState<ActiveTabId>("rrg");
  const [selectedTicker, setSelectedTicker] = useState<string>("FPT");
  const [selectedSector, setSelectedSector] = useState<string | null>(null);

  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [isLiveBackend, setIsLiveBackend] = useState<boolean>(false);

  const [snapshotDate, setSnapshotDate] = useState<string | null>(
    FALLBACK_SECTORS_RRG.snapshot_date
  );
  const [sectors, setSectors] = useState<SectorRRGItem[]>(
    FALLBACK_SECTORS_RRG.sectors
  );
  const [screenerItems, setScreenerItems] = useState<ScreenerItem[]>(
    FALLBACK_SCREENER.items
  );
  const [isInitialLoading, setIsInitialLoading] = useState<boolean>(true);
  const [latestCriticAudit, setLatestCriticAudit] =
    useState<SSECriticAuditEvent | null>(null);

  const syncMarketData = useCallback(async () => {
    try {
      const [healthRes, rrgRes, screenerRes] = await Promise.all([
        fetchHealth(),
        fetchSectorsRRG(),
        fetchScreener({ limit: 50 }),
      ]);

      setHealth(healthRes);
      setIsLiveBackend(true);
      if (rrgRes.sectors.length > 0) {
        setSnapshotDate(rrgRes.snapshot_date);
        setSectors(rrgRes.sectors);
      }
      if (screenerRes.items.length > 0) {
        setScreenerItems(screenerRes.items);
      }
    } catch {
      setIsLiveBackend(false);
    } finally {
      setIsInitialLoading(false);
    }
  }, []);

  const handleRetryConnect = useCallback(() => {
    setIsInitialLoading(true);
    void syncMarketData();
  }, [syncMarketData]);

  useEffect(() => {
    let cancelled = false;
    async function bootstrap() {
      try {
        const [healthRes, rrgRes, screenerRes] = await Promise.all([
          fetchHealth(),
          fetchSectorsRRG(),
          fetchScreener({ limit: 50 }),
        ]);
        if (cancelled) return;
        setHealth(healthRes);
        setIsLiveBackend(true);
        if (rrgRes.sectors.length > 0) {
          setSnapshotDate(rrgRes.snapshot_date);
          setSectors(rrgRes.sectors);
        }
        if (screenerRes.items.length > 0) {
          setScreenerItems(screenerRes.items);
        }
      } catch {
        if (!cancelled) setIsLiveBackend(false);
      } finally {
        if (!cancelled) setIsInitialLoading(false);
      }
    }
    void bootstrap();
    return () => {
      cancelled = true;
    };
  }, []);

  const availableTickers = useMemo(() => {
    const set = new Set<string>(screenerItems.map((i) => i.ticker));
    set.add(selectedTicker);
    return Array.from(set).sort();
  }, [screenerItems, selectedTicker]);

  const handleAnalyzeTicker = (ticker: string) => {
    setSelectedTicker(ticker);
    setActiveTab("workstation");
  };

  return (
    <div className="flex min-h-screen flex-col bg-canvas text-inkPrimary">
      <HeaderBar
        activeTab={activeTab}
        onTabChange={setActiveTab}
        selectedTicker={selectedTicker}
        availableTickers={availableTickers}
        onTickerChange={setSelectedTicker}
        health={health}
        isLiveBackend={isLiveBackend}
        isConnecting={isInitialLoading}
        onRetryConnect={handleRetryConnect}
      />

      <main className="mx-auto w-full max-w-[1600px] flex-1 px-4 py-4 sm:px-6">
        <ErrorBoundary>
          {activeTab === "rrg" && (
            <SectorRRGTab
              snapshotDate={snapshotDate}
              sectors={sectors}
              screenerItems={screenerItems}
              selectedSector={selectedSector}
              onSelectSector={setSelectedSector}
              onAnalyzeTicker={handleAnalyzeTicker}
              isLoading={isInitialLoading}
            />
          )}

          {activeTab === "workstation" && (
            <WorkstationTab
              key={selectedTicker}
              ticker={selectedTicker}
              isLiveBackend={isLiveBackend}
              onBackendAlive={() => void syncMarketData()}
              onLatestCriticAudit={setLatestCriticAudit}
            />
          )}

          {activeTab === "forensic" && (
            <ForensicTab
              ticker={selectedTicker}
              latestCriticAudit={latestCriticAudit}
            />
          )}

          {activeTab === "benchmarks" && <BenchmarkTab />}
        </ErrorBoundary>
      </main>

      <footer className="border-t border-borderSubtle bg-surface/60 px-4 py-3 text-[11px] text-inkMuted sm:px-6">
        <div className="mx-auto flex max-w-[1600px] flex-wrap items-center justify-between gap-2">
          <span>
            Vesto v1.0.0 · Hệ thống Thẩm định Tài chính (VAS TT200) &amp; Kỹ
            thuật Định lượng Chứng khoán Việt Nam
          </span>
          <span>
            Chỉ phục vụ phân tích nghiên cứu &amp; quản trị rủi ro — không phải
            khuyến nghị đầu tư.
          </span>
        </div>
      </footer>
    </div>
  );
}
