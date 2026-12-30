"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";

import {
  IconChevronRight,
  IconMessageSquare,
  IconSearch,
  IconTrash,
  IconUpload,
  IconX,
} from "@/components/Icons";
import { SourcePassageDrawer } from "@/components/SourcePassageDrawer";
import { useAuth } from "@/context/AuthContext";
import {
  ApiError,
  CATEGORY_LABELS_NL,
  TOTAL_DEMO_DOCUMENTS,
  accessLevelLabelNl,
  apiFetch,
} from "@/lib/api";
import { cleanPassagePreview, isOutdatedStatus } from "@/lib/textFormat";
import type {
  CategoryItem,
  ChunkDetailResponse,
  DocumentCompareResponse,
  DocumentDetail,
  DocumentSummary,
  DocumentUploadResponse,
  IndexStatusResponse,
  ReindexResponse,
} from "@/lib/types";

const NEW_CATEGORY_SENTINEL = "__new_category__";
const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;
const MAX_BATCH_FILES = 10;
const ALLOWED_EXTENSIONS = new Set(["pdf", "docx", "md"]);

interface UploadFileStatus {
  name: string;
  size: number;
  status: "pending" | "uploading" | "ok" | "duplicate" | "err";
  detail?: string;
  documentId?: string;
  documentTitle?: string;
}

