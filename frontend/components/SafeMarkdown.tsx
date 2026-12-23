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

/**
 * Zero-XSS Markdown & [CITE:chunk_id] renderer built purely with React JSX.
 * Never uses dangerouslySetInnerHTML (OWASP LLM05 compliant).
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
      /(\[CITE:[A-Za-z0-9_.\-]+\]|\*\*[^*]+\*\*|`[^`]+`)/g;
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
        tokens.push(
          <button
            key={`${keyPrefix}-cite-${idx++}`}
            type="button"
            onClick={() => onCitationClick?.(chunkId)}
            title={`Click-to-Verify nguồn BCTC: ${chunkId}`}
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

    while (i < lines.length) {
      const line = lines[i] ?? "";
      const trimmed = line.trim();

      if (!trimmed) {
        i++;
        continue;
      }

      // Markdown Table
      if (
        trimmed.startsWith("|") &&
        i + 1 < lines.length &&
        /^\|?[\s:\-|]+\|?$/.test((lines[i + 1] ?? "").trim())
      ) {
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
            key={`tbl-${i}`}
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
                      {renderInline(h, `th-${i}-${hIdx}`)}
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
                        {renderInline(cell, `td-${i}-${rIdx}-${cIdx}`)}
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

      // Headings
      if (trimmed.startsWith("### ")) {
        elements.push(
          <h4
            key={`h4-${i}`}
            className="mt-4 mb-1.5 text-sm font-semibold text-inkPrimary"
          >
            {renderInline(trimmed.slice(4), `h4-${i}`)}
          </h4>
        );
        i++;
        continue;
      }
      if (trimmed.startsWith("## ")) {
        elements.push(
          <h3
            key={`h3-${i}`}
            className="mt-4 mb-2 border-b border-borderSubtle pb-1 text-sm font-bold tracking-tight text-inkPrimary"
          >
            {renderInline(trimmed.slice(3), `h3-${i}`)}
          </h3>
        );
        i++;
        continue;
      }
      if (trimmed.startsWith("# ")) {
        elements.push(
          <h2
            key={`h2-${i}`}
            className="mt-3 mb-2 text-base font-bold text-inkPrimary"
          >
            {renderInline(trimmed.slice(2), `h2-${i}`)}
          </h2>
        );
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
            key={`bq-${i}`}
            className="my-2.5 border-l-2 border-warn bg-warn/10 px-3 py-2 text-xs text-inkSecondary"
          >
            {renderInline(quoteLines.join(" "), `bq-${i}`)}
          </blockquote>
        );
        continue;
      }

      // Unordered List
      if (/^[-*•]\s+/.test(trimmed)) {
        const items: string[] = [];
        while (i < lines.length && /^[-*•]\s+/.test((lines[i] ?? "").trim())) {
          items.push((lines[i] ?? "").trim().replace(/^[-*•]\s+/, ""));
          i++;
        }
        elements.push(
          <ul
            key={`ul-${i}`}
            className="my-2 list-disc space-y-1.5 pl-5 text-xs leading-relaxed text-inkSecondary"
          >
            {items.map((item, idx) => (
              <li key={`li-${idx}`}>{renderInline(item, `ul-${i}-${idx}`)}</li>
            ))}
          </ul>
        );
        continue;
      }

      // Ordered List
      if (/^\d+\.\s+/.test(trimmed)) {
        const items: string[] = [];
        while (i < lines.length && /^\d+\.\s+/.test((lines[i] ?? "").trim())) {
          items.push((lines[i] ?? "").trim().replace(/^\d+\.\s+/, ""));
          i++;
        }
        elements.push(
          <ol
            key={`ol-${i}`}
            className="my-2 list-decimal space-y-1.5 pl-5 text-xs leading-relaxed text-inkSecondary"
          >
            {items.map((item, idx) => (
              <li key={`oli-${idx}`}>{renderInline(item, `ol-${i}-${idx}`)}</li>
            ))}
          </ol>
        );
        continue;
      }

      // Standard paragraph
      const paraLines: string[] = [];
      while (
        i < lines.length &&
        (lines[i] ?? "").trim() !== "" &&
        !(lines[i] ?? "").trim().startsWith("#") &&
        !(lines[i] ?? "").trim().startsWith("|") &&
        !(lines[i] ?? "").trim().startsWith("> ") &&
        !/^[-*•]\s+/.test((lines[i] ?? "").trim()) &&
        !/^\d+\.\s+/.test((lines[i] ?? "").trim())
      ) {
        paraLines.push((lines[i] ?? "").trim());
        i++;
      }
      elements.push(
        <p
          key={`p-${i}`}
          className="my-2 text-xs leading-relaxed text-inkSecondary"
        >
          {renderInline(paraLines.join(" "), `p-${i}`)}
        </p>
      );
    }

    return elements;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [content, activeChunkId, citationIndexMap]);

  return <div className={className}>{blocks}</div>;
}
