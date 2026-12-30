"use client";

import { useEffect, useMemo, useRef, useState } from "react";

import {
  IconChevronRight,
  IconFileText,
  IconMessageSquare,
  IconPin,
  IconSearch,
  IconX,
} from "@/components/Icons";
import { useAuth } from "@/context/AuthContext";
import { useSessionHistory } from "@/context/SessionHistoryContext";
import { CATEGORY_LABELS_NL, apiFetch } from "@/lib/api";
import { searchDocuments, searchThreads } from "@/lib/quickSearch";
import { isOutdatedStatus } from "@/lib/textFormat";
import type { CategoryItem, DocumentSummary } from "@/lib/types";

type SearchTab = "alles" | "gesprekken" | "documenten";

interface QuickSearchModalProps {
  open: boolean;
  onClose: () => void;
  onSelectThread: (threadId: string) => void;
  onAskDocument: (doc: DocumentSummary) => void;
  onInspectDocument: (doc: DocumentSummary) => void;
}

type FlatItem =
  | { kind: "thread"; id: string; threadId: string }
  | { kind: "doc"; id: string; doc: DocumentSummary };

export function QuickSearchModal({
  open,
  onClose,
  onSelectThread,
  onAskDocument,
  onInspectDocument,
}: QuickSearchModalProps) {
  const { user } = useAuth();
  const { threads } = useSessionHistory();

  const [query, setQuery] = useState("");
  const [tab, setTab] = useState<SearchTab>("alles");
  const [docs, setDocs] = useState<DocumentSummary[]>([]);
  const [cachedUserId, setCachedUserId] = useState<string | null>(null);
  const [categories, setCategories] = useState<CategoryItem[]>([]);
  const [loadingDocs, setLoadingDocs] = useState(false);
  const [activeIndex, setActiveIndex] = useState(0);

  const inputRef = useRef<HTMLInputElement | null>(null);
  const itemRefs = useRef<Array<HTMLDivElement | null>>([]);
  const currentUserId = user?.id ?? null;

  // Wis gecachte documenten direct bij uitloggen of rolwissel (geen cross-role lekken in UI).
  useEffect(() => {
    if (cachedUserId !== currentUserId) {
      setDocs([]);
      setCategories([]);
      setCachedUserId(null);
    }
  }, [cachedUserId, currentUserId]);

  useEffect(() => {
    if (!open || !currentUserId) return;
    setQuery("");
    setTab("alles");
    setActiveIndex(0);
    const timer = window.setTimeout(() => inputRef.current?.focus(), 0);

    if (cachedUserId !== currentUserId) {
      let cancelled = false;
      setLoadingDocs(true);
      Promise.all([
        apiFetch<DocumentSummary[]>("/api/documents"),
        apiFetch<CategoryItem[]>("/api/documents/categories").catch(() => []),
      ])
        .then(([docList, catList]) => {
          if (cancelled) return;
          setDocs(docList);
          setCategories(catList);
          setCachedUserId(currentUserId);
        })
        .catch(() => {
          if (cancelled) return;
          setDocs([]);
        })
        .finally(() => {
          if (!cancelled) setLoadingDocs(false);
        });
      return () => {
        cancelled = true;
        window.clearTimeout(timer);
      };
    }

    return () => {
      window.clearTimeout(timer);
    };
  }, [open, currentUserId, cachedUserId]);

  const categoryLabels = useMemo(() => {
    const map: Record<string, string> = { ...CATEGORY_LABELS_NL };
    for (const c of categories) map[c.slug] = c.label;
    return map;
  }, [categories]);

  const hasQuery = query.trim().length > 0;
  const threadLimit = tab === "gesprekken" ? 12 : hasQuery ? 8 : 5;
  const docLimit = tab === "documenten" ? 12 : hasQuery ? 8 : 5;

  const matchedThreads = useMemo(
    () => (tab === "documenten" ? [] : searchThreads(threads, query, threadLimit)),
    [tab, threads, query, threadLimit],
  );

  const matchedDocs = useMemo(
    () => (tab === "gesprekken" ? [] : searchDocuments(docs, query, categoryLabels, docLimit)),
    [tab, docs, query, categoryLabels, docLimit],
  );

  const flatItems = useMemo<FlatItem[]>(() => {
    const items: FlatItem[] = [];
    for (const m of matchedThreads) {
      items.push({ kind: "thread", id: `t:${m.thread.id}`, threadId: m.thread.id });
    }
    for (const d of matchedDocs) {
      items.push({ kind: "doc", id: `d:${d.id}`, doc: d });
    }
    return items;
  }, [matchedThreads, matchedDocs]);

  useEffect(() => {
    setActiveIndex(0);
  }, [query, tab, open]);

  useEffect(() => {
    if (!open) return;
    const node = itemRefs.current[activeIndex];
    if (node) {
      node.scrollIntoView({ block: "nearest" });
    }
  }, [activeIndex, open]);

  useEffect(() => {
    if (!open) return;
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") {
        e.preventDefault();
        onClose();
      } else if (e.key === "ArrowDown") {
        e.preventDefault();
        setActiveIndex((prev) => (flatItems.length === 0 ? 0 : (prev + 1) % flatItems.length));
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        setActiveIndex((prev) =>
          flatItems.length === 0 ? 0 : (prev - 1 + flatItems.length) % flatItems.length,
        );
      } else if (e.key === "Enter" && flatItems.length > 0) {
        const active = flatItems[activeIndex];
        if (!active) return;
        e.preventDefault();
        if (active.kind === "thread") {
          onSelectThread(active.threadId);
        } else {
          onAskDocument(active.doc);
        }
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, flatItems, activeIndex, onClose, onSelectThread, onAskDocument]);

  if (!open) return null;

  const totalMatches = matchedThreads.length + matchedDocs.length;
  const tabs: { id: SearchTab; label: string }[] = [
    { id: "alles", label: "Alles" },
    { id: "gesprekken", label: "Gesprekken" },
    { id: "documenten", label: "Documenten" },
  ];

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Zoek in gesprekken en documenten"
      className="fixed inset-0 z-[70] flex items-start justify-center bg-slate-900/35 px-4 pt-[12vh] backdrop-blur-[2px]"
      onClick={onClose}
    >
      <div
        className="flex w-full max-w-xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-[0_24px_70px_-16px_rgba(15,23,42,0.28)] dark:border-white/10 dark:bg-[#14171d] dark:shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Zoekbalk */}
        <div className="flex items-center gap-3 border-b border-slate-200/80 px-4 py-3 dark:border-white/[0.08]">
          <IconSearch className="h-4 w-4 shrink-0 text-slate-400 dark:text-neutral-500" />
          <input
            ref={inputRef}
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Zoek in gesprekken en documenten…"
            className="min-w-0 flex-1 bg-transparent text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none dark:text-neutral-100 dark:placeholder:text-neutral-500"
          />
          {query && (
            <button
              type="button"
              aria-label="Zoekterm wissen"
              onClick={() => {
                setQuery("");
                inputRef.current?.focus();
              }}
              className="rounded-md p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-white/10 dark:hover:text-neutral-200"
            >
              <IconX className="h-3.5 w-3.5" />
            </button>
          )}
          <kbd className="hidden rounded-md border border-slate-200 bg-slate-50 px-1.5 py-0.5 text-[10px] font-medium text-slate-500 sm:inline-block dark:border-white/10 dark:bg-white/[0.05] dark:text-neutral-400">
            Esc
          </kbd>
        </div>

        {/* Filtertabs */}
        <div className="flex items-center gap-1 border-b border-slate-100 px-3 py-2 dark:border-white/[0.06]">
          {tabs.map((t) => {
            const active = tab === t.id;
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => setTab(t.id)}
                className={`rounded-lg px-2.5 py-1 text-xs font-medium transition-colors ${
                  active
                    ? "bg-navy-50 text-navy-900 dark:bg-white/10 dark:text-white"
                    : "text-slate-500 hover:bg-slate-100 hover:text-slate-800 dark:text-neutral-400 dark:hover:bg-white/[0.05] dark:hover:text-neutral-200"
                }`}
              >
                {t.label}
              </button>
            );
          })}
        </div>

        {/* Resultatenlijst */}
        <div className="max-h-[56vh] overflow-y-auto px-2 py-2">
          {totalMatches === 0 && !loadingDocs ? (
            <div className="px-4 py-10 text-center">
              <p className="text-sm font-medium text-slate-700 dark:text-neutral-200">
                Geen resultaten gevonden
              </p>
              <p className="mt-1 text-xs text-slate-400 dark:text-neutral-500">
                {hasQuery
                  ? `Niets toegankelijks gevonden voor “${query.trim()}”.`
                  : "Start een gesprek of bekijk uw toegestane documenten."}
              </p>
            </div>
          ) : (
            <div className="space-y-3">
              {matchedThreads.length > 0 && (
                <section aria-label="Gesprekken">
                  <p className="px-2.5 pb-1 text-[10px] font-semibold uppercase tracking-[0.12em] text-slate-400 dark:text-neutral-500">
                    {hasQuery ? "Gesprekken" : "Recente gesprekken"}
                  </p>
                  <div className="space-y-0.5">
                    {matchedThreads.map((match, idx) => {
                      const isActive = activeIndex === idx;
                      return (
                        <div
                          key={match.thread.id}
                          ref={(el) => {
                            itemRefs.current[idx] = el;
                          }}
                          onMouseEnter={() => setActiveIndex(idx)}
                          onClick={() => onSelectThread(match.thread.id)}
                          role="button"
                          tabIndex={-1}
                          className={`group flex cursor-pointer items-center gap-3 rounded-xl px-2.5 py-2 transition-colors ${
                            isActive
                              ? "bg-navy-50 text-navy-900 dark:bg-white/[0.08] dark:text-white"
                              : "text-slate-700 hover:bg-slate-50 dark:text-neutral-200 dark:hover:bg-white/[0.04]"
                          }`}
                        >
                          <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-slate-100 text-slate-500 dark:bg-white/[0.06] dark:text-neutral-400">
                            {match.thread.pinned ? (
                              <IconPin className="h-3.5 w-3.5 text-navy-700 dark:text-sky-300" />
                            ) : (
                              <IconMessageSquare className="h-3.5 w-3.5" />
                            )}
                          </span>
                          <div className="min-w-0 flex-1">
                            <p className="truncate text-[13px] font-medium">
                              {match.thread.title}
                            </p>
                            {match.snippet && (
                              <p className="truncate text-[11px] text-slate-500 dark:text-neutral-400">
                                {match.snippet}
                              </p>
                            )}
                          </div>
                          <IconChevronRight
                            className={`h-3.5 w-3.5 shrink-0 transition-opacity ${
                              isActive
                                ? "text-navy-700 opacity-100 dark:text-neutral-200"
                                : "opacity-0 group-hover:opacity-60"
                            }`}
                          />
                        </div>
                      );
                    })}
                  </div>
                </section>
              )}

              {tab !== "gesprekken" && loadingDocs && matchedDocs.length === 0 && (
                <p className="px-2.5 py-3 text-xs text-slate-400">Documenten laden…</p>
              )}

              {matchedDocs.length > 0 && (
                <section aria-label="Documenten">
                  <p className="px-2.5 pb-1 text-[10px] font-semibold uppercase tracking-[0.12em] text-slate-400 dark:text-neutral-500">
                    Documenten
                  </p>
                  <div className="space-y-0.5">
                    {matchedDocs.map((doc, docIdx) => {
                      const idx = matchedThreads.length + docIdx;
                      const isActive = activeIndex === idx;
                      const outdated = isOutdatedStatus(doc.status_note);
                      const catLabel = categoryLabels[doc.category] ?? doc.category;
                      return (
                        <div
                          key={doc.id}
                          ref={(el) => {
                            itemRefs.current[idx] = el;
                          }}
                          onMouseEnter={() => setActiveIndex(idx)}
                          onClick={() => onAskDocument(doc)}
                          role="button"
                          tabIndex={-1}
                          className={`group flex cursor-pointer items-center gap-3 rounded-xl px-2.5 py-2 transition-colors ${
                            isActive
                              ? "bg-navy-50 text-navy-900 dark:bg-white/[0.08] dark:text-white"
                              : "text-slate-700 hover:bg-slate-50 dark:text-neutral-200 dark:hover:bg-white/[0.04]"
                          }`}
                        >
                          <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-slate-100 text-slate-500 dark:bg-white/[0.06] dark:text-neutral-400">
                            <IconFileText className="h-3.5 w-3.5" />
                          </span>
                          <div className="min-w-0 flex-1">
                            <div className="flex items-center gap-2">
                              <span className="truncate text-[13px] font-medium">
                                {doc.title}
                              </span>
                              {outdated && (
                                <span className="shrink-0 rounded-full border border-amber-300 bg-amber-50 px-1.5 py-px text-[10px] font-medium text-amber-800 dark:border-amber-500/30 dark:bg-amber-500/15 dark:text-amber-300">
                                  Verouderd
                                </span>
                              )}
                            </div>
                            <p className="truncate text-[11px] text-slate-500 dark:text-neutral-400">
                              {doc.file_type.toUpperCase()} · {doc.document_date} · {catLabel}
                            </p>
                          </div>
                          <button
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation();
                              onInspectDocument(doc);
                            }}
                            className="shrink-0 rounded-lg border border-slate-200 bg-white px-2 py-1 text-[11px] font-medium text-slate-600 opacity-80 transition-colors hover:border-navy-200 hover:bg-navy-50 hover:text-navy-900 hover:opacity-100 dark:border-white/10 dark:bg-white/[0.04] dark:text-neutral-300 dark:hover:bg-white/10"
                          >
                            Inzien
                          </button>
                        </div>
                      );
                    })}
                  </div>
                </section>
              )}
            </div>
          )}
        </div>

        {/* Subtiele voettekst */}
        <div className="flex items-center justify-between border-t border-slate-100 bg-slate-50/60 px-4 py-2 text-[11px] text-slate-400 dark:border-white/[0.06] dark:bg-white/[0.02] dark:text-neutral-500">
          <span>↑↓ navigeren · Enter vragen · Esc sluiten</span>
          <span className="tabular-nums">
            {totalMatches} {totalMatches === 1 ? "resultaat" : "resultaten"}
          </span>
        </div>
      </div>
    </div>
  );
}