function formatBytesNl(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1).replace(".", ",")} MB`;
}

function formatBadgeClass(fileType: string): string {
  const ft = fileType.toLowerCase();
  if (ft === "pdf") {
    return "border-rose-200/80 bg-rose-50/70 text-rose-700 dark:border-rose-500/25 dark:bg-rose-500/10 dark:text-rose-300";
  }
  if (ft === "docx") {
    return "border-navy-200 bg-navy-50 text-navy-800 dark:border-sky-500/25 dark:bg-sky-500/10 dark:text-sky-300";
  }
  return "border-slate-200 bg-slate-100 text-slate-600 dark:border-white/10 dark:bg-white/[0.06] dark:text-neutral-300";
}

function pickDefaultComparePartner(
  target: DocumentSummary,
  allDocs: DocumentSummary[],
): DocumentSummary | null {
  const candidates = allDocs.filter((d) => d.id !== target.id);
  if (candidates.length === 0) return null;
  const targetTokens = new Set(
    target.title
      .toLowerCase()
      .split(/[^a-z0-9à-ÿ]+/)
      .filter((t) => t.length >= 3 && !/^\d{4}$/.test(t)),
  );
  let best: DocumentSummary = candidates[0];
  let bestScore = -1;
  for (const cand of candidates) {
    let score = cand.category === target.category ? 2 : 0;
    const tokens = cand.title.toLowerCase().split(/[^a-z0-9à-ÿ]+/);
    for (const tok of tokens) {
      if (targetTokens.has(tok)) score += 3;
    }
    if (score > bestScore) {
      bestScore = score;
      best = cand;
    }
  }
  return best;
}

function DocumentsPageContent() {
  const searchParams = useSearchParams();
  const { user, csrfToken, loading: authLoading } = useAuth();
  const openedDocParamRef = useRef<string | null>(null);
  const [docs, setDocs] = useState<DocumentSummary[]>([]);
  const [categories, setCategories] = useState<CategoryItem[]>([]);
  const [indexStatus, setIndexStatus] = useState<IndexStatusResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [activeCategory, setActiveCategory] = useState("alle");
  const [hideOutdated, setHideOutdated] = useState(false);
  const [searchTerm, setSearchTerm] = useState("");
  const [reindexing, setReindexing] = useState(false);
  const [addingCategory, setAddingCategory] = useState(false);
  const [newCategoryName, setNewCategoryName] = useState("");
  const [creatingCategory, setCreatingCategory] = useState(false);
  const [pendingDeleteCat, setPendingDeleteCat] = useState<CategoryItem | null>(null);
  const [deletingCat, setDeletingCat] = useState(false);

  // Document fragmenten slide-over
  const [docDrawerOpen, setDocDrawerOpen] = useState(false);
  const [selectedDoc, setSelectedDoc] = useState<DocumentDetail | null>(null);
  const [docLoading, setDocLoading] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [updatingMeta, setUpdatingMeta] = useState(false);
  const [dragActive, setDragActive] = useState(false);

  // Bronpassage lezer
  const [chunkOpen, setChunkOpen] = useState(false);
  const [chunkLoading, setChunkLoading] = useState(false);
  const [chunkError, setChunkError] = useState<string | null>(null);
  const [chunkPassage, setChunkPassage] = useState<ChunkDetailResponse | null>(null);

  // Versievergelijking (side-by-side diff)
  const [compareOpen, setCompareOpen] = useState(false);
  const [compareLeftId, setCompareLeftId] = useState("");
  const [compareRightId, setCompareRightId] = useState("");
  const [compareResult, setCompareResult] = useState<DocumentCompareResponse | null>(null);
  const [compareLoading, setCompareLoading] = useState(false);
  const [compareError, setCompareError] = useState<string | null>(null);
  const [compareOnlyChanges, setCompareOnlyChanges] = useState(true);

  // Upload modal (ondersteunt batch-upload tot 10 bestanden)
  const [uploadOpen, setUploadOpen] = useState(false);
  const [selectedFiles, setSelectedFiles] = useState<File[]>([]);
  const [batchStatuses, setBatchStatuses] = useState<UploadFileStatus[]>([]);
  const [title, setTitle] = useState("");
  const [category, setCategory] = useState("hr");
  const [docDate, setDocDate] = useState("2026-12-27");
  const [accessLevel, setAccessLevel] = useState(1);
  const [uploading, setUploading] = useState(false);
  const [uploadNewCatOpen, setUploadNewCatOpen] = useState(false);
  const [uploadNewCatName, setUploadNewCatName] = useState("");
  const [uploadFeedback, setUploadFeedback] = useState<{
    type: "ok" | "err";
    text: string;
    documentId?: string;
    documentTitle?: string;
  } | null>(null);

  const loadData = useCallback(async () => {
    if (!user) return;
    setLoading(true);
    setError(null);
    try {
      const [docsData, statusData, catsData] = await Promise.all([
        apiFetch<DocumentSummary[]>("/api/documents"),
        apiFetch<IndexStatusResponse>("/api/retrieval/status"),
        apiFetch<CategoryItem[]>("/api/documents/categories"),
      ]);
      setDocs(docsData);
      setIndexStatus(statusData);
      setCategories(catsData);
      setAccessLevel((prev) => Math.min(prev, user.access_level));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Documenten laden mislukt.");
    } finally {
      setLoading(false);
    }
  }, [user]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const filteredDocs = useMemo(() => {
    return docs.filter((d) => {
      if (activeCategory !== "alle" && d.category !== activeCategory) return false;
      if (hideOutdated && isOutdatedStatus(d.status_note)) return false;
      if (searchTerm.trim()) {
        const needle = searchTerm.trim().toLowerCase();
        return (
          d.title.toLowerCase().includes(needle) ||
          d.filename.toLowerCase().includes(needle)
        );
      }
      return true;
    });
  }, [docs, activeCategory, hideOutdated, searchTerm]);

  const categoryLabelMap = useMemo(() => {
    const map: Record<string, string> = { ...CATEGORY_LABELS_NL };
    for (const c of categories) {
      map[c.slug] = c.label;
    }
    return map;
  }, [categories]);

  const filterCategories = useMemo<CategoryItem[]>(() => {
    if (categories.length > 0) {
      return categories.filter((c) => c.document_count > 0 || !c.is_default);
    }
    const present = new Set(docs.map((d) => d.category));
    return Object.entries(CATEGORY_LABELS_NL)
      .filter(([slug]) => present.has(slug))
      .map(([slug, label]) => ({
        slug,
        label,
        is_default: true,
        document_count: docs.filter((d) => d.category === slug).length,
        can_delete: false,
      }));
  }, [categories, docs]);

  const uploadCategoryOptions = useMemo(() => {
    if (categories.length > 0) {
      return categories.map((c) => ({ slug: c.slug, label: c.label }));
    }
    return Object.entries(CATEGORY_LABELS_NL).map(([slug, label]) => ({ slug, label }));
  }, [categories]);

  async function handleCreateCategory(rawLabel: string, selectInUpload = false) {
    const trimmed = rawLabel.trim();
    if (!csrfToken || trimmed.length < 2 || creatingCategory) return;
    setCreatingCategory(true);
    setError(null);
    if (selectInUpload) setUploadFeedback(null);
    try {
      const created = await apiFetch<CategoryItem>("/api/documents/categories", {
        method: "POST",
        csrfToken,
        body: { label: trimmed },
      });
      await loadData();
      if (selectInUpload) {
        setCategory(created.slug);
        setUploadNewCatName("");
        setUploadNewCatOpen(false);
      } else {
        setActiveCategory(created.slug);
        setNewCategoryName("");
        setAddingCategory(false);
      }
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Categorie aanmaken mislukt.";
      if (selectInUpload) {
        setUploadFeedback({ type: "err", text: msg });
      } else {
        setError(msg);
      }
    } finally {
      setCreatingCategory(false);
    }
  }

  async function handleDeleteCategory(slug: string) {
    if (!csrfToken || deletingCat) return;
    setDeletingCat(true);
    setError(null);
    try {
      await apiFetch(`/api/documents/categories/${encodeURIComponent(slug)}`, {
        method: "DELETE",
        csrfToken,
      });
      if (activeCategory === slug) setActiveCategory("alle");
      if (category === slug) setCategory("hr");
      setPendingDeleteCat(null);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Categorie verwijderen mislukt.");
    } finally {
      setDeletingCat(false);
    }
  }

  const openDocument = useCallback(async (docId: string) => {
    setDocDrawerOpen(true);
    setDocLoading(true);
    setSelectedDoc(null);
    setConfirmDelete(false);
    try {
      const detail = await apiFetch<DocumentDetail>(`/api/documents/${docId}`);
      setSelectedDoc(detail);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Document laden mislukt.");
      setDocDrawerOpen(false);
    } finally {
      setDocLoading(false);
    }
  }, []);

  useEffect(() => {
    const docParam = searchParams.get("doc");
    if (!docParam) {
      openedDocParamRef.current = null;
      return;
    }
    if (!user || openedDocParamRef.current === docParam) return;
    openedDocParamRef.current = docParam;
    void openDocument(docParam);
  }, [searchParams, user, openDocument]);

  async function handleDeleteDocument(docId: string) {
    if (!csrfToken || deleting) return;
    setDeleting(true);
    setError(null);
    try {
      await apiFetch(`/api/documents/${docId}`, {
        method: "DELETE",
        csrfToken,
      });
      setConfirmDelete(false);
      setDocDrawerOpen(false);
      setSelectedDoc(null);
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Verwijderen mislukt.");
    } finally {
      setDeleting(false);
    }
  }

  async function openChunk(chunkId: string) {
    setDocDrawerOpen(false);
    setChunkOpen(true);
    setChunkLoading(true);
    setChunkError(null);
    setChunkPassage(null);
    try {
      const data = await apiFetch<ChunkDetailResponse>(`/api/chunks/${chunkId}`);
      setChunkPassage(data);
    } catch (err) {
      setChunkError(err instanceof ApiError ? err.message : "Passage laden mislukt.");
    } finally {
      setChunkLoading(false);
    }
  }

  async function runCompare(leftId: string, rightId: string) {
    if (!leftId || !rightId) return;
    setCompareLoading(true);
    setCompareError(null);
    try {
      const resp = await apiFetch<DocumentCompareResponse>(
        `/api/documents/compare?left_id=${encodeURIComponent(leftId)}&right_id=${encodeURIComponent(rightId)}`,
      );
      setCompareResult(resp);
      setCompareOnlyChanges(resp.added_count > 0 || resp.removed_count > 0);
    } catch (err) {
      setCompareError(err instanceof ApiError ? err.message : "Vergelijken mislukt.");
      setCompareResult(null);
    } finally {
      setCompareLoading(false);
    }
  }

  function handleOpenCompare(doc: DocumentSummary) {
    const partner = pickDefaultComparePartner(doc, docs);
    if (!partner) return;
    const isDocOlder = doc.document_date <= partner.document_date;
    const leftId = isDocOlder ? doc.id : partner.id;
    const rightId = isDocOlder ? partner.id : doc.id;
    setDocDrawerOpen(false);
    setCompareLeftId(leftId);
    setCompareRightId(rightId);
    setCompareResult(null);
    setCompareOpen(true);
    void runCompare(leftId, rightId);
  }

  async function handleReindex() {
    if (!csrfToken) return;
    setReindexing(true);
    try {
      await apiFetch<ReindexResponse>("/api/retrieval/reindex", {
        method: "POST",
        csrfToken,
      });
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Indexeren mislukt.");
    } finally {
      setReindexing(false);
    }
  }

  async function handleUpdateDocumentMeta(
    docId: string,
    patch: { category?: string; is_outdated?: boolean },
  ) {
    if (!csrfToken || updatingMeta) return;
    setUpdatingMeta(true);
    setError(null);
    try {
      const updated = await apiFetch<DocumentSummary>(`/api/documents/${docId}`, {
        method: "PATCH",
        csrfToken,
        body: patch,
      });
      setSelectedDoc((prev) =>
        prev && prev.id === docId
          ? { ...prev, category: updated.category, status_note: updated.status_note }
          : prev,
      );
      await loadData();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Bijwerken mislukt.");
    } finally {
      setUpdatingMeta(false);
    }
  }

  function closeUploadModal() {
    setUploadOpen(false);
    setUploadFeedback(null);
    setSelectedFiles([]);
    setBatchStatuses([]);
    setTitle("");
    setUploadNewCatOpen(false);
    setUploadNewCatName("");
  }

  function validateAndAddFiles(incoming: FileList | File[]) {
    setUploadFeedback(null);
    const list = Array.from(incoming);
    if (list.length === 0) return;

    const existingKeys = new Set(selectedFiles.map((f) => `${f.name}::${f.size}`));
    const accepted: File[] = [];
    const rejected: string[] = [];

    for (const candidate of list) {
      const key = `${candidate.name}::${candidate.size}`;
      if (existingKeys.has(key)) continue;
      const ext = candidate.name.split(".").pop()?.toLowerCase() ?? "";
      if (!ALLOWED_EXTENSIONS.has(ext)) {
        rejected.push(`${candidate.name} (ongeldig bestandstype)`);
        continue;
      }
      if (candidate.size > MAX_UPLOAD_BYTES) {
        rejected.push(`${candidate.name} (groter dan 10 MB)`);
        continue;
      }
      if (selectedFiles.length + accepted.length >= MAX_BATCH_FILES) {
        rejected.push(`${candidate.name} (max. ${MAX_BATCH_FILES} bestanden tegelijk)`);
        continue;
      }
      existingKeys.add(key);
      accepted.push(candidate);
    }

    if (accepted.length > 0) {
      const nextFiles = [...selectedFiles, ...accepted];
      setSelectedFiles(nextFiles);
      setBatchStatuses(
        nextFiles.map((f) => ({ name: f.name, size: f.size, status: "pending" })),
      );
    }

    if (rejected.length > 0) {
      setUploadFeedback({
        type: "err",
        text: `Overgeslagen: ${rejected.join(", ")}.`,
      });
    }
  }

  function removeSelectedFile(index: number) {
    const nextFiles = selectedFiles.filter((_, idx) => idx !== index);
    setSelectedFiles(nextFiles);
    setBatchStatuses(
      nextFiles.map((f) => ({ name: f.name, size: f.size, status: "pending" })),
    );
    if (nextFiles.length === 0) setUploadFeedback(null);
  }

  async function handleUpload(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (selectedFiles.length === 0 || !csrfToken || uploading) return;
    setUploading(true);
    setUploadFeedback(null);

    const statuses: UploadFileStatus[] = selectedFiles.map((f) => ({
      name: f.name,
      size: f.size,
      status: "pending",
    }));
    setBatchStatuses([...statuses]);

    let okCount = 0;
    let dupCount = 0;
    let errCount = 0;
    let singleDoc: { id: string; title: string } | null = null;
    const isSingle = selectedFiles.length === 1;

    try {
      for (let i = 0; i < selectedFiles.length; i += 1) {
        const currentFile = selectedFiles[i];
        statuses[i] = { ...statuses[i], status: "uploading", detail: "Bezig…" };
        setBatchStatuses([...statuses]);

        const formData = new FormData();
        formData.append("file", currentFile);
        formData.append("title", isSingle ? title : "");
        formData.append("category", category);
        formData.append("document_date", docDate);
        formData.append("access_level", String(accessLevel));

        try {
          const resp = await apiFetch<DocumentUploadResponse>("/api/documents/upload", {
            method: "POST",
            csrfToken,
            body: formData,
          });
          okCount += 1;
          singleDoc = { id: resp.id, title: resp.title };
          statuses[i] = {
            ...statuses[i],
            status: "ok",
            detail: "Toegevoegd",
            documentId: resp.id,
            documentTitle: resp.title,
          };
        } catch (err) {
          if (err instanceof ApiError && err.status === 409) {
            dupCount += 1;
            statuses[i] = {
              ...statuses[i],
              status: "duplicate",
              detail: "Bestaat al",
            };
          } else {
            errCount += 1;
            statuses[i] = {
              ...statuses[i],
              status: "err",
              detail: err instanceof ApiError ? err.message : "Upload mislukt.",
            };
          }
        }
        setBatchStatuses([...statuses]);
      }

      if (okCount > 0) {
        setSelectedFiles([]);
        setTitle("");
        await loadData();
      }

      if (isSingle && okCount === 1 && singleDoc) {
        setUploadFeedback({
          type: "ok",
          text: `"${singleDoc.title}" is opgeslagen en direct doorzoekbaar.`,
          documentId: singleDoc.id,
          documentTitle: singleDoc.title,
        });
      } else {
        const parts: string[] = [];
        if (okCount > 0) parts.push(`${okCount} toegevoegd`);
        if (dupCount > 0) parts.push(`${dupCount} duplicaat`);
        if (errCount > 0) parts.push(`${errCount} mislukt`);
        setUploadFeedback({
          type: okCount > 0 ? "ok" : "err",
          text: parts.length > 0 ? `Resultaat: ${parts.join(" · ")}.` : "Geen bestanden verwerkt.",
          documentId: okCount === 1 && singleDoc ? singleDoc.id : undefined,
          documentTitle: okCount === 1 && singleDoc ? singleDoc.title : undefined,
        });
      }
    } finally {
      setUploading(false);
    }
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
      <div className="flex min-h-screen flex-col items-center justify-center gap-4 px-6 text-center">
        <p className="text-sm text-slate-500 dark:text-neutral-400">
          Log eerst in om uw documenten te bekijken.
        </p>
        <Link
          href="/login"
          className="rounded-xl bg-navy-800 px-4 py-2 text-sm font-medium text-white hover:bg-navy-700"
        >
          Inloggen
        </Link>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-4xl px-6 py-10">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-950 dark:text-white">
            Documenten
          </h1>
          <p className="mt-1 text-sm text-slate-500 dark:text-neutral-400">
            {(() => {
              const demoCount = docs.filter((d) => d.is_demo).length;
              const uploadedCount = docs.length - demoCount;
              if (uploadedCount > 0) {
                return `${docs.length} document${docs.length === 1 ? "" : "en"} beschikbaar voor ${user.role_label.toLowerCase()} (${demoCount} demo · ${uploadedCount} eigen)`;
              }
              return `${docs.length} van ${TOTAL_DEMO_DOCUMENTS} beschikbaar voor ${user.role_label.toLowerCase()}`;
            })()}
          </p>
        </div>

        <div className="flex items-center gap-2">
          {user.access_level >= 3 && indexStatus && indexStatus.missing_chunks > 0 && (
            <button
              type="button"
              disabled={reindexing}
              onClick={() => void handleReindex()}
              className="rounded-lg px-3 py-2 text-xs font-medium text-slate-600 transition-colors hover:bg-slate-100 dark:text-neutral-300 dark:hover:bg-white/[0.06]"
            >
              {reindexing ? "Indexeren…" : "Index bijwerken"}
            </button>
          )}
          <button
            type="button"
            onClick={() => {
              setSelectedFiles([]);
              setBatchStatuses([]);
              setUploadFeedback(null);
              setUploadOpen(true);
            }}
            className="inline-flex items-center gap-1.5 rounded-xl bg-navy-800 px-3.5 py-2 text-xs font-medium text-white shadow-sm transition-colors hover:bg-navy-700 dark:bg-navy-600 dark:hover:bg-navy-700"
          >
            <IconUpload className="h-3.5 w-3.5" />
            Uploaden
          </button>
        </div>
      </header>

      {/* Filterbalk */}
      <div className="mt-7 flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-4 dark:border-white/[0.07]">
        <div className="flex flex-wrap items-center gap-1">
          <button
            type="button"
            onClick={() => setActiveCategory("alle")}
            className={`rounded-lg px-2.5 py-1 text-xs font-medium transition-colors ${
              activeCategory === "alle"
                ? "bg-navy-800 text-white dark:bg-white dark:text-neutral-950"
                : "text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-neutral-400 dark:hover:bg-white/[0.05] dark:hover:text-neutral-200"
            }`}
          >
            Alle
          </button>

          {filterCategories.map((cat) => {
            const isActive = activeCategory === cat.slug;
            const canDelete = Boolean(cat.can_delete);
            return (
              <span
                key={cat.slug}
                className={`inline-flex items-center rounded-lg transition-colors ${
                  isActive
                    ? "bg-navy-800 text-white dark:bg-white dark:text-neutral-950"
                    : "text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-neutral-400 dark:hover:bg-white/[0.05] dark:hover:text-neutral-200"
                }`}
              >
                <button
                  type="button"
                  onClick={() => setActiveCategory(cat.slug)}
                  className="px-2.5 py-1 text-xs font-medium"
                >
                  {cat.label}
                </button>
                {canDelete && (
                  <button
                    type="button"
                    aria-label={`Verwijder categorie ${cat.label}`}
                    title={`Verwijder categorie ${cat.label}`}
                    onClick={() => setPendingDeleteCat(cat)}
                    className={`mr-1 rounded p-0.5 transition-colors ${
                      isActive
                        ? "text-white/75 hover:bg-white/20 hover:text-white dark:text-neutral-600"
                        : "text-slate-400 hover:bg-slate-200 hover:text-rose-600"
                    }`}
                  >
                    <IconX className="h-3 w-3" />
                  </button>
                )}
              </span>
            );
          })}

          {addingCategory ? (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                void handleCreateCategory(newCategoryName, false);
              }}
              className="inline-flex items-center gap-1"
            >
              <input
                type="text"
                autoFocus
                maxLength={48}
                value={newCategoryName}
                onChange={(e) => setNewCategoryName(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Escape") {
                    setAddingCategory(false);
                    setNewCategoryName("");
                  }
                }}
                placeholder="Nieuwe categorie…"
                aria-label="Naam nieuwe categorie"
                className="w-36 rounded-lg border border-navy-300 bg-white px-2.5 py-1 text-xs text-slate-900 placeholder:text-slate-400 focus:outline-none dark:border-white/20 dark:bg-[#0d0f12] dark:text-white"
              />
              <button
                type="submit"
                disabled={creatingCategory || newCategoryName.trim().length < 2}
                className="rounded-lg bg-navy-800 px-2 py-1 text-[11px] font-medium text-white hover:bg-navy-700 disabled:opacity-40"
              >
                +
              </button>
              <button
                type="button"
                aria-label="Annuleren"
                onClick={() => {
                  setAddingCategory(false);
                  setNewCategoryName("");
                }}
                className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
              >
                <IconX className="h-3 w-3" />
              </button>
            </form>
          ) : (
            <button
              type="button"
              onClick={() => setAddingCategory(true)}
              className="rounded-lg border border-dashed border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-500 transition-colors hover:border-navy-300 hover:bg-navy-50/50 hover:text-navy-800 dark:border-white/15 dark:text-neutral-400 dark:hover:border-white/30 dark:hover:text-white"
            >
              + Categorie
            </button>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <label className="inline-flex cursor-pointer select-none items-center gap-1.5 text-xs text-slate-600 dark:text-neutral-400">
            <input
              type="checkbox"
              checked={hideOutdated}
              onChange={(e) => setHideOutdated(e.target.checked)}
              className="h-3.5 w-3.5 rounded border-slate-300 text-navy-800 focus:ring-navy-600"
            />
            <span>Alleen actueel</span>
          </label>

          <div className="relative w-full sm:w-52">
            <IconSearch className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
            <input
              type="search"
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
              placeholder="Zoeken…"
              className="w-full rounded-lg border border-slate-200 bg-white py-1.5 pl-8 pr-3 text-xs text-slate-900 placeholder:text-slate-400 focus:border-navy-300 focus:outline-none dark:border-white/10 dark:bg-transparent dark:text-white dark:placeholder:text-neutral-500"
            />
          </div>
        </div>
      </div>

      {pendingDeleteCat && (
        <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-rose-200 bg-rose-50/80 px-3.5 py-2 text-xs text-rose-900 dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-200">
          <span>
            {pendingDeleteCat.document_count > 0
              ? `Categorie '${pendingDeleteCat.label}' verwijderen? ${pendingDeleteCat.document_count} document${pendingDeleteCat.document_count === 1 ? " wordt" : "en worden"} verplaatst naar Algemeen.`
              : `Categorie '${pendingDeleteCat.label}' verwijderen?`}
          </span>
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              disabled={deletingCat}
              onClick={() => setPendingDeleteCat(null)}
              className="rounded-md px-2.5 py-1 font-medium text-slate-700 hover:bg-white/70 dark:text-neutral-200 dark:hover:bg-white/10"
            >
              Annuleren
            </button>
            <button
              type="button"
              disabled={deletingCat}
              onClick={() => void handleDeleteCategory(pendingDeleteCat.slug)}
              className="rounded-md bg-rose-600 px-2.5 py-1 font-medium text-white hover:bg-rose-700 disabled:opacity-50"
            >
              {deletingCat ? "Bezig…" : "Verwijderen"}
            </button>
          </div>
        </div>
      )}

      {error && <p className="mt-4 text-sm text-rose-600 dark:text-rose-400">{error}</p>}

      {/* Schone documentlijst */}
      <div className="divide-y divide-slate-200/80 dark:divide-white/[0.06]">
        {loading ? (
          <div className="py-12 text-center text-sm text-slate-400">Laden…</div>
        ) : filteredDocs.length === 0 ? (
          <div className="py-12 text-center text-sm text-slate-400">
            Geen documenten gevonden.
          </div>
        ) : (
          filteredDocs.map((doc) => {
            const outdated = isOutdatedStatus(doc.status_note);
            return (
              <button
                key={doc.id}
                type="button"
                onClick={() => void openDocument(doc.id)}
                className="group flex w-full items-center justify-between gap-4 rounded-lg px-2 py-3.5 text-left transition-colors hover:bg-navy-50/45 dark:hover:bg-white/[0.025]"
              >
                <div className="flex min-w-0 flex-1 items-center gap-3.5">
                  <span
                    className={`w-11 shrink-0 rounded border py-1 text-center font-mono text-[10px] font-semibold uppercase ${formatBadgeClass(
                      doc.file_type,
                    )}`}
                  >
                    {doc.file_type}
                  </span>
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="truncate text-sm font-medium text-slate-900 group-hover:text-navy-800 dark:text-neutral-100 dark:group-hover:text-white">
                        {doc.title}
                      </span>
                      {outdated && (
                        <span
                          title={doc.status_note ?? undefined}
                          className="shrink-0 rounded-full border border-amber-300 bg-amber-50 px-2 py-px text-[10px] font-medium text-amber-800 dark:border-amber-500/30 dark:bg-amber-500/15 dark:text-amber-300"
                        >
                          Verouderd
                        </span>
                      )}
                    </div>
                    <p className="mt-0.5 text-xs text-slate-500 dark:text-neutral-400">
                      {categoryLabelMap[doc.category] ?? doc.category} · {doc.document_date}
                    </p>
                  </div>
                </div>

                <div className="flex shrink-0 items-center gap-3">
                  <span className="text-xs text-slate-400">
                    {accessLevelLabelNl(doc.access_level)}
                  </span>
                  <IconChevronRight className="h-4 w-4 text-slate-300 transition-transform group-hover:translate-x-0.5 group-hover:text-navy-700 dark:text-neutral-600 dark:group-hover:text-neutral-300" />
                </div>
              </button>
            );
          })
        )}
      </div>

      {/* Documentpassages slide-over */}
      {docDrawerOpen && (
        <div
          className="fixed inset-0 z-50 flex justify-end bg-slate-950/40 backdrop-blur-[2px]"
          role="dialog"
          aria-modal="true"
          onClick={() => setDocDrawerOpen(false)}
        >
          <aside
            className="flex h-full w-full max-w-xl flex-col border-l border-slate-200 bg-white shadow-2xl dark:border-white/[0.08] dark:bg-[#111318]"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start justify-between gap-4 border-b border-slate-200 px-6 py-5 dark:border-white/[0.07]">
              <div className="min-w-0">
                <h2 className="text-base font-semibold text-slate-950 dark:text-white">
                  {selectedDoc ? selectedDoc.title : "Laden…"}
                </h2>
                {selectedDoc && (
                  <p className="mt-1 text-xs text-slate-500 dark:text-neutral-400">
                    {selectedDoc.document_date} · {selectedDoc.chunks.length} passages ·{" "}
                    {accessLevelLabelNl(selectedDoc.access_level)}
                  </p>
                )}
                {selectedDoc && (
                  <div className="mt-3 flex flex-wrap items-center gap-2">
                    <Link
                      href={`/chat?document_id=${encodeURIComponent(selectedDoc.id)}&document_title=${encodeURIComponent(selectedDoc.title)}`}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-navy-800 px-3 py-1.5 text-xs font-medium text-white transition-colors hover:bg-navy-700 dark:bg-navy-600"
                    >
                      <IconMessageSquare className="h-3.5 w-3.5" />
                      Stel vraag over dit document
                    </Link>

                    {docs.length >= 2 && (
                      <button
                        type="button"
                        onClick={() => handleOpenCompare(selectedDoc)}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 transition-colors hover:border-navy-200 hover:bg-navy-50 hover:text-navy-900 dark:border-white/10 dark:bg-transparent dark:text-neutral-200 dark:hover:bg-white/[0.06]"
                      >
                        Vergelijk versie
                      </button>
                    )}

                    {user.role === "partner" && !confirmDelete && (
                      <button
                        type="button"
                        onClick={() => setConfirmDelete(true)}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-rose-600 transition-colors hover:border-rose-200 hover:bg-rose-50 dark:border-white/10 dark:bg-transparent dark:text-rose-400 dark:hover:bg-rose-500/10"
                      >
                        <IconTrash className="h-3.5 w-3.5" />
                        Verwijderen
                      </button>
                    )}
                  </div>
                )}

                {selectedDoc && user.role === "partner" && !confirmDelete && (
                  <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-3 text-xs dark:border-white/[0.06]">
                    <label className="inline-flex items-center gap-1.5 text-slate-500 dark:text-neutral-400">
                      <span>Categorie</span>
                      <select
                        value={selectedDoc.category}
                        disabled={updatingMeta}
                        onChange={(e) =>
                          void handleUpdateDocumentMeta(selectedDoc.id, {
                            category: e.target.value,
                          })
                        }
                        className="rounded-lg border border-slate-200 bg-white px-2 py-1 text-xs font-medium text-slate-800 focus:border-navy-300 focus:outline-none disabled:opacity-50 dark:border-white/10 dark:bg-[#0d0f12] dark:text-neutral-100"
                      >
                        {uploadCategoryOptions.map((cat) => (
                          <option key={cat.slug} value={cat.slug}>
                            {cat.label}
                          </option>
                        ))}
                      </select>
                    </label>

                    <button
                      type="button"
                      disabled={updatingMeta}
                      onClick={() =>
                        void handleUpdateDocumentMeta(selectedDoc.id, {
                          is_outdated: !isOutdatedStatus(selectedDoc.status_note),
                        })
                      }
                      className={`rounded-lg border px-2.5 py-1 text-xs font-medium transition-colors disabled:opacity-50 ${
                        isOutdatedStatus(selectedDoc.status_note)
                          ? "border-amber-300 bg-amber-50 text-amber-800 hover:bg-amber-100 dark:border-amber-500/30 dark:bg-amber-500/15 dark:text-amber-300"
                          : "border-slate-200 bg-white text-slate-600 hover:border-navy-200 hover:bg-navy-50 hover:text-navy-900 dark:border-white/10 dark:bg-transparent dark:text-neutral-300"
                      }`}
                    >
                      {isOutdatedStatus(selectedDoc.status_note)
                        ? "Verouderd (maak actueel)"
                        : "Markeer als verouderd"}
                    </button>
                  </div>
                )}

                {selectedDoc && user.role === "partner" && confirmDelete && (
                  <div className="mt-3 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-rose-200 bg-rose-50/80 px-3 py-2 text-xs text-rose-900 dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-200">
                    <span>
                      Permanent verwijderen incl. {selectedDoc.chunks.length} passages &amp; vectoren?
                    </span>
                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        disabled={deleting}
                        onClick={() => setConfirmDelete(false)}
                        className="rounded-md px-2.5 py-1 font-medium text-slate-700 hover:bg-white/70 dark:text-neutral-200 dark:hover:bg-white/10"
                      >
                        Annuleren
                      </button>
                      <button
                        type="button"
                        disabled={deleting}
                        onClick={() => void handleDeleteDocument(selectedDoc.id)}
                        className="rounded-md bg-rose-600 px-2.5 py-1 font-medium text-white hover:bg-rose-700 disabled:opacity-50"
                      >
                        {deleting ? "Bezig…" : "Definitief verwijderen"}
                      </button>
                    </div>
                  </div>
                )}
              </div>
              <button
                type="button"
                aria-label="Sluiten"
                onClick={() => setDocDrawerOpen(false)}
                className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 dark:hover:bg-white/[0.06]"
              >
                <IconX className="h-4 w-4" />
              </button>
            </div>

            <div className="flex-1 overflow-y-auto px-6 py-5">
              {docLoading ? (
                <p className="text-sm text-slate-400">Passages laden…</p>
              ) : selectedDoc ? (
                <div className="divide-y divide-slate-200/80 dark:divide-white/[0.06]">
                  {selectedDoc.chunks.map((c) => (
                    <button
                      key={c.id}
                      type="button"
                      onClick={() => void openChunk(c.id)}
                      className="block w-full py-3.5 text-left transition-colors hover:opacity-80"
                    >
                      <p className="text-xs font-medium text-navy-800 dark:text-neutral-300">
                        {c.page_number !== null
                          ? `Pagina ${c.page_number}`
                          : `Passage ${c.chunk_index + 1}`}
                        {c.section_title ? ` · ${c.section_title}` : ""}
                      </p>
                      <p className="mt-1 line-clamp-3 text-sm leading-relaxed text-slate-700 dark:text-neutral-300">
                        {cleanPassagePreview(c.preview, undefined, 210, {
                          docTitle: selectedDoc.title,
                          statusNote: selectedDoc.status_note,
                        })}
                      </p>
                    </button>
                  ))}
                </div>
              ) : null}
            </div>
          </aside>
        </div>
      )}

      {/* Upload modal */}
      {uploadOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/45 p-4 backdrop-blur-[2px]"
          role="dialog"
          aria-modal="true"
          onClick={closeUploadModal}
        >
          <div
            className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-xl dark:border-white/10 dark:bg-[#14171d]"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold text-slate-950 dark:text-white">
                Documenten uploaden
              </h2>
              <button
                type="button"
                aria-label="Sluiten"
                onClick={closeUploadModal}
                className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 dark:hover:bg-white/[0.06]"
              >
                <IconX className="h-4 w-4" />
              </button>
            </div>
            <p className="mt-1 text-xs text-slate-500 dark:text-neutral-400">
              Tot {MAX_BATCH_FILES} PDF-, DOCX- of Markdown-bestanden tegelijk (max. 10 MB per bestand).
            </p>

            <form onSubmit={handleUpload} className="mt-5 space-y-3.5">
              <label
                onDragOver={(e) => {
                  e.preventDefault();
                  setDragActive(true);
                }}
                onDragLeave={() => setDragActive(false)}
                onDrop={(e) => {
                  e.preventDefault();
                  setDragActive(false);
                  if (e.dataTransfer.files) validateAndAddFiles(e.dataTransfer.files);
                }}
                className={`flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed px-4 py-5 text-center transition-colors ${
                  dragActive
                    ? "border-navy-500 bg-navy-50/70 dark:border-sky-400 dark:bg-white/[0.06]"
                    : "border-slate-200 bg-slate-50/60 hover:border-navy-300 hover:bg-navy-50/40 dark:border-white/15 dark:bg-white/[0.02] dark:hover:border-white/25"
                }`}
              >
                <IconUpload className="mb-1.5 h-5 w-5 text-navy-700 dark:text-neutral-300" />
                {selectedFiles.length > 0 ? (
                  <>
                    <span className="max-w-full truncate text-xs font-medium text-slate-900 dark:text-white">
                      {selectedFiles.length} {selectedFiles.length === 1 ? "bestand" : "bestanden"} geselecteerd
                    </span>
                    <span className="mt-0.5 text-[11px] text-slate-500 dark:text-neutral-400">
                      Klik of sleep om meer bestanden toe te voegen (max. {MAX_BATCH_FILES})
                    </span>
                  </>
                ) : (
                  <>
                    <span className="text-xs font-medium text-slate-700 dark:text-neutral-200">
                      Sleep één of meerdere bestanden hierheen
                    </span>
                    <span className="mt-0.5 text-[11px] text-slate-400 dark:text-neutral-500">
                      PDF, DOCX of Markdown · max. 10 MB per stuk
                    </span>
                  </>
                )}
                <input
                  type="file"
                  multiple
                  accept=".pdf,.docx,.md"
                  className="sr-only"
                  onChange={(e) => {
                    if (e.target.files) validateAndAddFiles(e.target.files);
                    e.target.value = "";
                  }}
                />
              </label>

              {batchStatuses.length > 0 && (
                <ul className="max-h-36 divide-y divide-slate-100 overflow-y-auto rounded-xl border border-slate-200 bg-slate-50/60 dark:divide-white/[0.06] dark:border-white/10 dark:bg-white/[0.02]">
                  {batchStatuses.map((item, idx) => (
                    <li
                      key={`${item.name}-${idx}`}
                      className="flex items-center justify-between gap-2 px-3 py-2 text-xs"
                    >
                      <div className="min-w-0 flex-1">
                        <p className="truncate font-medium text-slate-800 dark:text-neutral-100">
                          {item.name}
                        </p>
                        <p className="text-[11px] text-slate-400 dark:text-neutral-500">
                          {formatBytesNl(item.size)}
                          {item.detail ? ` · ${item.detail}` : ""}
                        </p>
                      </div>
                      {item.status === "pending" && !uploading ? (
                        <button
                          type="button"
                          aria-label={`Verwijder ${item.name}`}
                          onClick={() => removeSelectedFile(idx)}
                          className="rounded-md p-1 text-slate-400 hover:bg-slate-200/70 hover:text-slate-700 dark:hover:bg-white/10 dark:hover:text-neutral-200"
                        >
                          <IconX className="h-3.5 w-3.5" />
                        </button>
                      ) : (
                        <span
                          className={`shrink-0 rounded-full px-2 py-0.5 text-[10px] font-medium ${
                            item.status === "ok"
                              ? "bg-emerald-50 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300"
                              : item.status === "duplicate"
                                ? "bg-amber-50 text-amber-800 dark:bg-amber-500/15 dark:text-amber-300"
                                : item.status === "err"
                                  ? "bg-rose-50 text-rose-700 dark:bg-rose-500/15 dark:text-rose-300"
                                  : "bg-slate-200/70 text-slate-600 dark:bg-white/10 dark:text-neutral-300"
                          }`}
                        >
                          {item.status === "ok"
                            ? "Klaar"
                            : item.status === "duplicate"
                              ? "Duplicaat"
                              : item.status === "err"
                                ? "Fout"
                                : item.status === "uploading"
                                  ? "Bezig…"
                                  : "Wacht"}
                        </span>
                      )}
                    </li>
                  ))}
                </ul>
              )}

              {selectedFiles.length <= 1 ? (
                <input
                  type="text"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="Titel (optioneel)"
                  className="w-full rounded-lg border border-slate-200 bg-transparent px-3 py-2 text-sm dark:border-white/10 dark:text-white"
                />
              ) : (
                <p className="text-[11px] text-slate-500 dark:text-neutral-400">
                  Bestandsnamen worden gebruikt als documenttitel.
                </p>
              )}
              <div className="grid grid-cols-2 gap-3">
                <select
                  value={uploadNewCatOpen ? NEW_CATEGORY_SENTINEL : category}
                  onChange={(e) => {
                    if (e.target.value === NEW_CATEGORY_SENTINEL) {
                      setUploadNewCatOpen(true);
                    } else {
                      setUploadNewCatOpen(false);
                      setCategory(e.target.value);
                    }
                  }}
                  className="rounded-lg border border-slate-200 bg-white px-2.5 py-2 text-xs dark:border-white/10 dark:bg-[#0d0f12] dark:text-white"
                >
                  {uploadCategoryOptions.map((cat) => (
                    <option key={cat.slug} value={cat.slug}>
                      {cat.label}
                    </option>
                  ))}
                  <option value={NEW_CATEGORY_SENTINEL}>+ Nieuwe categorie…</option>
                </select>
                <input
                  type="date"
                  required
                  value={docDate}
                  onChange={(e) => setDocDate(e.target.value)}
                  className="rounded-lg border border-slate-200 bg-transparent px-2.5 py-2 text-xs dark:border-white/10 dark:text-white"
                />
              </div>
              {uploadNewCatOpen && (
                <div className="flex items-center gap-2">
                  <input
                    type="text"
                    maxLength={48}
                    value={uploadNewCatName}
                    onChange={(e) => setUploadNewCatName(e.target.value)}
                    placeholder="Naam nieuwe categorie…"
                    className="flex-1 rounded-lg border border-navy-200 bg-white px-2.5 py-1.5 text-xs text-slate-900 placeholder:text-slate-400 focus:border-navy-400 focus:outline-none dark:border-white/15 dark:bg-[#0d0f12] dark:text-white"
                  />
                  <button
                    type="button"
                    disabled={creatingCategory || uploadNewCatName.trim().length < 2}
                    onClick={() => void handleCreateCategory(uploadNewCatName, true)}
                    className="rounded-lg bg-navy-800 px-3 py-1.5 text-xs font-medium text-white hover:bg-navy-700 disabled:opacity-40"
                  >
                    {creatingCategory ? "Bezig…" : "Aanmaken"}
                  </button>
                </div>
              )}
              <select
                value={accessLevel}
                onChange={(e) => setAccessLevel(Number(e.target.value))}
                className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-2 text-xs dark:border-white/10 dark:bg-[#0d0f12] dark:text-white"
              >
                <option value={1}>Niveau 1 · Stagiair+</option>
                {user.access_level >= 2 && <option value={2}>Niveau 2 · Accountant+</option>}
                {user.access_level >= 3 && <option value={3}>Niveau 3 · Partner</option>}
              </select>

              {uploadFeedback && (
                <p
                  className={`text-xs ${
                    uploadFeedback.type === "ok"
                      ? "text-emerald-700 dark:text-emerald-400"
                      : "text-rose-600 dark:text-rose-400"
                  }`}
                >
                  {uploadFeedback.text}
                </p>
              )}

              <div className="flex flex-wrap justify-end gap-2 pt-2">
                {uploadFeedback?.type === "ok" ? (
                  <>
                    <button
                      type="button"
                      onClick={closeUploadModal}
                      className="rounded-lg px-3.5 py-2 text-xs font-medium text-slate-600 hover:bg-slate-100 dark:text-neutral-300 dark:hover:bg-white/[0.06]"
                    >
                      Sluiten
                    </button>
                    {uploadFeedback.documentId && (
                      <Link
                        href={`/chat?document_id=${encodeURIComponent(uploadFeedback.documentId)}&document_title=${encodeURIComponent(uploadFeedback.documentTitle ?? "Geüpload document")}`}
                        className="inline-flex items-center gap-1.5 rounded-lg bg-navy-800 px-4 py-2 text-xs font-medium text-white hover:bg-navy-700 dark:bg-navy-600"
                      >
                        <IconMessageSquare className="h-3.5 w-3.5" />
                        Stel direct een vraag over dit document
                      </Link>
                    )}
                  </>
                ) : (
                  <>
                    <button
                      type="button"
                      onClick={closeUploadModal}
                      className="rounded-lg px-3.5 py-2 text-xs font-medium text-slate-600 hover:bg-slate-100 dark:text-neutral-300 dark:hover:bg-white/[0.06]"
                    >
                      Annuleren
                    </button>
                    <button
                      type="submit"
                      disabled={uploading || selectedFiles.length === 0}
                      className="rounded-lg bg-navy-800 px-4 py-2 text-xs font-medium text-white hover:bg-navy-700 disabled:opacity-40 dark:bg-navy-600"
                    >
                      {uploading
                        ? "Bezig…"
                        : selectedFiles.length > 1
                          ? `Upload ${selectedFiles.length} bestanden`
                          : "Uploaden"}
                    </button>
                  </>
                )}
              </div>
            </form>
          </div>
        </div>
      )}

      {compareOpen && (
        <div
          className="fixed inset-0 z-[70] flex items-center justify-center bg-slate-950/45 p-4 backdrop-blur-[2px]"
          role="dialog"
          aria-modal="true"
          aria-label="Documentversies vergelijken"
          onClick={() => setCompareOpen(false)}
        >
          <div
            className="flex max-h-[86vh] w-full max-w-4xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl dark:border-white/10 dark:bg-[#14171d]"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between border-b border-slate-200 px-5 py-4 dark:border-white/[0.07]">
              <div>
                <h2 className="text-base font-semibold text-slate-950 dark:text-white">
                  Versies vergelijken
                </h2>
                <p className="mt-0.5 text-xs text-slate-500 dark:text-neutral-400">
                  Deterministische vergelijking onder uw toegangsrechten (0 AI-kosten)
                </p>
              </div>
              <button
                type="button"
                aria-label="Sluiten"
                onClick={() => setCompareOpen(false)}
                className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-white/[0.08]"
              >
                <IconX className="h-4 w-4" />
              </button>
            </div>

            <div className="grid gap-3 border-b border-slate-100 bg-slate-50/70 px-5 py-3 dark:border-white/[0.06] dark:bg-white/[0.02] sm:grid-cols-2">
              <label className="text-[11px] font-medium text-slate-500 dark:text-neutral-400">
                <span className="mb-1 block">Oude / linker versie</span>
                <select
                  value={compareLeftId}
                  onChange={(e) => {
                    const nextLeft = e.target.value;
                    setCompareLeftId(nextLeft);
                    void runCompare(nextLeft, compareRightId);
                  }}
                  className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-normal text-slate-900 dark:border-white/10 dark:bg-[#0d0f12] dark:text-neutral-100"
                >
                  {docs.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.title} ({d.document_date})
                    </option>
                  ))}
                </select>
              </label>

              <label className="text-[11px] font-medium text-slate-500 dark:text-neutral-400">
                <span className="mb-1 block">Nieuwe / rechter versie</span>
                <select
                  value={compareRightId}
                  onChange={(e) => {
                    const nextRight = e.target.value;
                    setCompareRightId(nextRight);
                    void runCompare(compareLeftId, nextRight);
                  }}
                  className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-normal text-slate-900 dark:border-white/10 dark:bg-[#0d0f12] dark:text-neutral-100"
                >
                  {docs.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.title} ({d.document_date})
                    </option>
                  ))}
                </select>
              </label>
            </div>

            {compareResult && (
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 px-5 py-2.5 text-xs dark:border-white/[0.06]">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="rounded-full bg-emerald-50 px-2 py-0.5 font-medium text-emerald-800 dark:bg-emerald-500/15 dark:text-emerald-300">
                    +{compareResult.added_count} toegevoegd
                  </span>
                  <span className="rounded-full bg-rose-50 px-2 py-0.5 font-medium text-rose-700 dark:bg-rose-500/15 dark:text-rose-300">
                    −{compareResult.removed_count} verwijderd
                  </span>
                  <span className="text-slate-400">
                    {compareResult.unchanged_count} ongewijzigd
                  </span>
                </div>
                <label className="inline-flex cursor-pointer select-none items-center gap-1.5 text-slate-600 dark:text-neutral-300">
                  <input
                    type="checkbox"
                    checked={compareOnlyChanges}
                    onChange={(e) => setCompareOnlyChanges(e.target.checked)}
                    className="h-3.5 w-3.5 rounded border-slate-300 text-navy-800 focus:ring-navy-600"
                  />
                  <span>Alleen wijzigingen</span>
                </label>
              </div>
            )}

            <div className="min-h-0 flex-1 overflow-y-auto px-5 py-4">
              {compareLoading ? (
                <p className="py-10 text-center text-sm text-slate-400">Vergelijken…</p>
              ) : compareError ? (
                <p className="py-6 text-center text-sm text-rose-600 dark:text-rose-400">
                  {compareError}
                </p>
              ) : compareResult ? (
                (() => {
                  const visibleRows = compareOnlyChanges
                    ? compareResult.rows.filter((r) => r.kind !== "equal")
                    : compareResult.rows;
                  if (visibleRows.length === 0) {
                    return (
                      <p className="py-10 text-center text-sm text-slate-500 dark:text-neutral-400">
                        Beide documenten hebben identieke inhoud.
                      </p>
                    );
                  }
                  return (
                    <div className="divide-y divide-slate-100 overflow-hidden rounded-xl border border-slate-200 text-xs leading-relaxed dark:divide-white/[0.06] dark:border-white/[0.08]">
                      {visibleRows.map((row, idx) => (
                        <div key={idx} className="grid grid-cols-1 sm:grid-cols-2">
                          <div
                            className={`px-3 py-2 sm:border-r sm:border-slate-100 sm:dark:border-white/[0.06] ${
                              row.left_text && row.kind !== "equal"
                                ? "bg-rose-50/70 text-rose-900 dark:bg-rose-500/10 dark:text-rose-200"
                                : "text-slate-600 dark:text-neutral-300"
                            }`}
                          >
                            {row.left_text ?? <span className="text-slate-300">—</span>}
                          </div>
                          <div
                            className={`px-3 py-2 ${
                              row.right_text && row.kind !== "equal"
                                ? "bg-emerald-50/70 text-emerald-900 dark:bg-emerald-500/10 dark:text-emerald-200"
                                : "text-slate-600 dark:text-neutral-300"
                            }`}
                          >
                            {row.right_text ?? <span className="text-slate-300">—</span>}
                          </div>
                        </div>
                      ))}
                    </div>
                  );
                })()
              ) : null}
            </div>
          </div>
        </div>
      )}

      <SourcePassageDrawer
        open={chunkOpen}
        loading={chunkLoading}
        error={chunkError}
        passage={chunkPassage}
        onClose={() => setChunkOpen(false)}
      />
    </div>
  );
}

export default function DocumentsPage() {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-screen items-center justify-center text-sm text-slate-400">
          Laden…
        </div>
      }
    >
      <DocumentsPageContent />
    </Suspense>
  );
}
