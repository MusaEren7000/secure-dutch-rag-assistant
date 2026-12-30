"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode } from "react";

import {
  IconActivity,
  IconCheck,
  IconClock,
  IconDownload,
  IconFolder,
  IconLogOut,
  IconMenu,
  IconMoon,
  IconMoreHorizontal,
  IconPanelLeft,
  IconPencil,
  IconPin,
  IconPlus,
  IconSearch,
  IconSparkles,
  IconSun,
  IconTrash,
  IconX,
} from "@/components/Icons";
import { QuickSearchModal } from "@/components/QuickSearchModal";
import { useAuth } from "@/context/AuthContext";
import { useSessionHistory } from "@/context/SessionHistoryContext";
import { useTheme } from "@/context/ThemeContext";
import { DEMO_PERSONAS, personaByLevel, type DemoPersona } from "@/lib/api";
import { RENAMED_TITLE_MAX_LENGTH, type ChatThread } from "@/lib/chatHistory";
import type { DocumentSummary } from "@/lib/types";

const NAV_ITEMS = [
  { href: "/chat", label: "Assistent", icon: IconSparkles },
  { href: "/documenten", label: "Documenten", icon: IconFolder },
  { href: "/evaluatie", label: "Evaluatie", icon: IconActivity },
];

interface ActionMenuState {
  threadId: string;
  top: number;
  left: number;
  placeAbove: boolean;
}

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { user, csrfToken, loading, login, logout } = useAuth();
  const {
    threads,
    activeThreadId,
    selectThread,
    startNewChat,
    renameChat,
    togglePinChat,
    deleteChat,
  } = useSessionHistory();
  const { theme, toggleTheme } = useTheme();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const [shortcutsOpen, setShortcutsOpen] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [exportingThreadId, setExportingThreadId] = useState<string | null>(null);
  const [switching, setSwitching] = useState<string | null>(null);
  const [actionMenu, setActionMenu] = useState<ActionMenuState | null>(null);
  const [editingThreadId, setEditingThreadId] = useState<string | null>(null);
  const [editingTitle, setEditingTitle] = useState("");
  const [pendingDeleteThread, setPendingDeleteThread] = useState<ChatThread | null>(null);
  const popoverRef = useRef<HTMLDivElement | null>(null);
  const actionMenuRef = useRef<HTMLDivElement | null>(null);
  const editInputRef = useRef<HTMLInputElement | null>(null);
  const cancelEditRef = useRef(false);

  useEffect(() => {
    setMobileOpen(false);
    setMenuOpen(false);
    setActionMenu(null);
    setSearchOpen(false);
  }, [pathname]);

  useEffect(() => {
    setActionMenu(null);
    setEditingThreadId(null);
    setEditingTitle("");
    setSearchOpen(false);
    setPendingDeleteThread(null);
  }, [user?.username]);

  useEffect(() => {
    if (!pendingDeleteThread) return;
    function onKey(e: globalThis.KeyboardEvent) {
      if (e.key === "Escape") setPendingDeleteThread(null);
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [pendingDeleteThread]);

  useEffect(() => {
    try {
      const saved = window.localStorage.getItem("vdb_sidebar_collapsed");
      if (saved === "1") setSidebarCollapsed(true);
    } catch {
      // Negeer opslagfouten.
    }
  }, []);

  useEffect(() => {
    function onGlobalShortcut(e: globalThis.KeyboardEvent) {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        if (!user) return;
        e.preventDefault();
        setActionMenu(null);
        setMenuOpen(false);
        setMobileOpen(false);
        setSearchOpen((prev) => !prev);
      } else if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "b") {
        e.preventDefault();
        setActionMenu(null);
        setMenuOpen(false);
        setSidebarCollapsed((prev) => {
          const next = !prev;
          try {
            window.localStorage.setItem("vdb_sidebar_collapsed", next ? "1" : "0");
          } catch {
            // Negeer opslagfouten.
          }
          return next;
        });
      } else if (e.key === "?" && !e.metaKey && !e.ctrlKey && !e.altKey) {
        const target = e.target as HTMLElement | null;
        const tag = target?.tagName.toLowerCase() ?? "";
        if (
          tag === "input" ||
          tag === "textarea" ||
          tag === "select" ||
          target?.isContentEditable
        ) {
          return;
        }
        e.preventDefault();
        setMenuOpen(false);
        setActionMenu(null);
        setShortcutsOpen((prev) => !prev);
      } else if (e.key === "Escape") {
        setShortcutsOpen(false);
      }
    }
    window.addEventListener("keydown", onGlobalShortcut);
    return () => window.removeEventListener("keydown", onGlobalShortcut);
  }, [user]);

  function toggleSidebarCollapsed() {
    setActionMenu(null);
    setMenuOpen(false);
    setSidebarCollapsed((prev) => {
      const next = !prev;
      try {
        window.localStorage.setItem("vdb_sidebar_collapsed", next ? "1" : "0");
      } catch {
        // Negeer opslagfouten.
      }
      return next;
    });
  }

  useEffect(() => {
    if (!menuOpen) return;
    function onOutside(e: MouseEvent) {
      if (popoverRef.current && !popoverRef.current.contains(e.target as Node)) {
        setMenuOpen(false);
      }
    }
    function onKey(e: KeyboardEvent | globalThis.KeyboardEvent) {
      if (e.key === "Escape") setMenuOpen(false);
    }
    document.addEventListener("mousedown", onOutside);
    window.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onOutside);
      window.removeEventListener("keydown", onKey);
    };
  }, [menuOpen]);

  useEffect(() => {
    if (!actionMenu) return;
    function onOutside(e: MouseEvent) {
      const target = e.target as HTMLElement | null;
      if (
        actionMenuRef.current &&
        target &&
        !actionMenuRef.current.contains(target) &&
        !target.closest('[data-chat-menu-trigger="true"]')
      ) {
        setActionMenu(null);
      }
    }
    function onKey(e: globalThis.KeyboardEvent) {
      if (e.key === "Escape") setActionMenu(null);
    }
    function onResize() {
      setActionMenu(null);
    }
    document.addEventListener("mousedown", onOutside);
    window.addEventListener("keydown", onKey);
    window.addEventListener("resize", onResize);
    return () => {
      document.removeEventListener("mousedown", onOutside);
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("resize", onResize);
    };
  }, [actionMenu]);

  useEffect(() => {
    if (!editingThreadId) return;
    const input = editInputRef.current;
    if (input) {
      input.focus();
      input.select();
    }
  }, [editingThreadId]);

  async function handleQuickSwitch(persona: DemoPersona) {
    setSwitching(persona.username);
    try {
      await login(persona.username, persona.password);
      setMenuOpen(false);
      if (pathname === "/login") {
        router.push("/chat");
      } else {
        router.refresh();
      }
    } finally {
      setSwitching(null);
    }
  }

  async function handleLogout() {
    setMenuOpen(false);
    await logout();
    router.push("/login");
  }

  function handleNewQuestion() {
    setActionMenu(null);
    setEditingThreadId(null);
    startNewChat();
    setMobileOpen(false);
    if (pathname !== "/chat") {
      router.push("/chat");
    }
  }

  function handleSelectThread(threadId: string) {
    setActionMenu(null);
    setMobileOpen(false);
    setSearchOpen(false);
    selectThread(threadId);
    if (pathname !== "/chat") {
      router.push("/chat");
    }
  }

  function handleOpenSearch() {
    setActionMenu(null);
    setMenuOpen(false);
    setMobileOpen(false);
    setSearchOpen(true);
  }

  function handleAskDocumentFromSearch(doc: DocumentSummary) {
    setSearchOpen(false);
    setMobileOpen(false);
    startNewChat();
    router.push(
      `/chat?document_id=${encodeURIComponent(doc.id)}&document_title=${encodeURIComponent(doc.title)}`,
    );
  }

  function handleInspectDocumentFromSearch(doc: DocumentSummary) {
    setSearchOpen(false);
    setMobileOpen(false);
    router.push(`/documenten?doc=${encodeURIComponent(doc.id)}`);
  }

  function handleToggleActionMenu(
    e: React.MouseEvent<HTMLButtonElement>,
    threadId: string,
  ) {
    e.stopPropagation();
    if (actionMenu?.threadId === threadId) {
      setActionMenu(null);
      return;
    }
    const rect = e.currentTarget.getBoundingClientRect();
    const menuWidth = 176;
    const estimatedHeight = 168;
    const placeAbove = window.innerHeight - rect.bottom < estimatedHeight + 12;
    const left = Math.min(
      Math.max(8, rect.right - menuWidth),
      Math.max(8, window.innerWidth - menuWidth - 8),
    );
    const top = placeAbove ? rect.top - 4 : rect.bottom + 4;
    setActionMenu({ threadId, top, left, placeAbove });
  }

  function handleStartRename(thread: ChatThread) {
    setActionMenu(null);
    cancelEditRef.current = false;
    setEditingThreadId(thread.id);
    setEditingTitle(thread.title);
  }

  function commitRename(threadId: string) {
    if (cancelEditRef.current) {
      cancelEditRef.current = false;
      setEditingThreadId(null);
      setEditingTitle("");
      return;
    }
    renameChat(threadId, editingTitle);
    setEditingThreadId(null);
    setEditingTitle("");
  }

  function handleRenameKeyDown(e: KeyboardEvent<HTMLInputElement>, threadId: string) {
    if (e.key === "Enter") {
      e.preventDefault();
      commitRename(threadId);
    } else if (e.key === "Escape") {
      e.preventDefault();
      cancelEditRef.current = true;
      setEditingThreadId(null);
      setEditingTitle("");
    }
  }

  function handleTogglePin(threadId: string) {
    setActionMenu(null);
    togglePinChat(threadId);
  }

  function handleRequestDelete(thread: ChatThread) {
    setActionMenu(null);
    setPendingDeleteThread(thread);
  }

  function handleConfirmDelete() {
    if (!pendingDeleteThread) return;
    const threadId = pendingDeleteThread.id;
    if (editingThreadId === threadId) {
      setEditingThreadId(null);
      setEditingTitle("");
    }
    deleteChat(threadId);
    setPendingDeleteThread(null);
  }

  async function handleExportThreadPdf(thread: ChatThread) {
    setActionMenu(null);
    if (!csrfToken || exportingThreadId) return;
    setExportingThreadId(thread.id);
    try {
      const resp = await fetch(`/api/threads/${thread.id}/export-pdf`, {
        method: "POST",
        credentials: "same-origin",
        headers: { "X-CSRF-Token": csrfToken },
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
      const slug =
        thread.title
          .toLowerCase()
          .replace(/[^a-z0-9]+/g, "-")
          .replace(/^-+|-+$/g, "")
          .slice(0, 40) || "dossier";
      const today = new Date().toISOString().slice(0, 10);
      a.download = `gesprek-${slug}-${today}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.setTimeout(() => window.URL.revokeObjectURL(url), 1000);
    } catch {
      // Houd de zijbalk rustig bij een afgebroken download.
    } finally {
      setExportingThreadId(null);
    }
  }

  const activePersona = user ? personaByLevel(user.access_level) : null;
  const pinnedThreads = threads.filter((t) => t.pinned);
  const recentThreads = threads.filter((t) => !t.pinned);
  const actionMenuThread = actionMenu
    ? threads.find((t) => t.id === actionMenu.threadId) ?? null
    : null;

  function renderThreadRow(thread: ChatThread, attachEditRef: boolean) {
    const isActive = pathname === "/chat" && activeThreadId === thread.id;
    const isMenuOpen = actionMenu?.threadId === thread.id;
    const isEditing = editingThreadId === thread.id;

    if (isEditing) {
      return (
        <div
          key={thread.id}
          className="rounded-lg bg-white px-2 py-1 ring-1 ring-navy-300 dark:bg-[#14171d] dark:ring-white/25"
        >
          <input
            ref={attachEditRef ? editInputRef : undefined}
            type="text"
            value={editingTitle}
            maxLength={RENAMED_TITLE_MAX_LENGTH}
            aria-label="Nieuwe naam voor chat"
            onChange={(e) => setEditingTitle(e.target.value)}
            onKeyDown={(e) => handleRenameKeyDown(e, thread.id)}
            onBlur={() => commitRename(thread.id)}
            className="w-full bg-transparent text-xs text-slate-900 focus:outline-none dark:text-neutral-100"
          />
        </div>
      );
    }

    return (
      <div
        key={thread.id}
        className={`group relative flex items-center rounded-lg transition-colors ${
          isActive
            ? "bg-navy-50 text-navy-900 dark:bg-white/[0.08] dark:text-white"
            : "text-slate-600 hover:bg-slate-200/50 hover:text-slate-900 dark:text-neutral-400 dark:hover:bg-white/[0.05] dark:hover:text-neutral-200"
        }`}
      >
        <button
          type="button"
          onClick={() => handleSelectThread(thread.id)}
          title={thread.title}
          className="flex min-w-0 flex-1 items-center gap-1.5 py-1.5 pl-2 pr-1 text-left text-xs"
        >
          {thread.pinned && (
            <IconPin className="h-3 w-3 shrink-0 text-navy-600 dark:text-neutral-400" />
          )}
          <span className={`truncate ${isActive ? "font-medium" : ""}`}>
            {thread.title}
          </span>
        </button>

        <button
          type="button"
          data-chat-menu-trigger="true"
          aria-label="Opties voor chat"
          aria-haspopup="menu"
          aria-expanded={isMenuOpen}
          onClick={(e) => handleToggleActionMenu(e, thread.id)}
          className={`mr-1 flex h-6 w-6 shrink-0 items-center justify-center rounded-md text-slate-400 transition-opacity hover:bg-slate-200/80 hover:text-slate-700 focus:opacity-100 dark:text-neutral-500 dark:hover:bg-white/10 dark:hover:text-neutral-200 ${
            isMenuOpen
              ? "bg-slate-200/80 text-slate-700 opacity-100 dark:bg-white/10 dark:text-neutral-200"
              : "opacity-0 group-hover:opacity-100 group-focus-within:opacity-100"
          }`}
        >
          <IconMoreHorizontal className="h-3.5 w-3.5" />
        </button>
      </div>
    );
  }

  function renderSidebar(isMobile: boolean) {
    const attachEditRef = isMobile ? mobileOpen : !mobileOpen;
    const collapsed = !isMobile && sidebarCollapsed;

    return (
      <div className={`flex h-full flex-col py-4 ${collapsed ? "px-2" : "px-3"}`}>
        {/* Merk & Navy monogram + inklapknop */}
        {collapsed ? (
          <div className="mb-4 flex justify-center">
            <button
              type="button"
              onClick={toggleSidebarCollapsed}
              aria-label="Zijbalk uitklappen"
              title="Zijbalk uitklappen (Ctrl+B)"
              className="flex h-9 w-9 items-center justify-center rounded-lg text-slate-600 transition-colors hover:bg-slate-200/60 hover:text-navy-900 dark:text-neutral-300 dark:hover:bg-white/[0.08] dark:hover:text-white"
            >
              <IconPanelLeft className="h-4 w-4" />
            </button>
          </div>
        ) : (
          <div className="mb-5 flex items-center gap-1.5 px-1">
            <Link
              href="/chat"
              className="flex min-w-0 flex-1 items-center gap-2.5 text-slate-900 dark:text-neutral-100"
            >
              <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-navy-800 text-[11px] font-semibold tracking-tight text-white dark:bg-navy-600">
                VB
              </span>
              <span className="min-w-0 flex-1 truncate text-[13px] font-semibold tracking-tight">
                Van der Berg &amp; De Vries
              </span>
            </Link>
            {!isMobile && (
              <button
                type="button"
                onClick={toggleSidebarCollapsed}
                aria-label="Zijbalk inklappen"
                title="Zijbalk inklappen (Ctrl+B)"
                className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg text-slate-400 transition-colors hover:bg-slate-200/60 hover:text-slate-800 dark:text-neutral-500 dark:hover:bg-white/[0.08] dark:hover:text-neutral-200"
              >
                <IconPanelLeft className="h-4 w-4" />
              </button>
            )}
          </div>
        )}

        {/* Subtiele primaire actie */}
        <button
          type="button"
          onClick={handleNewQuestion}
          aria-label="Nieuwe vraag"
          title={collapsed ? "Nieuwe vraag" : undefined}
          className={`mb-3 flex items-center justify-center rounded-lg border border-slate-200 bg-white text-xs font-medium text-navy-800 shadow-[0_1px_2px_rgba(15,23,42,0.04)] transition-colors hover:border-navy-200 hover:bg-navy-50/70 dark:border-white/10 dark:bg-white/[0.04] dark:text-neutral-100 dark:hover:bg-white/[0.08] ${
            collapsed ? "mx-auto h-9 w-9 p-0" : "w-full gap-1.5 px-3 py-2"
          }`}
        >
          {collapsed ? <IconPlus className="h-4 w-4" /> : <span>+ Nieuwe vraag</span>}
        </button>

        {/* 3 rustige navigatielinks + Zoeken (zoals Claude / ChatGPT / Gemini) */}
        <nav aria-label="Hoofdnavigatie" className="space-y-0.5">
          {user && (
            <button
              type="button"
              onClick={handleOpenSearch}
              aria-label="Zoeken"
              title={collapsed ? "Zoeken (Ctrl+K)" : undefined}
              className={`flex items-center rounded-lg text-[13px] font-medium text-slate-600 transition-colors hover:bg-slate-200/50 hover:text-slate-900 dark:text-neutral-400 dark:hover:bg-white/[0.04] dark:hover:text-neutral-200 ${
                collapsed
                  ? "mx-auto h-9 w-9 justify-center p-0"
                  : "w-full justify-between gap-2 px-2.5 py-2 text-left"
              }`}
            >
              {collapsed ? (
                <IconSearch className="h-4 w-4 opacity-80" />
              ) : (
                <>
                  <span className="flex items-center gap-2.5">
                    <IconSearch className="h-4 w-4 shrink-0 opacity-75" />
                    <span>Zoeken</span>
                  </span>
                  <kbd className="rounded border border-slate-200/90 bg-white px-1.5 py-0.5 text-[10px] font-medium leading-none text-slate-400 dark:border-white/10 dark:bg-white/[0.04] dark:text-neutral-500">
                    Ctrl K
                  </kbd>
                </>
              )}
            </button>
          )}
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = pathname === item.href || pathname.startsWith(`${item.href}/`);
            return (
              <Link
                key={item.href}
                href={item.href}
                aria-label={item.label}
                title={collapsed ? item.label : undefined}
                className={`flex items-center rounded-lg text-[13px] font-medium transition-colors ${
                  collapsed
                    ? "mx-auto h-9 w-9 justify-center p-0"
                    : "gap-2.5 px-2.5 py-2"
                } ${
                  active
                    ? "bg-navy-50 text-navy-900 dark:bg-white/[0.09] dark:text-white"
                    : "text-slate-600 hover:bg-slate-200/50 hover:text-slate-900 dark:text-neutral-400 dark:hover:bg-white/[0.04] dark:hover:text-neutral-200"
                }`}
              >
                <Icon
                  className={`h-4 w-4 shrink-0 ${
                    active ? "text-navy-800 dark:text-white" : "opacity-75"
                  }`}
                />
                {!collapsed && <span>{item.label}</span>}
              </Link>
            );
          })}
        </nav>

        {/* Opgeslagen chats per rol (Vastgezet + Recente chats) */}
        {!collapsed && user && threads.length > 0 ? (
          <div
            onScroll={() => {
              if (actionMenu) setActionMenu(null);
            }}
            className="mt-7 min-h-0 flex-1 space-y-5 overflow-y-auto px-0.5"
          >
            {pinnedThreads.length > 0 && (
              <section aria-label="Vastgezette chats">
                <p className="mb-1.5 flex items-center gap-1.5 px-2 text-[10px] font-semibold uppercase tracking-[0.12em] text-slate-400 dark:text-neutral-500">
                  <IconPin className="h-3 w-3" />
                  Vastgezet
                </p>
                <div className="space-y-0.5">
                  {pinnedThreads.map((t) => renderThreadRow(t, attachEditRef))}
                </div>
              </section>
            )}

            {recentThreads.length > 0 && (
              <section aria-label="Recente chats">
                <p className="mb-1.5 flex items-center gap-1.5 px-2 text-[10px] font-semibold uppercase tracking-[0.12em] text-slate-400 dark:text-neutral-500">
                  <IconClock className="h-3 w-3" />
                  Recente chats
                </p>
                <div className="space-y-0.5">
                  {recentThreads.map((t) => renderThreadRow(t, attachEditRef))}
                </div>
              </section>
            )}
          </div>
        ) : (
          <div className="flex-1" />
        )}

        {/* Compacte onderbalk: gebruiker-popover + thema-knop */}
        <div ref={popoverRef} className="relative pt-3">
          {menuOpen && (
            <div
              className={`absolute z-40 rounded-xl border border-slate-200 bg-white p-1.5 shadow-lg dark:border-white/10 dark:bg-[#14171d] ${
                collapsed ? "bottom-0 left-full ml-2 w-56" : "bottom-full left-0 right-0 mb-2"
              }`}
            >
              <p className="px-2.5 pb-1 pt-1.5 text-[10px] font-semibold uppercase tracking-wider text-slate-400 dark:text-neutral-500">
                Wissel demo-rol
              </p>
              {DEMO_PERSONAS.map((persona) => {
                const isCurrent = user?.username === persona.username;
                return (
                  <button
                    key={persona.username}
                    type="button"
                    disabled={switching !== null}
                    onClick={() => void handleQuickSwitch(persona)}
                    className="flex w-full items-center justify-between rounded-lg px-2.5 py-2 text-left text-xs transition-colors hover:bg-slate-100 dark:hover:bg-white/[0.06]"
                  >
                    <span className="flex items-center gap-2">
                      <span className={`h-1.5 w-1.5 rounded-full ${persona.accentDotClass}`} />
                      <span className="font-medium text-slate-900 dark:text-neutral-100">
                        {switching === persona.username ? "Wisselen…" : persona.roleLabel}
                      </span>
                    </span>
                    <span className="flex items-center gap-1.5 tabular-nums text-[11px] text-slate-400">
                      <span>{persona.visibleCount}</span>
                      {isCurrent && (
                        <IconCheck className="h-3.5 w-3.5 text-navy-800 dark:text-white" />
                      )}
                    </span>
                  </button>
                );
              })}

              <div className="mt-1 border-t border-slate-100 pt-1 dark:border-white/[0.08]">
                <button
                  type="button"
                  onClick={() => {
                    setMenuOpen(false);
                    setShortcutsOpen(true);
                  }}
                  className="flex w-full items-center justify-between rounded-lg px-2.5 py-1.5 text-xs text-slate-600 transition-colors hover:bg-slate-100 hover:text-slate-900 dark:text-neutral-400 dark:hover:bg-white/[0.06] dark:hover:text-white"
                >
                  <span>Sneltoetsen</span>
                  <kbd className="rounded border border-slate-200 bg-slate-50 px-1.5 py-0.5 text-[10px] text-slate-400 dark:border-white/10 dark:bg-white/[0.04]">
                    ?
                  </kbd>
                </button>
                {user && (
                  <button
                    type="button"
                    onClick={() => void handleLogout()}
                    className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs text-slate-600 transition-colors hover:bg-slate-100 hover:text-slate-900 dark:text-neutral-400 dark:hover:bg-white/[0.06] dark:hover:text-white"
                  >
                    <IconLogOut className="h-3.5 w-3.5" />
                    <span>Uitloggen</span>
                  </button>
                )}
              </div>
            </div>
          )}

          <div
            className={`flex border-t border-slate-200/80 pt-3 dark:border-white/[0.07] ${
              collapsed ? "flex-col items-center gap-2" : "items-center gap-1.5"
            }`}
          >
            <button
              type="button"
              onClick={() => setMenuOpen((prev) => !prev)}
              aria-label="Gebruikersmenu"
              title={
                collapsed && user && activePersona
                  ? `${activePersona.personName} (${user.role_label})`
                  : undefined
              }
              className={`flex items-center rounded-lg transition-colors hover:bg-slate-200/50 dark:hover:bg-white/[0.05] ${
                collapsed ? "h-9 w-9 justify-center p-0" : "min-w-0 flex-1 gap-2.5 px-2 py-1.5 text-left"
              }`}
            >
              {loading ? (
                <span className="text-xs text-slate-400">{collapsed ? "…" : "Laden…"}</span>
              ) : user && activePersona ? (
                <>
                  <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-navy-100 text-[11px] font-semibold text-navy-800 dark:bg-white/10 dark:text-neutral-200">
                    {activePersona.initials}
                  </span>
                  {!collapsed && (
                    <span className="min-w-0 flex-1 leading-tight">
                      <span className="block truncate text-xs font-medium text-slate-900 dark:text-neutral-100">
                        {activePersona.personName}
                      </span>
                      <span className="block text-[11px] text-slate-500 dark:text-neutral-400">
                        {user.role_label}
                      </span>
                    </span>
                  )}
                </>
              ) : (
                <span className="text-xs font-medium text-navy-800 dark:text-neutral-300">
                  {collapsed ? "In" : "Inloggen / Kies rol"}
                </span>
              )}
            </button>

            <button
              type="button"
              onClick={toggleTheme}
              aria-label={
                theme === "dark" ? "Schakel naar licht thema" : "Schakel naar donker thema"
              }
              title={theme === "dark" ? "Licht thema" : "Donker thema"}
              className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-slate-500 transition-colors hover:bg-slate-200/50 hover:text-slate-900 dark:text-neutral-400 dark:hover:bg-white/[0.06] dark:hover:text-white"
            >
              {theme === "dark" ? (
                <IconSun className="h-4 w-4" />
              ) : (
                <IconMoon className="h-4 w-4" />
              )}
            </button>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="flex min-h-screen bg-white text-slate-900 dark:bg-[#0d0f12] dark:text-neutral-100">
      {/* Desktop zijbalk */}
      <aside
        className={`hidden border-r border-slate-200/80 bg-[#f6f7f9] dark:border-white/[0.06] dark:bg-[#111318] lg:sticky lg:top-0 lg:block lg:h-screen lg:shrink-0 lg:transition-[width] lg:duration-200 ${
          sidebarCollapsed ? "lg:w-[64px]" : "lg:w-[248px]"
        }`}
      >
        {renderSidebar(false)}
      </aside>

      {/* Mobiele lade */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-50 flex bg-black/45 backdrop-blur-[2px] lg:hidden"
          onClick={() => setMobileOpen(false)}
        >
          <aside
            className="flex h-full w-[264px] flex-col border-r border-slate-200 bg-[#f6f7f9] dark:border-white/10 dark:bg-[#111318]"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex justify-end px-3 pt-3">
              <button
                type="button"
                aria-label="Menu sluiten"
                onClick={() => setMobileOpen(false)}
                className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-200/60 dark:hover:bg-white/10"
              >
                <IconX className="h-4 w-4" />
              </button>
            </div>
            <div className="min-h-0 flex-1">{renderSidebar(true)}</div>
          </aside>
        </div>
      )}

      {/* Zwevend actiemenu buiten scrollcontainer zodat niets wordt afgesneden */}
      {actionMenu && actionMenuThread && (
        <div
          ref={actionMenuRef}
          role="menu"
          style={{
            top: `${actionMenu.top}px`,
            left: `${actionMenu.left}px`,
            transform: actionMenu.placeAbove ? "translateY(-100%)" : undefined,
          }}
          className="fixed z-[60] w-44 rounded-xl border border-slate-200 bg-white p-1 shadow-lg dark:border-white/10 dark:bg-[#161922]"
        >
          <button
            type="button"
            role="menuitem"
            onClick={() => handleTogglePin(actionMenuThread.id)}
            className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-xs text-slate-700 transition-colors hover:bg-slate-100 hover:text-slate-950 dark:text-neutral-200 dark:hover:bg-white/[0.07]"
          >
            <IconPin className="h-3.5 w-3.5 shrink-0 opacity-80" />
            <span>{actionMenuThread.pinned ? "Losmaken" : "Vastzetten"}</span>
          </button>

          <button
            type="button"
            role="menuitem"
            onClick={() => handleStartRename(actionMenuThread)}
            className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-xs text-slate-700 transition-colors hover:bg-slate-100 hover:text-slate-950 dark:text-neutral-200 dark:hover:bg-white/[0.07]"
          >
            <IconPencil className="h-3.5 w-3.5 shrink-0 opacity-80" />
            <span>Naam wijzigen</span>
          </button>

          {actionMenuThread.entries.some(
            (entry) => Boolean(entry.chatResponse || entry.searchResponse),
          ) && (
            <button
              type="button"
              role="menuitem"
              disabled={exportingThreadId === actionMenuThread.id}
              onClick={() => void handleExportThreadPdf(actionMenuThread)}
              className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-xs text-slate-700 transition-colors hover:bg-slate-100 hover:text-slate-950 disabled:opacity-50 dark:text-neutral-200 dark:hover:bg-white/[0.07]"
            >
              <IconDownload className="h-3.5 w-3.5 shrink-0 opacity-80" />
              <span>
                {exportingThreadId === actionMenuThread.id
                  ? "Exporteren…"
                  : "Exporteer PDF"}
              </span>
            </button>
          )}

          <div className="my-1 border-t border-slate-100 dark:border-white/[0.07]" />

          <button
            type="button"
            role="menuitem"
            onClick={() => handleRequestDelete(actionMenuThread)}
            className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-xs text-red-600 transition-colors hover:bg-red-50 hover:text-red-700 dark:text-red-400 dark:hover:bg-red-500/10"
          >
            <IconTrash className="h-3.5 w-3.5 shrink-0" />
            <span>Verwijderen</span>
          </button>
        </div>
      )}

      {/* Hoofdcanvas */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex items-center justify-between border-b border-slate-200/80 bg-white/95 px-4 py-2.5 backdrop-blur-md dark:border-white/[0.06] dark:bg-[#0d0f12]/95 lg:hidden">
          <button
            type="button"
            aria-label="Menu openen"
            onClick={() => setMobileOpen(true)}
            className="rounded-lg p-1.5 text-slate-600 dark:text-neutral-300"
          >
            <IconMenu className="h-4 w-4" />
          </button>
          <span className="flex items-center gap-2 text-xs font-semibold text-slate-900 dark:text-neutral-100">
            <span className="flex h-5 w-5 items-center justify-center rounded bg-navy-800 text-[9px] font-semibold text-white">
              VB
            </span>
            Van der Berg &amp; De Vries
          </span>
          <div className="flex items-center gap-0.5">
            {user && (
              <button
                type="button"
                aria-label="Zoeken"
                onClick={handleOpenSearch}
                className="rounded-lg p-1.5 text-slate-600 dark:text-neutral-300"
              >
                <IconSearch className="h-4 w-4" />
              </button>
            )}
            <button
              type="button"
              aria-label="Wissel thema"
              onClick={toggleTheme}
              className="rounded-lg p-1.5 text-slate-600 dark:text-neutral-300"
            >
              {theme === "dark" ? (
                <IconSun className="h-4 w-4" />
              ) : (
                <IconMoon className="h-4 w-4" />
              )}
            </button>
          </div>
        </header>

        <main className="flex-1">{children}</main>
      </div>

      <QuickSearchModal
        open={searchOpen}
        onClose={() => setSearchOpen(false)}
        onSelectThread={handleSelectThread}
        onAskDocument={handleAskDocumentFromSearch}
        onInspectDocument={handleInspectDocumentFromSearch}
      />

      {shortcutsOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="shortcuts-modal-title"
          className="fixed inset-0 z-[80] flex items-center justify-center bg-slate-900/40 px-4 backdrop-blur-[2px]"
          onClick={() => setShortcutsOpen(false)}
        >
          <div
            className="w-full max-w-sm rounded-2xl border border-slate-200 bg-white p-5 shadow-[0_24px_70px_-16px_rgba(15,23,42,0.3)] dark:border-white/10 dark:bg-[#14171d] dark:shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between">
              <h2
                id="shortcuts-modal-title"
                className="text-base font-semibold text-slate-950 dark:text-white"
              >
                Sneltoetsen
              </h2>
              <button
                type="button"
                aria-label="Sluiten"
                onClick={() => setShortcutsOpen(false)}
                className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-white/10"
              >
                <IconX className="h-4 w-4" />
              </button>
            </div>
            <ul className="mt-4 divide-y divide-slate-100 text-xs dark:divide-white/[0.06]">
              {[
                { keys: "Ctrl K", desc: "Zoek in gesprekken en documenten" },
                { keys: "Ctrl B", desc: "Zijbalk in- of uitklappen" },
                { keys: "Enter", desc: "Vraag versturen" },
                { keys: "Shift Enter", desc: "Nieuwe regel in vraag" },
                { keys: "Esc", desc: "Venster of menu sluiten" },
                { keys: "?", desc: "Dit overzicht tonen" },
              ].map((s) => (
                <li key={s.keys} className="flex items-center justify-between py-2.5">
                  <span className="text-slate-600 dark:text-neutral-300">{s.desc}</span>
                  <kbd className="rounded border border-slate-200 bg-slate-50 px-1.5 py-0.5 font-mono text-[10px] font-medium text-slate-600 dark:border-white/10 dark:bg-white/[0.06] dark:text-neutral-300">
                    {s.keys}
                  </kbd>
                </li>
              ))}
            </ul>
          </div>
        </div>
      )}

      {pendingDeleteThread && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="delete-thread-title"
          className="fixed inset-0 z-[80] flex items-center justify-center bg-slate-900/40 px-4 backdrop-blur-[2px]"
          onClick={() => setPendingDeleteThread(null)}
        >
          <div
            className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-5 shadow-[0_24px_70px_-16px_rgba(15,23,42,0.3)] dark:border-white/10 dark:bg-[#14171d] dark:shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <h2
              id="delete-thread-title"
              className="text-base font-semibold text-slate-950 dark:text-white"
            >
              Chat definitief verwijderen?
            </h2>
            <p className="mt-2 text-sm leading-relaxed text-slate-600 dark:text-neutral-300">
              Weet u zeker dat u{" "}
              <span className="font-medium text-slate-900 dark:text-white">
                &ldquo;{pendingDeleteThread.title}&rdquo;
              </span>{" "}
              wilt verwijderen? Alle vragen en antwoorden in dit gesprek worden definitief
              gewist.
            </p>
            <div className="mt-5 flex items-center justify-end gap-2">
              <button
                type="button"
                autoFocus
                onClick={() => setPendingDeleteThread(null)}
                className="rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 transition-colors hover:bg-slate-50 dark:border-white/10 dark:bg-white/[0.04] dark:text-neutral-200 dark:hover:bg-white/[0.08]"
              >
                Annuleren
              </button>
              <button
                type="button"
                onClick={handleConfirmDelete}
                className="rounded-lg bg-rose-600 px-3.5 py-2 text-xs font-medium text-white transition-colors hover:bg-rose-700 dark:bg-rose-600 dark:hover:bg-rose-500"
              >
                Definitief verwijderen
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
