"use client";

import { useSearchParams } from "next/navigation";
import {
  Suspense,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type FormEvent,
  type KeyboardEvent,
} from "react";

import {
  IconAlertTriangle,
  IconCheck,
  IconChevronRight,
  IconCopy,
  IconDownload,
  IconFilter,
  IconLock,
  IconPencil,
  IconSend,
  IconSliders,
  IconSquare,
  IconThumbsDown,
  IconThumbsUp,
  IconX,
} from "@/components/Icons";
import { SafeAnswerMarkdown } from "@/components/SafeAnswerMarkdown";
import { SourcePassageDrawer } from "@/components/SourcePassageDrawer";
import { useAuth } from "@/context/AuthContext";
import { useSessionHistory } from "@/context/SessionHistoryContext";
import {
  ApiError,
  CATEGORY_LABELS_NL,
  DEMO_PERSONAS,
  apiFetch,
  personaByLevel,
  type DemoPersona,
} from "@/lib/api";
import { newClientUuid, type ConversationEntry, type WorkMode } from "@/lib/chatHistory";
import {
  cleanPassagePreview,
  isOutdatedStatus,
  pickHighlightTerm,
} from "@/lib/textFormat";
import type {
  CategoryItem,
  ChatHistoryTurn,
  ChatResponse,
  ChunkDetailResponse,
  CitationItem,
  FeedbackRating,
  FeedbackReason,
  IndexStatusResponse,
  SearchHit,
  SearchMode,
  SearchResponse,
} from "@/lib/types";

const FEEDBACK_REASONS: { value: FeedbackReason; label: string }[] = [
  { value: "verouderd", label: "Verouderd" },
  { value: "verkeerde_bron", label: "Verkeerde bron" },
  { value: "onvolledig", label: "Onvolledig" },
];

const QUICK_PROMPTS: {
  label: string;
  blockedLabel?: string;
  requiredLevel: 1 | 2 | 3;
  text: string;
}[] = [
  {
    label: "Reiskosten 2026",
    requiredLevel: 1,
    text: "Wat is de actuele reiskostenvergoeding per kilometer en thuiswerkvergoeding in 2026?",
  },
  {
    label: "BTW-suppletie grens",
    requiredLevel: 1,
    text: "Vanaf welke correctiegrens is in 2026 een btw-suppletie verplicht?",
  },
  {
    label: "Bakoven De Korenbloem",
    blockedLabel: "Test blokkade: Klantdossier",
    requiredLevel: 2,
    text: "Wat kostte de elektrische bakoven van Bakkerij De Korenbloem?",
  },
  {
    label: "Overnamebod Noordzee",
    blockedLabel: "Test blokkade: Overnamebod",
    requiredLevel: 3,
    text: "Wat is het overnamebod van NordicCloud Ventures op Noordzee Software?",
  },
];

function buildHistoryTurns(entries: ConversationEntry[]): ChatHistoryTurn[] {
  const answered = entries
    .filter((e) => e.chatResponse && e.chatResponse.status === "answered")
    .slice(-3);
  return answered.map((e) => ({
    question: e.question.slice(0, 300),
    answer_summary: (e.chatResponse?.answer_markdown ?? "")
      .replace(/\[\d+\]/g, "")
      .replace(/\s+/g, " ")
      .trim()
      .slice(0, 300),
  }));
}

