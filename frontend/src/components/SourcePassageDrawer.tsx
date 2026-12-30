"use client";

import { useEffect, useMemo, useState } from "react";

import { IconCheck, IconCopy, IconX } from "@/components/Icons";
import { CATEGORY_LABELS_NL, accessLevelLabelNl } from "@/lib/api";
import { formatPassageForReading } from "@/lib/textFormat";
import type { ChunkDetailResponse } from "@/lib/types";

interface SourcePassageDrawerProps {
  open: boolean;
  loading: boolean;
  error: string | null;
  passage: ChunkDetailResponse | null;
  highlightQuote?: string | null;
  onClose: () => void;
}

export interface TextSegment {
  text: string;
  highlighted: boolean;
}

/**
 * Veilige highlight-splitter: retourneert alleen tekstsegmenten voor React JSX
 * (nooit dangerouslySetInnerHTML). Zoekt hoofdletterongevoelig naar het citaat of trefwoord.
 */
export function splitTextWithHighlight(
  content: string,
  quote?: string | null,
): TextSegment[] {
  const needle = quote?.trim();
  if (!needle || needle.length < 3) {
    return [{ text: content, highlighted: false }];
  }

  const lowerContent = content.toLowerCase();
  const lowerNeedle = needle.toLowerCase();
  let matchStart = lowerContent.indexOf(lowerNeedle);
  let matchLength = needle.length;

  if (matchStart === -1) {
    const words = needle.split(/\s+/).filter(Boolean).slice(0, 12);
    if (words.length >= 2) {
      const escaped = words.map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
      const re = new RegExp(escaped.join("\\s+"), "i");
      const found = re.exec(content);
      if (found) {
        matchStart = found.index;
        matchLength = found[0].length;
      }
    }
  }

  if (matchStart === -1) {
    return [{ text: content, highlighted: false }];
  }

  const segments: TextSegment[] = [];
  if (matchStart > 0) {
    segments.push({ text: content.slice(0, matchStart), highlighted: false });
  }
  segments.push({
    text: content.slice(matchStart, matchStart + matchLength),
    highlighted: true,
  });
  const end = matchStart + matchLength;
  if (end < content.length) {
    segments.push({ text: content.slice(end), highlighted: false });
  }
  return segments;
}

