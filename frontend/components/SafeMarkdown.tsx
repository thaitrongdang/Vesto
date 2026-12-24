"use client";

import React, { useMemo } from "react";
import { FileSearch } from "lucide-react";

interface SafeMarkdownProps {
  content: string;
  activeChunkId?: string | null;
  onCitationClick?: (chunkId: string) => void;
  className?: string;
}

const CITE_REGEX = /\[CITE:([A-Za-z0-9_.\-]+)\]/g;
const HEADING_REGEX = /^(#{1,6})\s+(.*)$/;
const HR_REGEX = /^(?:---+|\*\*\*+|___+)$/;
const UL_REGEX = /^[-*•]\s+/;
const OL_REGEX = /^\d+\.\s+/;
const TABLE_SEP_REGEX = /^\|?[\s:\-|]+\|?$/;

/**
 * Zero-XSS Markdown & [CITE:chunk_id] renderer built purely with React JSX.
 * Never uses dangerouslySetInnerHTML (OWASP LLM05 compliant) and enforces
 * a strict monotonic progress invariant so arbitrary LLM output can never loop.
 */
export function SafeMarkdown({
  content,
  activeChunkId,
  onCitationClick,
  className = "",
}: SafeMarkdownProps) {
  const citationIndexMap = useMemo(() => {
    const map = new Map<string, number>();
    let counter = 1;
    let match: RegExpExecArray | null;
    const regex = new RegExp(CITE_REGEX.source, "g");
    while ((match = regex.exec(content)) !== null) {
      const id = match[1];
      if (id && !map.has(id)) {
        map.set(id, counter++);
      }
    }
    return map;
  }, [content]);

  const renderInline = (text: string, keyPrefix: string): React.ReactNode[] => {
    const tokens: React.ReactNode[] = [];
    const tokenRe =
      /(\[CITE:[A-Za-z0-9_.\-]+\]|\*\*[^*]+\*\*|\*[^*\n]+\*|`[^`]+`)/g;
    let lastIndex = 0;
    let match: RegExpExecArray | null;
    let idx = 0;

    while ((match = tokenRe.exec(text)) !== null) {
      if (match.index > lastIndex) {
        tokens.push(text.slice(lastIndex, match.index));
      }
      const raw = match[0];
      if (raw.startsWith("[CITE:") && raw.endsWith("]")) {
        const chunkId = raw.slice(6, -1);
        const citeNum = citationIndexMap.get(chunkId) ?? "?";
        const isActive = activeChunkId === chunkId;
        const isSystemProof =
          chunkId === "FA_VAS" ||
          chunkId === "TA_POLARS" ||
          chunkId === "NEWS_FEED";
        tokens.push(
          <button
            key={`${keyPrefix}-cite-${idx++}`}
            type="button"
            onClick={() => onCitationClick?.(chunkId)}
            title={
              isSystemProof
                ? `Xem chứng cứ định lượng từ engine: ${chunkId}`
                : `Click-to-Verify nguồn BCTC: ${chunkId}`
            }
            className={`mx-0.5 inline-flex items-center gap-1 rounded border px-1.5 py-0.5 font-mono text-[11px] font-medium transition-colors focus:outline-none focus:ring-2 focus:ring-brand ${
              isActive
                ? "border-brand bg-brand/25 text-inkPrimary"
                : "border-brand/40 bg-brand/10 text-brand hover:bg-brand/20"
            }`}
          >
            <FileSearch className="h-3 w-3 shrink-0" aria-hidden="true" />
            <span>[{citeNum}]</span>
          </button>
        );
      } else if (raw.startsWith("**") && raw.endsWith("**")) {
        tokens.push(
          <strong
            key={`${keyPrefix}-bold-${idx++}`}
            className="font-semibold text-inkPrimary"
          >
            {raw.slice(2, -2)}
          </strong>
        );
      } else if (raw.startsWith("*") && raw.endsWith("*") && raw.length > 2) {
        tokens.push(
          <em
            key={`${keyPrefix}-em-${idx++}`}
            className="italic text-inkSecondary"
          >
            {raw.slice(1, -1)}
          </em>
        );
      } else if (raw.startsWith("`") && raw.endsWith("`")) {
        tokens.push(
          <code
            key={`${keyPrefix}-code-${idx++}`}
            className="rounded bg-elevated px-1 py-0.5 font-mono text-[12px] text-brand"
          >
            {raw.slice(1, -1)}
          </code>
        );
      }
      lastIndex = tokenRe.lastIndex;
    }

    if (lastIndex < text.length) {
      tokens.push(text.slice(lastIndex));
    }
    return tokens;
  };

  const blocks = useMemo(() => {
    const lines = content.replace(/\r\n/g, "\n").split("\n");
    const elements: React.ReactNode[] = [];
    let i = 0;

    const isTableStart = (idx: number): boolean => {
      const curr = (lines[idx] ?? "").trim();
      const next = (lines[idx + 1] ?? "").trim();
      return (
        curr.startsWith("|") &&
        idx + 1 < lines.length &&
        TABLE_SEP_REGEX.test(next) &&
        next.includes("-")
      );
    };

    const isBlockStart = (idx: number): boolean => {
      const t = (lines[idx] ?? "").trim();
      return (
        !t ||
        HEADING_REGEX.test(t) ||
        HR_REGEX.test(t) ||
        isTableStart(idx) ||
        t.startsWith("> ") ||
        UL_REGEX.test(t) ||
        OL_REGEX.test(t)
      );
    };

    while (i < lines.length) {
      const startIdx = i;
      const line = lines[i] ?? "";
      const trimmed = line.trim();

      if (!trimmed) {
        i++;
        continue;
      }

      // Horizontal rule (--- / *** / ___)
      if (HR_REGEX.test(trimmed)) {
        elements.push(
          <hr
            key={`hr-${i}`}
            className="my-3 border-t border-borderSubtle/80"
          />
        );
        i++;
        continue;
      }

      // Markdown Table
      if (isTableStart(i)) {
        const parseRow = (rowLine: string) =>
          rowLine
            .trim()
            .replace(/^\|/, "")
            .replace(/\|$/, "")
            .split("|")
            .map((cell) => cell.trim());

        const headers = parseRow(line);
        i += 2; // Skip header & separator
        const rows: string[][] = [];
        while (i < lines.length && (lines[i] ?? "").trim().startsWith("|")) {
          rows.push(parseRow(lines[i] ?? ""));
          i++;
        }

        elements.push(
          <div
            key={`tbl-${startIdx}`}
            className="my-3 overflow-x-auto rounded border border-borderSubtle bg-canvas/60"
          >
            <table className="w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-borderSubtle bg-elevated/80 text-inkSecondary">
                  {headers.map((h, hIdx) => (
                    <th
                      key={`th-${hIdx}`}
                      className="whitespace-nowrap px-3 py-2 font-semibold"
                    >
                      {renderInline(h, `th-${startIdx}-${hIdx}`)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-borderSubtle/60">
                {rows.map((row, rIdx) => (
                  <tr key={`tr-${rIdx}`} className="hover:bg-elevated/40">
                    {row.map((cell, cIdx) => (
                      <td
                        key={`td-${rIdx}-${cIdx}`}
                        className={`px-3 py-1.5 text-inkPrimary ${
                          cIdx > 0 ? "font-mono tabular-nums" : ""
                        }`}
                      >
                        {renderInline(cell, `td-${startIdx}-${rIdx}-${cIdx}`)}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        );
        continue;
      }

      // All Heading Levels (# through ######)
      const headingMatch = HEADING_REGEX.exec(trimmed);
      if (headingMatch) {
        const level = headingMatch[1]?.length ?? 3;
        const headingText = headingMatch[2] ?? "";
        if (level <= 1) {
          elements.push(
            <h2
              key={`h-${i}`}
              className="mt-3 mb-2 text-base font-bold text-inkPrimary"
            >
              {renderInline(headingText, `h-${i}`)}
            </h2>
          );
        } else if (level === 2) {
          elements.push(
            <h3
              key={`h-${i}`}
              className="mt-4 mb-2 border-b border-borderSubtle pb-1 text-sm font-bold tracking-tight text-inkPrimary"
            >
              {renderInline(headingText, `h-${i}`)}
            </h3>
          );
        } else if (level === 3) {
          elements.push(
            <h4
              key={`h-${i}`}
              className="mt-3.5 mb-1.5 text-sm font-semibold text-inkPrimary"
            >
              {renderInline(headingText, `h-${i}`)}
            </h4>
          );
        } else {
          elements.push(
            <h5
              key={`h-${i}`}
              className="mt-3 mb-1 text-xs font-semibold uppercase tracking-wide text-brand"
            >
              {renderInline(headingText, `h-${i}`)}
            </h5>
          );
        }
        i++;
        continue;
      }

      // Blockquote / Callout
      if (trimmed.startsWith("> ")) {
        const quoteLines: string[] = [];
        while (i < lines.length && (lines[i] ?? "").trim().startsWith("> ")) {
          quoteLines.push((lines[i] ?? "").trim().slice(2));
          i++;
        }
        elements.push(
          <blockquote
            key={`bq-${startIdx}`}
            className="my-2.5 border-l-2 border-warn bg-warn/10 px-3 py-2 text-xs text-inkSecondary"
          >
            {renderInline(quoteLines.join(" "), `bq-${startIdx}`)}
          </blockquote>
        );
        continue;
      }

      // Unordered List
      if (UL_REGEX.test(trimmed)) {
        const items: string[] = [];
        while (i < lines.length && UL_REGEX.test((lines[i] ?? "").trim())) {
          items.push((lines[i] ?? "").trim().replace(UL_REGEX, ""));
          i++;
        }
        elements.push(
          <ul
            key={`ul-${startIdx}`}
            className="my-2 list-disc space-y-1.5 pl-5 text-xs leading-relaxed text-inkSecondary"
          >
            {items.map((item, idx) => (
              <li key={`li-${idx}`}>
                {renderInline(item, `ul-${startIdx}-${idx}`)}
              </li>
            ))}
          </ul>
        );
        continue;
      }

      // Ordered List
      if (OL_REGEX.test(trimmed)) {
        const items: string[] = [];
        while (i < lines.length && OL_REGEX.test((lines[i] ?? "").trim())) {
          items.push((lines[i] ?? "").trim().replace(OL_REGEX, ""));
          i++;
        }
        elements.push(
          <ol
            key={`ol-${startIdx}`}
            className="my-2 list-decimal space-y-1.5 pl-5 text-xs leading-relaxed text-inkSecondary"
          >
            {items.map((item, idx) => (
              <li key={`oli-${idx}`}>
                {renderInline(item, `ol-${startIdx}-${idx}`)}
              </li>
            ))}
          </ol>
        );
        continue;
      }

      // Standard paragraph (always advances at least 1 line)
      const paraLines: string[] = [trimmed];
      i++;
      while (i < lines.length && !isBlockStart(i)) {
        paraLines.push((lines[i] ?? "").trim());
        i++;
      }
      elements.push(
        <p
          key={`p-${startIdx}`}
          className="my-2 text-xs leading-relaxed text-inkSecondary"
        >
          {renderInline(paraLines.join(" "), `p-${startIdx}`)}
        </p>
      );

      // Monotonic progress invariant: never allow infinite loop under any input
      if (i === startIdx) {
        i++;
      }
    }

    return elements;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [content, activeChunkId, citationIndexMap]);

  return <div className={className}>{blocks}</div>;
}