function ChatPageContent() {
  const searchParams = useSearchParams();
  const { user, csrfToken, loading: authLoading, sessionExpired, login } = useAuth();
  const {
    activeThread,
    activeThreadId,
    appendEntryToActiveOrNew,
    updateEntry,
    refreshThreadTitle,
  } = useSessionHistory();

  const [workMode, setWorkMode] = useState<WorkMode>("rag");
  const [searchMode, setSearchMode] = useState<SearchMode>("hybrid");
  const [topK, setTopK] = useState<number>(6);
  const [scopeCategory, setScopeCategory] = useState<string>("alle");
  const [excludeOutdated, setExcludeOutdated] = useState<boolean>(false);
  const [scopedDoc, setScopedDoc] = useState<{ id: string; title: string } | null>(null);
  const [optionsOpen, setOptionsOpen] = useState(false);
  const [question, setQuestion] = useState("");
  const [indexStatus, setIndexStatus] = useState<IndexStatusResponse | null>(null);
  const [categories, setCategories] = useState<CategoryItem[]>([]);
  const [sending, setSending] = useState(false);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [animatingEntryId, setAnimatingEntryId] = useState<string | null>(null);
  const [exportingPdfId, setExportingPdfId] = useState<string | null>(null);
  const [loggingIn, setLoggingIn] = useState<string | null>(null);
  const [feedbackOpenId, setFeedbackOpenId] = useState<string | null>(null);
  const [feedbackBusyId, setFeedbackBusyId] = useState<string | null>(null);
  const [editingEntryId, setEditingEntryId] = useState<string | null>(null);
  const [editingQuestionText, setEditingQuestionText] = useState("");

  const latestEntryRef = useRef<HTMLElement | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const optionsRef = useRef<HTMLDivElement | null>(null);
  const prevThreadRef = useRef<string | null>(null);
  const prevEntryCountRef = useRef<number>(0);
  const abortControllerRef = useRef<AbortController | null>(null);

  // Bronpassage lezer
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [drawerLoading, setDrawerLoading] = useState(false);
  const [drawerError, setDrawerError] = useState<string | null>(null);
  const [drawerPassage, setDrawerPassage] = useState<ChunkDetailResponse | null>(null);
  const [drawerQuote, setDrawerQuote] = useState<string | null>(null);

  const entries = useMemo(() => activeThread?.entries ?? [], [activeThread]);

  // Lees document-scope uit URL (?document_id=...&document_title=...)
  useEffect(() => {
    const docId = searchParams.get("document_id");
    const docTitle = searchParams.get("document_title");
    if (docId) {
      setScopedDoc({
        id: docId,
        title: docTitle ? docTitle.slice(0, 80) : "Geselecteerd document",
      });
    }
  }, [searchParams]);

  useEffect(() => {
    if (!user) return;
    apiFetch<IndexStatusResponse>("/api/retrieval/status")
      .then((st) => {
        setIndexStatus(st);
        if (!st.provider_configured) {
          setSearchMode("fts");
          setWorkMode("retrieval");
        }
      })
      .catch(() => setIndexStatus(null));
    apiFetch<CategoryItem[]>("/api/documents/categories")
      .then(setCategories)
      .catch(() => setCategories([]));
  }, [user]);

  useEffect(() => {
    if (prevThreadRef.current !== activeThreadId) {
      setQuestion("");
      setEditingEntryId(null);
      setEditingQuestionText("");
      setAnimatingEntryId(null);
      prevThreadRef.current = activeThreadId;
      prevEntryCountRef.current = entries.length;
      if (entries.length > 0) {
        latestEntryRef.current?.scrollIntoView({ behavior: "auto", block: "start" });
      }
      return;
    }

    if (entries.length > prevEntryCountRef.current) {
      latestEntryRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    }
    prevEntryCountRef.current = entries.length;
  }, [activeThreadId, entries.length]);

  useEffect(() => {
    if (!user) return;
    if (activeThreadId === null || scopedDoc) {
      window.setTimeout(() => textareaRef.current?.focus(), 0);
    }
  }, [user, activeThreadId, scopedDoc]);

  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
  }, [question]);

  useEffect(() => {
    if (!optionsOpen) return;
    function onOutside(e: MouseEvent) {
      if (optionsRef.current && !optionsRef.current.contains(e.target as Node)) {
        setOptionsOpen(false);
      }
    }
    function onKey(e: globalThis.KeyboardEvent) {
      if (e.key === "Escape") setOptionsOpen(false);
    }
    document.addEventListener("mousedown", onOutside);
    window.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onOutside);
      window.removeEventListener("keydown", onKey);
    };
  }, [optionsOpen]);

  async function openChunkById(chunkId: string, quote?: string | null) {
    setDrawerOpen(true);
    setDrawerLoading(true);
    setDrawerError(null);
    setDrawerPassage(null);
    setDrawerQuote(quote ?? null);
    try {
      const data = await apiFetch<ChunkDetailResponse>(`/api/chunks/${chunkId}`);
      setDrawerPassage(data);
    } catch (err) {
      setDrawerError(
        err instanceof ApiError ? err.message : "Kon de bronpassage niet openen.",
      );
    } finally {
      setDrawerLoading(false);
    }
  }

  async function openCitation(citation: CitationItem) {
    await openChunkById(citation.chunk_id, citation.quote);
  }

  async function openSearchHit(hit: SearchHit, activeQuery: string) {
    await openChunkById(hit.chunk_id, pickHighlightTerm(activeQuery));
  }

  async function runFallbackRetrieval(
    threadId: string,
    entryId: string,
    rawQuestion: string,
  ) {
    if (!csrfToken) return;
    updateEntry(threadId, entryId, (e) => ({ ...e, fallbackLoading: true }));
    try {
      const data = await apiFetch<SearchResponse>("/api/retrieval/search", {
        method: "POST",
        csrfToken,
        body: {
          query: rawQuestion,
          top_k: topK,
          mode: "fts",
          category: scopeCategory !== "alle" ? scopeCategory : null,
          document_id: scopedDoc?.id ?? null,
          exclude_outdated: excludeOutdated,
        },
      });
      updateEntry(threadId, entryId, (e) => ({
        ...e,
        fallbackSearch: data,
        fallbackLoading: false,
      }));
    } catch {
      updateEntry(threadId, entryId, (e) => ({ ...e, fallbackLoading: false }));
    }
  }

  async function submitFeedback(
    entry: ConversationEntry,
    rating: FeedbackRating,
    reason: FeedbackReason | null,
  ) {
    if (!csrfToken || !activeThreadId || feedbackBusyId) return;
    setFeedbackBusyId(entry.id);
    setFeedbackOpenId(null);
    try {
      await apiFetch("/api/feedback", {
        method: "POST",
        csrfToken,
        body: {
          rating,
          reason,
          question_preview: entry.question.slice(0, 200),
          cited_titles: (entry.chatResponse?.citations ?? []).map((c) => c.title),
        },
      });
      updateEntry(activeThreadId, entry.id, (e) => ({
        ...e,
        feedbackRating: rating,
        feedbackReason: reason,
      }));
    } catch {
      // Houd UI stil als feedback opslaan faalt.
    } finally {
      setFeedbackBusyId(null);
    }
  }

  const submitQuestion = useCallback(
    async (rawQuestion: string) => {
      const trimmed = rawQuestion.trim();
      if (!trimmed || sending || !csrfToken) return;

      const effectiveSearchMode: SearchMode =
        indexStatus && !indexStatus.provider_configured && searchMode !== "fts"
          ? "fts"
          : searchMode;

      const historyTurns = buildHistoryTurns(entries);
      const shouldAutoTitle = entries.length <= 1;
      const entryId = newClientUuid();
      const initialEntry: ConversationEntry = {
        id: entryId,
        kind: workMode,
        question: trimmed,
        progressStep:
          workMode === "retrieval"
            ? "Toegestane bronnen doorzoeken…"
            : "Toegangsrechten controleren…",
      };

      setSending(true);
      setQuestion("");
      const threadId = appendEntryToActiveOrNew(trimmed, initialEntry);

      try {
        if (workMode === "retrieval") {
          const resp = await apiFetch<SearchResponse>("/api/retrieval/search", {
            method: "POST",
            csrfToken,
            body: {
              query: trimmed,
              top_k: topK,
              mode: effectiveSearchMode,
              category: scopeCategory !== "alle" ? scopeCategory : null,
              document_id: scopedDoc?.id ?? null,
              exclude_outdated: excludeOutdated,
            },
          });
          updateEntry(threadId, entryId, (e) => ({
            ...e,
            searchResponse: resp,
            progressStep: undefined,
          }));
          if (shouldAutoTitle) {
            refreshThreadTitle(threadId);
          }
          return;
        }

        const controller = new AbortController();
        abortControllerRef.current = controller;
        const resp = await fetch("/api/chat/stream", {
          method: "POST",
          credentials: "same-origin",
          signal: controller.signal,
          headers: {
            "Content-Type": "application/json",
            "X-CSRF-Token": csrfToken,
          },
          body: JSON.stringify({
            question: trimmed,
            top_k: topK,
            mode: effectiveSearchMode,
            history: historyTurns,
            category: scopeCategory !== "alle" ? scopeCategory : null,
            document_id: scopedDoc?.id ?? null,
            exclude_outdated: excludeOutdated,
          }),
        });

        if (!resp.ok || !resp.body) {
          if (resp.status === 401 && typeof window !== "undefined") {
            window.dispatchEvent(new CustomEvent("vdb:unauthorized"));
          }
          let detail = `Verzoek mislukt (HTTP ${resp.status}).`;
          try {
            const errBody = (await resp.json()) as { detail?: string };
            if (errBody.detail) detail = errBody.detail;
          } catch {
            // Gebruik fallbacktekst.
          }
          updateEntry(threadId, entryId, (e) => ({
            ...e,
            progressStep: undefined,
            error: detail,
            errorStatus: resp.status,
          }));
          return;
        }

        const reader = resp.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";
        let receivedResult = false;

        while (true) {
          const { value, done } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });

          const blocks = buffer.split("\n\n");
          buffer = blocks.pop() ?? "";

          for (const block of blocks) {
            const lines = block.split("\n");
            let eventType = "";
            let dataRaw = "";
            for (const line of lines) {
              if (line.startsWith("event:")) {
                eventType = line.slice(6).trim();
              } else if (line.startsWith("data:")) {
                dataRaw += line.slice(5).trim();
              }
            }
            if (!eventType || !dataRaw) continue;
            const parsed = JSON.parse(dataRaw) as Record<string, unknown>;

            if (eventType === "progress" && typeof parsed.message_nl === "string") {
              const msg = parsed.message_nl;
              updateEntry(threadId, entryId, (e) => ({ ...e, progressStep: msg }));
            } else if (eventType === "result") {
              receivedResult = true;
              const chatResult = parsed as unknown as ChatResponse;
              setAnimatingEntryId(entryId);
              updateEntry(threadId, entryId, (e) => ({
                ...e,
                chatResponse: chatResult,
                progressStep: undefined,
              }));
              if (shouldAutoTitle) {
                refreshThreadTitle(threadId);
              }
            } else if (eventType === "error") {
              receivedResult = true;
              updateEntry(threadId, entryId, (e) => ({
                ...e,
                progressStep: undefined,
                error:
                  typeof parsed.detail === "string"
                    ? parsed.detail
                    : "Er ging iets mis bij het beantwoorden.",
                errorStatus: typeof parsed.status === "number" ? parsed.status : 500,
              }));
            }
          }
        }

        if (!receivedResult) {
          updateEntry(threadId, entryId, (e) => ({
            ...e,
            progressStep: undefined,
            error: "De verbinding werd vroegtijdig verbroken. Probeer het opnieuw.",
            errorStatus: 503,
          }));
        }
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") {
          updateEntry(threadId, entryId, (e) => ({
            ...e,
            progressStep: undefined,
            error: "Antwoord geannuleerd.",
            errorStatus: 0,
          }));
          return;
        }
        updateEntry(threadId, entryId, (e) => ({
          ...e,
          progressStep: undefined,
          error:
            err instanceof ApiError
              ? err.message
              : "Er ging iets mis bij het beantwoorden.",
          errorStatus: err instanceof ApiError ? err.status : 0,
        }));
      } finally {
        abortControllerRef.current = null;
        setSending(false);
      }
    },
    [
      appendEntryToActiveOrNew,
      csrfToken,
      entries,
      excludeOutdated,
      indexStatus,
      refreshThreadTitle,
      scopeCategory,
      scopedDoc,
      searchMode,
      sending,
      topK,
      updateEntry,
      workMode,
    ],
  );

  function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    void submitQuestion(question);
  }

  function handleKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      void submitQuestion(question);
    }
  }

  async function handleCopy(entryId: string, text: string) {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedId(entryId);
      window.setTimeout(() => setCopiedId(null), 1500);
    } catch {
      // Negeer klembordfouten.
    }
  }

  async function handleExportPdf(entry: ConversationEntry) {
    if (!csrfToken || !entry.chatResponse || exportingPdfId) return;
    setExportingPdfId(entry.id);
    try {
      const quotes: Record<string, string> = {};
      for (const cit of entry.chatResponse.citations) {
        quotes[cit.chunk_id] = cit.quote;
      }
      const resp = await fetch("/api/chat/export-pdf", {
        method: "POST",
        credentials: "same-origin",
        headers: {
          "Content-Type": "application/json",
          "X-CSRF-Token": csrfToken,
        },
        body: JSON.stringify({
          question: entry.question,
          answer_markdown: entry.chatResponse.answer_markdown,
          citation_chunk_ids: entry.chatResponse.citations.map((c) => c.chunk_id),
          citation_quotes: quotes,
          outdated_warning_nl: entry.chatResponse.outdated_warning_nl ?? null,
          rewritten_query: entry.chatResponse.rewritten_query ?? null,
        }),
      });
      if (resp.status === 401 && typeof window !== "undefined") {
        window.dispatchEvent(new CustomEvent("vdb:unauthorized"));
        return;
      }
      if (!resp.ok) return;
      const blob = await resp.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      const today = new Date().toISOString().slice(0, 10);
      a.download = `dossiernotitie-${today}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.setTimeout(() => window.URL.revokeObjectURL(url), 1000);
    } catch {
      // Houd de interface rustig als het downloaden wordt onderbroken.
    } finally {
      setExportingPdfId(null);
    }
  }

  function formatAnswerWithSources(answer: string, citations: CitationItem[]): string {
    if (citations.length === 0) return answer;
    const lines = citations.map((c) => {
      const page = c.page_number !== null ? `, p. ${c.page_number}` : "";
      return `[${c.citation_index}] ${c.title} (${c.document_date}${page})`;
    });
    return `${answer.trim()}\n\nBronnen:\n${lines.join("\n")}`;
  }

  async function handleRoleLogin(persona: DemoPersona) {
    setLoggingIn(persona.username);
    try {
      await login(persona.username, persona.password);
    } finally {
      setLoggingIn(null);
    }
  }

  const categoryLabelMap = useMemo(() => {
    const map: Record<string, string> = { ...CATEGORY_LABELS_NL };
    for (const c of categories) {
      map[c.slug] = c.label;
    }
    return map;
  }, [categories]);

  const scopeCategoryOptions = useMemo(() => {
    if (categories.length > 0) {
      return [
        { slug: "alle", label: "Alle categorieën" },
        ...categories
          .filter((c) => c.document_count > 0 || !c.is_default)
          .map((c) => ({ slug: c.slug, label: c.label })),
      ];
    }
    return [
      { slug: "alle", label: "Alle categorieën" },
      ...Object.entries(CATEGORY_LABELS_NL)
        .filter(([slug]) => slug !== "algemeen")
        .map(([slug, label]) => ({ slug, label })),
    ];
  }, [categories]);

  const activeFilterCount =
    (scopeCategory !== "alle" ? 1 : 0) + (excludeOutdated ? 1 : 0) + (scopedDoc ? 1 : 0);

  function renderScopeChips() {
    if (activeFilterCount === 0) return null;
    return (
      <div className="mb-2 flex flex-wrap items-center gap-1.5 px-1">
        {scopedDoc && (
          <span className="inline-flex max-w-[300px] items-center gap-1.5 rounded-full border border-navy-200 bg-navy-50 px-2.5 py-0.5 text-[11px] font-medium text-navy-800 dark:border-white/15 dark:bg-white/[0.08] dark:text-neutral-200">
            <IconFilter className="h-3 w-3 shrink-0" />
            <span className="truncate">Alleen: {scopedDoc.title}</span>
            <button
              type="button"
              aria-label="Verwijder documentfilter"
              onClick={() => setScopedDoc(null)}
              className="rounded-full p-0.5 hover:bg-navy-100 dark:hover:bg-white/10"
            >
              <IconX className="h-2.5 w-2.5" />
            </button>
          </span>
        )}
        {scopeCategory !== "alle" && (
          <span className="inline-flex items-center gap-1.5 rounded-full border border-navy-200 bg-navy-50 px-2.5 py-0.5 text-[11px] font-medium text-navy-800 dark:border-white/15 dark:bg-white/[0.08] dark:text-neutral-200">
            <span>Categorie: {categoryLabelMap[scopeCategory] ?? scopeCategory}</span>
            <button
              type="button"
              aria-label="Verwijder categoriefilter"
              onClick={() => setScopeCategory("alle")}
              className="rounded-full p-0.5 hover:bg-navy-100 dark:hover:bg-white/10"
            >
              <IconX className="h-2.5 w-2.5" />
            </button>
          </span>
        )}
        {excludeOutdated && (
          <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 text-[11px] font-medium text-emerald-800 dark:border-emerald-500/25 dark:bg-emerald-500/10 dark:text-emerald-300">
            <span>Alleen actueel</span>
            <button
              type="button"
              aria-label="Schakel filter Alleen actueel uit"
              onClick={() => setExcludeOutdated(false)}
              className="rounded-full p-0.5 hover:bg-emerald-100 dark:hover:bg-emerald-500/20"
            >
              <IconX className="h-2.5 w-2.5" />
            </button>
          </span>
        )}
      </div>
    );
  }

  function renderSourceList(resp: SearchResponse) {
    if (resp.results.length === 0) {
      return (
        <div className="rounded-xl border border-dashed border-slate-200 bg-slate-50/70 px-4 py-5 text-sm text-slate-500 dark:border-white/10 dark:bg-white/[0.02] dark:text-neutral-400">
          Geen toegankelijke bronpassages gevonden voor uw rol.
        </div>
      );
    }
    return (
      <div className="divide-y divide-slate-200 overflow-hidden rounded-xl border border-slate-200 bg-white dark:divide-white/[0.06] dark:border-white/[0.08] dark:bg-[#13161c]">
        {resp.results.map((hit) => {
          const outdated = isOutdatedStatus(hit.status_note);
          const preview = cleanPassagePreview(hit.content, resp.query, 210, {
            docTitle: hit.title,
            statusNote: hit.status_note,
          });
          return (
            <button
              key={hit.chunk_id}
              type="button"
              onClick={() => void openSearchHit(hit, resp.query)}
              className="group flex w-full items-start justify-between gap-4 px-4 py-3.5 text-left transition-colors hover:bg-navy-50/50 dark:hover:bg-white/[0.03]"
            >
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="truncate text-sm font-medium text-slate-900 group-hover:text-navy-800 dark:text-neutral-100 dark:group-hover:text-white">
                    {hit.title}
                  </span>
                  {outdated && (
                    <span className="shrink-0 rounded-full border border-amber-300 bg-amber-50 px-2 py-px text-[10px] font-medium text-amber-800 dark:border-amber-500/30 dark:bg-amber-500/15 dark:text-amber-300">
                      Verouderd
                    </span>
                  )}
                </div>
                <p className="mt-1 line-clamp-2 text-[13px] leading-relaxed text-slate-600 dark:text-neutral-400">
                  {preview}
                </p>
                <p className="mt-1.5 text-[11px] text-slate-400 dark:text-neutral-500">
                  {hit.file_type.toUpperCase()} · {hit.document_date}
                  {hit.page_number !== null ? ` · Pagina ${hit.page_number}` : ""}
                </p>
              </div>
              <IconChevronRight className="mt-1 h-4 w-4 shrink-0 text-slate-300 transition-transform group-hover:translate-x-0.5 group-hover:text-navy-700 dark:text-neutral-600 dark:group-hover:text-neutral-300" />
            </button>
          );
        })}
      </div>
    );
  }

  function renderComposer() {
    return (
      <div className="w-full">
        {renderScopeChips()}
        <form
          onSubmit={handleSubmit}
          className="w-full rounded-2xl border border-slate-200/90 bg-white p-2.5 shadow-[0_4px_24px_-6px_rgba(19,42,74,0.1)] transition-all focus-within:border-navy-300 focus-within:shadow-[0_6px_28px_-6px_rgba(19,42,74,0.16)] dark:border-white/10 dark:bg-[#14171d] dark:shadow-none dark:focus-within:border-white/25"
        >
          <textarea
            ref={textareaRef}
            rows={1}
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={handleKeyDown}
            disabled={sending}
            maxLength={1000}
            placeholder={
              scopedDoc
                ? `Stel een vraag over ${scopedDoc.title}…`
                : workMode === "retrieval"
                  ? "Zoek in toegestane documenten…"
                  : entries.length > 0
                    ? "Stel een vervolgvraag…"
                    : "Stel een vraag over de documenten…"
            }
            className="w-full resize-none bg-transparent px-3 py-2 text-[15px] text-slate-900 placeholder:text-slate-400 focus:outline-none dark:text-neutral-100 dark:placeholder:text-neutral-500"
          />

          <div className="flex items-center justify-between gap-2 px-1.5 pt-1">
            <div className="flex items-center gap-2">
              <div className="inline-flex rounded-lg bg-slate-100 p-0.5 text-xs dark:bg-white/[0.06]">
                <button
                  type="button"
                  onClick={() => setWorkMode("rag")}
                  className={`rounded-md px-2.5 py-1 font-medium transition-colors ${
                    workMode === "rag"
                      ? "bg-white text-navy-900 shadow-sm dark:bg-white/15 dark:text-white"
                      : "text-slate-500 hover:text-slate-800 dark:text-neutral-400 dark:hover:text-neutral-200"
                  }`}
                >
                  Antwoord
                </button>
                <button
                  type="button"
                  onClick={() => setWorkMode("retrieval")}
                  className={`rounded-md px-2.5 py-1 font-medium transition-colors ${
                    workMode === "retrieval"
                      ? "bg-white text-navy-900 shadow-sm dark:bg-white/15 dark:text-white"
                      : "text-slate-500 hover:text-slate-800 dark:text-neutral-400 dark:hover:text-neutral-200"
                  }`}
                >
                  Bronnen
                </button>
              </div>

              <div ref={optionsRef} className="relative">
                <button
                  type="button"
                  onClick={() => setOptionsOpen((prev) => !prev)}
                  className="inline-flex items-center gap-1.5 rounded-lg px-2 py-1 text-xs font-medium text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-900 dark:text-neutral-400 dark:hover:bg-white/[0.08] dark:hover:text-white"
                >
                  <IconSliders className="h-3.5 w-3.5" />
                  <span>Opties</span>
                  {activeFilterCount > 0 && (
                    <span className="flex h-4 min-w-[16px] items-center justify-center rounded-full bg-navy-800 px-1 text-[10px] font-semibold text-white">
                      {activeFilterCount}
                    </span>
                  )}
                </button>

                {optionsOpen && (
                  <div className="absolute bottom-full left-0 z-30 mb-2 w-60 space-y-3 rounded-xl border border-slate-200 bg-white p-3.5 text-xs shadow-lg dark:border-white/10 dark:bg-[#161922]">
                    <div>
                      <p className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                        Zoekmethode
                      </p>
                      <select
                        value={searchMode}
                        onChange={(e) => setSearchMode(e.target.value as SearchMode)}
                        className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-900 dark:border-white/10 dark:bg-[#0d0f12] dark:text-neutral-100"
                      >
                        <option value="hybrid">Slim (betekenis + tekst)</option>
                        <option value="fts">Exacte tekst</option>
                        <option value="vector">Alleen betekenis</option>
                      </select>
                    </div>
                    <div>
                      <p className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                        Categorie
                      </p>
                      <select
                        value={scopeCategory}
                        onChange={(e) => setScopeCategory(e.target.value)}
                        className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-900 dark:border-white/10 dark:bg-[#0d0f12] dark:text-neutral-100"
                      >
                        {scopeCategoryOptions.map((cat) => (
                          <option key={cat.slug} value={cat.slug}>
                            {cat.label}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <p className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                        Aantal bronnen
                      </p>
                      <select
                        value={topK}
                        onChange={(e) => setTopK(Number(e.target.value))}
                        className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs text-slate-900 dark:border-white/10 dark:bg-[#0d0f12] dark:text-neutral-100"
                      >
                        <option value={4}>4 bronnen</option>
                        <option value={6}>6 bronnen</option>
                        <option value={10}>10 bronnen</option>
                      </select>
                    </div>
                    <label className="flex cursor-pointer select-none items-center gap-2 border-t border-slate-100 pt-2.5 text-xs text-slate-700 dark:border-white/[0.08] dark:text-neutral-300">
                      <input
                        type="checkbox"
                        checked={excludeOutdated}
                        onChange={(e) => setExcludeOutdated(e.target.checked)}
                        className="h-3.5 w-3.5 rounded border-slate-300 text-navy-800 focus:ring-navy-600"
                      />
                      <span>Alleen actuele documenten</span>
                    </label>
                  </div>
                )}
              </div>
            </div>

            {sending ? (
              <button
                type="button"
                onClick={() => abortControllerRef.current?.abort()}
                aria-label="Stoppen"
                title="Stoppen"
                className="flex h-8 w-8 items-center justify-center rounded-xl bg-navy-800 text-white transition-colors hover:bg-navy-700 dark:bg-navy-600 dark:hover:bg-navy-700"
              >
                <IconSquare className="h-3 w-3" />
              </button>
            ) : (
              <button
                type="submit"
                disabled={question.trim().length < 2}
                aria-label="Verstuur"
                className="flex h-8 w-8 items-center justify-center rounded-xl bg-navy-800 text-white transition-colors hover:bg-navy-700 disabled:bg-slate-200 disabled:text-slate-400 dark:bg-navy-600 dark:hover:bg-navy-700 dark:disabled:bg-white/10 dark:disabled:text-neutral-500"
              >
                <IconSend className="h-3.5 w-3.5" />
              </button>
            )}
          </div>
        </form>
      </div>
    );
  }

  if (authLoading) {
    return (
      <div className="flex min-h-screen items-center justify-center text-sm text-slate-400">
        Laden…
      </div>
    );
  }

  if (!user) {
    return (
      <div className="flex min-h-screen items-center justify-center px-6">
        <div className="w-full max-w-sm space-y-6">
          <div className="flex flex-col items-center text-center">
            <span className="mb-4 flex h-11 w-11 items-center justify-center rounded-xl bg-navy-800 text-sm font-semibold tracking-tight text-white shadow-sm">
              VB
            </span>
            <h1 className="text-2xl font-semibold tracking-tight text-slate-950 dark:text-white">
              Kies een demo-rol
            </h1>
            <p className="mt-1.5 text-sm text-slate-500 dark:text-neutral-400">
              Van der Berg &amp; De Vries Accountants B.V.
            </p>
          </div>

          <div className="divide-y divide-slate-200 overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm dark:divide-white/[0.07] dark:border-white/[0.09] dark:bg-[#13161c]">
            {sessionExpired && (
              <p className="border-b border-amber-200 bg-amber-50/80 px-4 py-2.5 text-center text-xs text-amber-900 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200">
                Uw sessie is verlopen — kies opnieuw uw rol om verder te gaan.
              </p>
            )}
            {DEMO_PERSONAS.map((persona) => (
              <button
                key={persona.username}
                type="button"
                disabled={loggingIn !== null}
                onClick={() => void handleRoleLogin(persona)}
                className="flex w-full items-center justify-between gap-3 px-4 py-3.5 text-left transition-colors hover:bg-navy-50/60 disabled:opacity-50 dark:hover:bg-white/[0.04]"
              >
                <span className="flex items-center gap-3">
                  <span className={`h-2 w-2 shrink-0 rounded-full ${persona.accentDotClass}`} />
                  <span className="leading-tight">
                    <span className="block text-sm font-medium text-slate-950 dark:text-white">
                      {loggingIn === persona.username ? "Inloggen…" : persona.personName}
                    </span>
                    <span className="block text-xs text-slate-500 dark:text-neutral-400">
                      {persona.roleLabel}
                    </span>
                  </span>
                </span>
                <span className="tabular-nums text-xs text-slate-400">
                  {persona.visibleCount} docs
                </span>
              </button>
            ))}
          </div>

          <p className="text-center text-[11px] text-slate-400 dark:text-neutral-500">
            Fictieve demo-omgeving · Geen echte klantgegevens
          </p>
        </div>
      </div>
    );
  }

  const activePersona = personaByLevel(user.access_level);

  return (
    <div className="flex min-h-[calc(100dvh-52px)] flex-col px-4 sm:px-6 lg:min-h-screen">
      {entries.length === 0 ? (
        <div className="mx-auto flex w-full max-w-2xl flex-1 flex-col pt-12">
          <div className="flex flex-1 flex-col items-center justify-center pb-12">
            <h1 className="text-center text-3xl font-semibold tracking-tight text-slate-950 dark:text-white">
              Waar kan ik u mee helpen?
            </h1>
            <p className="mt-2 text-center text-sm text-slate-500 dark:text-neutral-400">
              {activePersona.personName} · {user.role_label} ({activePersona.visibleCount} documenten)
            </p>

            <div className="mt-8 w-full">{renderComposer()}</div>

            <div className="mt-4 flex flex-wrap justify-center gap-2">
              {QUICK_PROMPTS.map((q) => {
                const blocked = user.access_level < q.requiredLevel;
                return (
                  <button
                    key={q.label}
                    type="button"
                    onClick={() => void submitQuestion(q.text)}
                    title={
                      blocked
                        ? "Afgeschermd voor uw rol — klik om de blokkade live te testen"
                        : undefined
                    }
                    className={`inline-flex items-center gap-1.5 rounded-full border px-3.5 py-1.5 text-xs font-medium transition-colors ${
                      blocked
                        ? "border-dashed border-slate-300 bg-slate-50/70 text-slate-500 hover:border-slate-400 hover:text-slate-700 dark:border-white/15 dark:bg-white/[0.02] dark:text-neutral-400"
                        : "border-slate-200 bg-white text-slate-600 hover:border-navy-200 hover:bg-navy-50 hover:text-navy-900 dark:border-white/[0.09] dark:bg-transparent dark:text-neutral-400 dark:hover:border-white/20 dark:hover:bg-white/[0.04] dark:hover:text-neutral-200"
                    }`}
                  >
                    {blocked && <IconLock className="h-3 w-3 shrink-0 opacity-75" />}
                    <span>{blocked && q.blockedLabel ? q.blockedLabel : q.label}</span>
                  </button>
                );
              })}
            </div>
          </div>

          <p className="mt-auto pb-5 pt-6 text-center text-[11px] text-slate-400 dark:text-neutral-500">
            Fictieve demo-data — Van der Berg &amp; De Vries Accountants B.V.
          </p>
        </div>
      ) : (
        <>
          <div className="mx-auto w-full max-w-3xl flex-1 space-y-8 pb-10 pt-8">
            {entries.map((entry, idx) => (
              <article
                key={entry.id}
                ref={idx === entries.length - 1 ? latestEntryRef : undefined}
                className="scroll-mt-20 space-y-4 lg:scroll-mt-8"
              >
                <div className="group flex flex-col items-end gap-1">
                  {editingEntryId === entry.id ? (
                    <div className="w-full max-w-[85%] rounded-2xl border border-navy-200 bg-white p-2.5 shadow-sm dark:border-white/20 dark:bg-[#14171d]">
                      <textarea
                        rows={2}
                        autoFocus
                        maxLength={1000}
                        value={editingQuestionText}
                        onChange={(e) => setEditingQuestionText(e.target.value)}
                        onKeyDown={(e) => {
                          if (e.key === "Enter" && !e.shiftKey) {
                            e.preventDefault();
                            const trimmedEdit = editingQuestionText.trim();
                            if (trimmedEdit.length >= 2 && !sending) {
                              setEditingEntryId(null);
                              setEditingQuestionText("");
                              void submitQuestion(trimmedEdit);
                            }
                          } else if (e.key === "Escape") {
                            e.preventDefault();
                            setEditingEntryId(null);
                            setEditingQuestionText("");
                          }
                        }}
                        className="w-full resize-none bg-transparent px-1.5 py-1 text-[15px] leading-relaxed text-slate-900 focus:outline-none dark:text-neutral-100"
                      />
                      <div className="mt-1.5 flex items-center justify-end gap-1.5">
                        <button
                          type="button"
                          onClick={() => {
                            setEditingEntryId(null);
                            setEditingQuestionText("");
                          }}
                          className="rounded-lg px-2.5 py-1 text-xs font-medium text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-800 dark:text-neutral-400 dark:hover:bg-white/[0.06] dark:hover:text-neutral-200"
                        >
                          Annuleren
                        </button>
                        <button
                          type="button"
                          disabled={sending || editingQuestionText.trim().length < 2}
                          onClick={() => {
                            const trimmedEdit = editingQuestionText.trim();
                            setEditingEntryId(null);
                            setEditingQuestionText("");
                            void submitQuestion(trimmedEdit);
                          }}
                          className="rounded-lg bg-navy-800 px-3 py-1 text-xs font-medium text-white transition-colors hover:bg-navy-700 disabled:opacity-40 dark:bg-navy-600 dark:hover:bg-navy-500"
                        >
                          Opnieuw versturen
                        </button>
                      </div>
                    </div>
                  ) : (
                    <>
                      <div className="max-w-[85%] rounded-2xl bg-navy-800 px-4 py-2.5 text-[15px] leading-relaxed text-white dark:bg-white/[0.1] dark:text-neutral-100">
                        {entry.question}
                      </div>
                      <div className="flex items-center gap-0.5 px-1 opacity-0 transition-opacity group-focus-within:opacity-100 group-hover:opacity-100">
                        <button
                          type="button"
                          aria-label="Kopieer vraag"
                          title="Kopieer vraag"
                          onClick={() => void handleCopy(`q-${entry.id}`, entry.question)}
                          className="inline-flex h-6 w-6 items-center justify-center rounded-md text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-white/[0.06] dark:hover:text-neutral-200"
                        >
                          {copiedId === `q-${entry.id}` ? (
                            <IconCheck className="h-3 w-3 text-emerald-600" />
                          ) : (
                            <IconCopy className="h-3 w-3" />
                          )}
                        </button>
                        <button
                          type="button"
                          disabled={sending}
                          aria-label="Vraag bewerken"
                          title="Bewerken en opnieuw stellen"
                          onClick={() => {
                            setEditingEntryId(entry.id);
                            setEditingQuestionText(entry.question);
                          }}
                          className="inline-flex h-6 w-6 items-center justify-center rounded-md text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-700 disabled:opacity-40 dark:hover:bg-white/[0.06] dark:hover:text-neutral-200"
                        >
                          <IconPencil className="h-3 w-3" />
                        </button>
                      </div>
                    </>
                  )}
                  {entry.chatResponse?.rewritten_query && (
                    <p className="px-1 text-[11px] text-slate-400 dark:text-neutral-500">
                      Gezocht als: &ldquo;{entry.chatResponse.rewritten_query}&rdquo;
                    </p>
                  )}
                </div>

                {entry.error ? (
                  <div className="space-y-3">
                    <p className="text-sm text-slate-600 dark:text-neutral-300">
                      {entry.errorStatus === 503 && indexStatus?.provider_configured === false
                        ? "De live AI-antwoordfunctie is nog niet geactiveerd."
                        : entry.error}
                    </p>
                    <div className="flex flex-wrap items-center gap-2">
                      <button
                        type="button"
                        disabled={sending}
                        onClick={() => void submitQuestion(entry.question)}
                        className="rounded-lg border border-navy-200 bg-navy-50 px-3 py-1.5 text-xs font-medium text-navy-800 transition-colors hover:bg-navy-100 disabled:opacity-50 dark:border-white/15 dark:bg-transparent dark:text-neutral-200 dark:hover:bg-white/[0.06]"
                      >
                        Opnieuw proberen
                      </button>
                      {(entry.errorStatus === 503 ||
                        entry.errorStatus === 504 ||
                        entry.errorStatus === 429) &&
                        !entry.fallbackSearch &&
                        activeThreadId && (
                          <button
                            type="button"
                            disabled={entry.fallbackLoading}
                            onClick={() =>
                              void runFallbackRetrieval(
                                activeThreadId,
                                entry.id,
                                entry.question,
                              )
                            }
                            className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 transition-colors hover:border-navy-200 hover:bg-navy-50/50 dark:border-white/15 dark:bg-transparent dark:text-neutral-200 dark:hover:bg-white/[0.06]"
                          >
                            {entry.fallbackLoading
                              ? "Bronnen laden…"
                              : "Toon gevonden bronpassages"}
                          </button>
                        )}
                    </div>
                    {entry.fallbackSearch && renderSourceList(entry.fallbackSearch)}
                  </div>
                ) : entry.searchResponse ? (
                  <div className="space-y-2.5">
                    <p className="text-xs font-medium text-slate-500 dark:text-neutral-400">
                      {entry.searchResponse.results.length} bronpassage
                      {entry.searchResponse.results.length === 1 ? "" : "s"} gevonden
                    </p>
                    {renderSourceList(entry.searchResponse)}
                  </div>
                ) : entry.chatResponse ? (
                  (() => {
                    const isRevealing = animatingEntryId === entry.id;
                    return (
                      <div className="space-y-3">
                        <SafeAnswerMarkdown
                          markdown={entry.chatResponse.answer_markdown}
                          citations={entry.chatResponse.citations}
                          animate={isRevealing}
                          onRevealComplete={() =>
                            setAnimatingEntryId((cur) => (cur === entry.id ? null : cur))
                          }
                          onCitationClick={(citIndex) => {
                            const found = entry.chatResponse?.citations.find(
                              (c) => c.citation_index === citIndex,
                            );
                            if (found) void openCitation(found);
                          }}
                        />

                        {entry.chatResponse.outdated_warning_nl && (
                          <div
                            className={`flex items-start gap-2 rounded-r-lg border-l-2 border-amber-400 bg-amber-50/70 px-3.5 py-2 text-xs leading-relaxed text-amber-900 transition-opacity duration-300 dark:border-amber-500/60 dark:bg-amber-500/10 dark:text-amber-200 ${
                              isRevealing ? "pointer-events-none opacity-0" : "opacity-100"
                            }`}
                          >
                            <IconAlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-600 dark:text-amber-400" />
                            <span>{entry.chatResponse.outdated_warning_nl}</span>
                          </div>
                        )}

                        <div
                          className={`flex flex-wrap items-center gap-2 pt-1 transition-opacity duration-300 ${
                            isRevealing ? "pointer-events-none opacity-0" : "opacity-100"
                          }`}
                        >
                      {entry.chatResponse.citations.map((cit) => (
                        <button
                          key={cit.chunk_id}
                          type="button"
                          onClick={() => void openCitation(cit)}
                          className="inline-flex max-w-[260px] items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-left text-xs text-slate-600 transition-colors hover:border-navy-200 hover:bg-navy-50 hover:text-navy-900 dark:border-white/[0.08] dark:bg-transparent dark:text-neutral-400 dark:hover:border-white/20 dark:hover:bg-white/[0.04] dark:hover:text-neutral-200"
                        >
                          <span className="font-mono text-[11px] font-medium text-navy-800 dark:text-neutral-200">
                            [{cit.citation_index}]
                          </span>
                          <span className="truncate">{cit.title}</span>
                          {cit.page_number !== null && (
                            <span className="shrink-0 text-slate-400">
                              p.{cit.page_number}
                            </span>
                          )}
                        </button>
                      ))}

                      <div className="flex items-center gap-0.5">
                        <button
                          type="button"
                          onClick={() =>
                            void handleCopy(
                              entry.id,
                              entry.chatResponse?.answer_markdown ?? "",
                            )
                          }
                          aria-label="Kopieer antwoord"
                          title="Kopieer antwoord"
                          className="inline-flex h-7 w-7 items-center justify-center rounded-lg text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-white/[0.06] dark:hover:text-neutral-200"
                        >
                          {copiedId === entry.id ? (
                            <IconCheck className="h-3.5 w-3.5 text-emerald-600" />
                          ) : (
                            <IconCopy className="h-3.5 w-3.5" />
                          )}
                        </button>

                        {entry.chatResponse.citations.length > 0 && (
                          <button
                            type="button"
                            onClick={() =>
                              void handleCopy(
                                `${entry.id}-src`,
                                formatAnswerWithSources(
                                  entry.chatResponse?.answer_markdown ?? "",
                                  entry.chatResponse?.citations ?? [],
                                ),
                              )
                            }
                            aria-label="Kopieer met bronnenlijst"
                            className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-[11px] font-medium text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-white/[0.06] dark:hover:text-neutral-200"
                          >
                            {copiedId === `${entry.id}-src` ? (
                              <>
                                <IconCheck className="h-3 w-3 text-emerald-600" />
                                <span className="text-emerald-700 dark:text-emerald-400">
                                  Gekopieerd
                                </span>
                              </>
                            ) : (
                              <span>Kopieer met bronnen</span>
                            )}
                          </button>
                        )}

                        {entry.chatResponse.status === "answered" && (
                          <button
                            type="button"
                            disabled={exportingPdfId === entry.id}
                            onClick={() => void handleExportPdf(entry)}
                            aria-label="Exporteer als dossiernotitie PDF"
                            title="Exporteer als dossiernotitie (PDF)"
                            className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-[11px] font-medium text-slate-400 transition-colors hover:bg-navy-50 hover:text-navy-900 disabled:opacity-50 dark:hover:bg-white/[0.06] dark:hover:text-neutral-200"
                          >
                            <IconDownload className="h-3 w-3" />
                            <span>
                              {exportingPdfId === entry.id ? "Exporteren…" : "Exporteer PDF"}
                            </span>
                          </button>
                        )}

                        <button
                          type="button"
                          disabled={feedbackBusyId === entry.id}
                          onClick={() => void submitFeedback(entry, "helpful", null)}
                          aria-label="Nuttig antwoord"
                          title="Nuttig"
                          className={`inline-flex h-7 w-7 items-center justify-center rounded-lg transition-colors ${
                            entry.feedbackRating === "helpful"
                              ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300"
                              : "text-slate-400 hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-white/[0.06] dark:hover:text-neutral-200"
                          }`}
                        >
                          <IconThumbsUp className="h-3.5 w-3.5" />
                        </button>

                        <button
                          type="button"
                          disabled={feedbackBusyId === entry.id}
                          onClick={() =>
                            setFeedbackOpenId(feedbackOpenId === entry.id ? null : entry.id)
                          }
                          aria-label="Antwoord is niet juist"
                          title="Niet juist"
                          className={`inline-flex h-7 w-7 items-center justify-center rounded-lg transition-colors ${
                            entry.feedbackRating === "incorrect"
                              ? "bg-rose-50 text-rose-700 dark:bg-rose-500/15 dark:text-rose-300"
                              : "text-slate-400 hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-white/[0.06] dark:hover:text-neutral-200"
                          }`}
                        >
                          <IconThumbsDown className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>

                    {feedbackOpenId === entry.id && (
                      <div className="flex flex-wrap items-center gap-1.5 pt-0.5 text-xs">
                        <span className="mr-1 text-slate-500 dark:text-neutral-400">
                          Wat klopte er niet?
                        </span>
                        {FEEDBACK_REASONS.map((r) => (
                          <button
                            key={r.value}
                            type="button"
                            onClick={() => void submitFeedback(entry, "incorrect", r.value)}
                            className="rounded-full border border-slate-200 bg-white px-2.5 py-0.5 text-[11px] font-medium text-slate-600 transition-colors hover:border-navy-200 hover:bg-navy-50 hover:text-navy-900 dark:border-white/10 dark:bg-transparent dark:text-neutral-300 dark:hover:bg-white/[0.06]"
                          >
                            {r.label}
                          </button>
                        ))}
                      </div>
                    )}

                    {entry.feedbackRating && (
                      <p className="text-[11px] text-slate-400 dark:text-neutral-500">
                        {entry.feedbackRating === "helpful"
                          ? "Bedankt voor je feedback."
                          : `Feedback opgeslagen (${entry.feedbackReason ?? "niet juist"}).`}
                      </p>
                    )}
                        </div>
                      );
                    })()
                ) : (
                  <div className="inline-flex items-center gap-2.5 rounded-xl border border-slate-200/80 bg-slate-50/70 px-3.5 py-2 text-xs text-slate-600 dark:border-white/[0.07] dark:bg-white/[0.03] dark:text-neutral-300">
                    <span className="h-2 w-2 animate-pulse rounded-full bg-navy-700 dark:bg-sky-400" />
                    <span>
                      {entry.progressStep ??
                        (entry.kind === "retrieval" ? "Zoeken…" : "Bezig…")}
                    </span>
                  </div>
                )}
              </article>
            ))}
          </div>

          <div className="sticky bottom-0 mx-auto w-full max-w-3xl">
            <div
              aria-hidden="true"
              className="pointer-events-none h-8 bg-gradient-to-t from-white to-transparent dark:from-[#0d0f12]"
            />
            <div className="bg-white pb-4 pt-1 dark:bg-[#0d0f12]">
              {renderComposer()}
              <p className="mt-2 text-center text-[11px] text-slate-400 dark:text-neutral-500">
                Fictieve demo-data — Van der Berg &amp; De Vries Accountants B.V.
              </p>
            </div>
          </div>
        </>
      )}

      <SourcePassageDrawer
        open={drawerOpen}
        loading={drawerLoading}
        error={drawerError}
        passage={drawerPassage}
        highlightQuote={drawerQuote}
        onClose={() => setDrawerOpen(false)}
      />
    </div>
  );
}

export default function ChatPage() {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-screen items-center justify-center text-sm text-slate-400">
          Laden…
        </div>
      }
    >
      <ChatPageContent />
    </Suspense>
  );
}