export function SourcePassageDrawer({
  open,
  loading,
  error,
  passage,
  highlightQuote,
  onClose,
}: SourcePassageDrawerProps) {
  const [copied, setCopied] = useState(false);
  const [copiedWithSource, setCopiedWithSource] = useState(false);

  useEffect(() => {
    if (!open) return;
    setCopied(false);
    setCopiedWithSource(false);
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") onClose();
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onClose, passage?.chunk_id]);

  const formattedParagraphs = useMemo(() => {
    if (!passage) return [];
    const clean = formatPassageForReading(passage.content, {
      docTitle: passage.title,
      statusNote: passage.status_note,
    });
    const source = clean || passage.content;
    return source
      .split(/\n{2,}/)
      .map((p) => p.trim())
      .filter(Boolean);
  }, [passage]);

  async function handleCopy(includeSource: boolean) {
    if (!passage) return;
    const text = formattedParagraphs.join("\n\n");
    const citationLine = `Bron: ${passage.title} (${passage.document_date}${
      passage.page_number !== null ? `, pagina ${passage.page_number}` : ""
    })`;
    try {
      await navigator.clipboard.writeText(
        includeSource ? `${text}\n\n${citationLine}` : text,
      );
      if (includeSource) {
        setCopiedWithSource(true);
        window.setTimeout(() => setCopiedWithSource(false), 1600);
      } else {
        setCopied(true);
        window.setTimeout(() => setCopied(false), 1600);
      }
    } catch {
      // Negeer klembordfouten.
    }
  }

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-slate-950/40 backdrop-blur-[2px]"
      role="dialog"
      aria-modal="true"
      aria-label="Bronpassage"
      onClick={onClose}
    >
      <aside
        className="flex h-full w-full max-w-xl flex-col border-l border-slate-200 bg-white shadow-2xl dark:border-white/[0.08] dark:bg-[#111318]"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-4 border-b border-slate-200 px-6 py-5 dark:border-white/[0.07]">
          <div className="min-w-0">
            <h2 className="text-base font-semibold leading-snug text-slate-950 dark:text-white">
              {passage ? passage.title : "Bron laden…"}
            </h2>
            {passage && (
              <p className="mt-1 text-xs text-slate-500 dark:text-neutral-400">
                {passage.document_date}
                {passage.page_number !== null ? ` · Pagina ${passage.page_number}` : ""}
                {` · ${CATEGORY_LABELS_NL[passage.category] ?? passage.category}`}
                {` · ${accessLevelLabelNl(passage.access_level)}`}
              </p>
            )}
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Sluiten"
            className="rounded-lg p-1.5 text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-900 dark:hover:bg-white/[0.06] dark:hover:text-white"
          >
            <IconX className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto px-6 py-6">
          {loading ? (
            <div className="space-y-3">
              <div className="h-4 w-1/2 animate-pulse rounded bg-slate-200 dark:bg-white/10" />
              <div className="h-40 w-full animate-pulse rounded-lg bg-slate-100 dark:bg-white/[0.05]" />
            </div>
          ) : error ? (
            <p className="text-sm text-rose-600 dark:text-rose-400">{error}</p>
          ) : passage ? (
            <>
              {passage.status_note && (
                <p className="rounded-r-lg border-l-2 border-amber-500 bg-amber-50/70 px-3.5 py-2 text-xs text-amber-900 dark:bg-amber-500/10 dark:text-amber-300">
                  {passage.status_note}
                </p>
              )}

              <div className="space-y-4 text-[14.5px] leading-7 text-slate-800 dark:text-neutral-200">
                {formattedParagraphs.map((para, pIdx) => {
                  const segments = splitTextWithHighlight(para, highlightQuote);
                  return (
                    <p key={pIdx}>
                      {segments.map((seg, sIdx) =>
                        seg.highlighted ? (
                          <mark
                            key={sIdx}
                            className="rounded bg-amber-200/80 px-0.5 text-slate-950 dark:bg-amber-400/25 dark:text-amber-100"
                          >
                            {seg.text}
                          </mark>
                        ) : (
                          <span key={sIdx}>{seg.text}</span>
                        ),
                      )}
                    </p>
                  );
                })}
              </div>
            </>
          ) : null}
        </div>

        {passage && (
          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-200 px-6 py-3 dark:border-white/[0.07]">
            <span className="max-w-[200px] truncate font-mono text-[11px] text-slate-400">
              {passage.filename}
            </span>
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={() => void handleCopy(false)}
                className="inline-flex shrink-0 items-center gap-1.5 rounded-lg px-2.5 py-1 text-xs font-medium text-slate-600 transition-colors hover:bg-slate-100 hover:text-slate-900 dark:text-neutral-300 dark:hover:bg-white/[0.06] dark:hover:text-white"
              >
                {copied ? (
                  <>
                    <IconCheck className="h-3.5 w-3.5" />
                    Gekopieerd
                  </>
                ) : (
                  <>
                    <IconCopy className="h-3.5 w-3.5" />
                    Kopieer tekst
                  </>
                )}
              </button>
              <button
                type="button"
                onClick={() => void handleCopy(true)}
                className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-navy-200 bg-navy-50 px-2.5 py-1 text-xs font-medium text-navy-800 transition-colors hover:bg-navy-100 dark:border-white/15 dark:bg-white/[0.08] dark:text-neutral-100 dark:hover:bg-white/[0.14]"
              >
                {copiedWithSource ? (
                  <>
                    <IconCheck className="h-3.5 w-3.5" />
                    Met bron gekopieerd
                  </>
                ) : (
                  <>
                    <IconCopy className="h-3.5 w-3.5" />
                    Kopieer met bron
                  </>
                )}
              </button>
            </div>
          </div>
        )}
      </aside>
    </div>
  );
}
