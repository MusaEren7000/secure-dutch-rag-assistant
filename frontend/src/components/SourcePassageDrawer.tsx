"use client";

import { useEffect, useMemo, useState } from "react";

import {
  IconCheck,
  IconChevronRight,
  IconCopy,
  IconDownload,
  IconFileText,
  IconX,
} from "@/components/Icons";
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
  const [activeTab, setActiveTab] = useState<"text" | "pdf">("text");
  const [activePage, setActivePage] = useState(1);
  const [pdfZoomed, setPdfZoomed] = useState(false);
  const [pdfImgLoading, setPdfImgLoading] = useState(false);
  const [pdfImgError, setPdfImgError] = useState(false);

  const hasPdfPreview = Boolean(passage?.has_pdf_preview && (passage.pdf_page_count ?? 0) > 0);
  const totalPdfPages = Math.max(1, passage?.pdf_page_count ?? 1);

  useEffect(() => {
    if (!open) return;
    setCopied(false);
    setCopiedWithSource(false);
    setActiveTab("text");
    setPdfZoomed(false);
    setPdfImgError(false);
    const initialPage = Math.max(1, passage?.page_number ?? 1);
    const maxPages = Math.max(1, passage?.pdf_page_count ?? initialPage);
    setActivePage(Math.min(initialPage, maxPages));
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") onClose();
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onClose, passage?.chunk_id, passage?.page_number, passage?.pdf_page_count]);

  function handleSelectTab(tab: "text" | "pdf") {
    setActiveTab(tab);
    if (tab === "pdf") {
      setPdfImgLoading(true);
      setPdfImgError(false);
    }
  }

  function handleChangePage(nextPage: number) {
    const clamped = Math.min(Math.max(1, nextPage), totalPdfPages);
    if (clamped === activePage) return;
    setActivePage(clamped);
    setPdfImgLoading(true);
    setPdfImgError(false);
  }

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
        className={`flex h-full w-full flex-col border-l border-slate-200 bg-white shadow-2xl transition-[max-width] duration-200 dark:border-white/[0.08] dark:bg-[#111318] ${
          activeTab === "pdf" && hasPdfPreview ? "max-w-3xl" : "max-w-xl"
        }`}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="border-b border-slate-200 px-6 py-4 dark:border-white/[0.07]">
          <div className="flex items-start justify-between gap-4">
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

          {passage && hasPdfPreview && (
            <div
              className="mt-3 inline-flex rounded-lg border border-slate-200 bg-slate-50 p-0.5 dark:border-white/10 dark:bg-white/[0.04]"
              role="tablist"
              aria-label="Bronweergave"
            >
              <button
                type="button"
                role="tab"
                aria-selected={activeTab === "text"}
                onClick={() => handleSelectTab("text")}
                className={`rounded-md px-3 py-1 text-xs font-medium transition-colors ${
                  activeTab === "text"
                    ? "bg-white text-navy-900 shadow-sm dark:bg-white/[0.12] dark:text-white"
                    : "text-slate-600 hover:text-slate-900 dark:text-neutral-400 dark:hover:text-white"
                }`}
              >
                Tekstpassage
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={activeTab === "pdf"}
                onClick={() => handleSelectTab("pdf")}
                className={`inline-flex items-center gap-1.5 rounded-md px-3 py-1 text-xs font-medium transition-colors ${
                  activeTab === "pdf"
                    ? "bg-navy-900 text-white shadow-sm dark:bg-navy-600 dark:text-white"
                    : "text-slate-600 hover:text-slate-900 dark:text-neutral-400 dark:hover:text-white"
                }`}
              >
                <IconFileText className="h-3.5 w-3.5" />
                <span>
                  Originele PDF
                  {passage.page_number !== null ? ` (p. ${passage.page_number})` : ""}
                </span>
              </button>
            </div>
          )}
        </div>

        <div
          className={`flex-1 overflow-y-auto ${
            activeTab === "pdf" && hasPdfPreview
              ? "bg-slate-100/80 px-4 py-4 dark:bg-[#0b0d11]"
              : "space-y-5 px-6 py-6"
          }`}
        >
          {loading ? (
            <div className="space-y-3 p-2">
              <div className="h-4 w-1/2 animate-pulse rounded bg-slate-200 dark:bg-white/10" />
              <div className="h-40 w-full animate-pulse rounded-lg bg-slate-100 dark:bg-white/[0.05]" />
            </div>
          ) : error ? (
            <p className="text-sm text-rose-600 dark:text-rose-400">{error}</p>
          ) : passage && activeTab === "pdf" && hasPdfPreview ? (
            <div className="flex flex-col gap-3">
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200 bg-white px-3 py-2 shadow-sm dark:border-white/[0.08] dark:bg-[#14171d]">
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    onClick={() => handleChangePage(activePage - 1)}
                    disabled={activePage <= 1}
                    aria-label="Vorige pagina"
                    className="inline-flex h-7 w-7 items-center justify-center rounded-lg border border-slate-200 text-slate-600 transition-colors hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40 dark:border-white/10 dark:text-neutral-300 dark:hover:bg-white/[0.06]"
                  >
                    <IconChevronRight className="h-3.5 w-3.5 rotate-180" />
                  </button>
                  <span className="min-w-[104px] text-center text-xs font-medium text-slate-700 dark:text-neutral-200">
                    Pagina {activePage} van {totalPdfPages}
                  </span>
                  <button
                    type="button"
                    onClick={() => handleChangePage(activePage + 1)}
                    disabled={activePage >= totalPdfPages}
                    aria-label="Volgende pagina"
                    className="inline-flex h-7 w-7 items-center justify-center rounded-lg border border-slate-200 text-slate-600 transition-colors hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40 dark:border-white/10 dark:text-neutral-300 dark:hover:bg-white/[0.06]"
                  >
                    <IconChevronRight className="h-3.5 w-3.5" />
                  </button>
                </div>

                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    onClick={() => setPdfZoomed((z) => !z)}
                    className="rounded-lg border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-50 dark:border-white/10 dark:text-neutral-200 dark:hover:bg-white/[0.06]"
                  >
                    {pdfZoomed ? "Passend" : "Inzoomen"}
                  </button>
                  <a
                    href={`/api/documents/${passage.document_id}/file`}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1.5 rounded-lg border border-navy-200 bg-navy-50 px-2.5 py-1 text-xs font-medium text-navy-900 transition-colors hover:bg-navy-100 dark:border-white/15 dark:bg-white/[0.08] dark:text-white dark:hover:bg-white/[0.14]"
                  >
                    <IconDownload className="h-3.5 w-3.5" />
                    Open PDF
                  </a>
                </div>
              </div>

              <div className="relative overflow-auto rounded-xl border border-slate-200 bg-white p-2 shadow-sm dark:border-white/[0.08] dark:bg-white">
                {pdfImgLoading && !pdfImgError && (
                  <div className="absolute inset-0 z-10 flex items-center justify-center bg-white/85">
                    <span className="text-xs font-medium text-slate-500">
                      PDF-pagina laden…
                    </span>
                  </div>
                )}
                {pdfImgError ? (
                  <div className="flex flex-col items-center justify-center gap-2 px-4 py-12 text-center">
                    <p className="text-sm font-medium text-rose-700">
                      De voorbeeldweergave kon niet worden geladen.
                    </p>
                    <a
                      href={`/api/documents/${passage.document_id}/file`}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-xs font-medium text-navy-800 underline underline-offset-2"
                    >
                      Open de originele PDF in een nieuw tabblad
                    </a>
                  </div>
                ) : (
                  /* eslint-disable-next-line @next/next/no-img-element */
                  <img
                    key={`${passage.document_id}-${activePage}`}
                    src={`/api/documents/${passage.document_id}/pages/${activePage}.png`}
                    alt={`Originele PDF — ${passage.title}, pagina ${activePage}`}
                    onLoad={() => setPdfImgLoading(false)}
                    onError={() => {
                      setPdfImgLoading(false);
                      setPdfImgError(true);
                    }}
                    className={
                      pdfZoomed
                        ? "mx-auto block h-auto w-[140%] max-w-none"
                        : "mx-auto block h-auto w-full"
                    }
                  />
                )}
              </div>
            </div>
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
