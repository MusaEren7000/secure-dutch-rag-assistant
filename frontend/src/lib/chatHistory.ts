import type {
  ChatResponse,
  FeedbackRating,
  FeedbackReason,
  SearchResponse,
  ServerChatMessage,
  ServerChatThread,
} from "@/lib/types";

export type WorkMode = "rag" | "retrieval";

export interface ConversationEntry {
  id: string;
  kind: WorkMode;
  question: string;
  chatResponse?: ChatResponse;
  searchResponse?: SearchResponse;
  fallbackSearch?: SearchResponse;
  fallbackLoading?: boolean;
  progressStep?: string;
  feedbackRating?: FeedbackRating;
  feedbackReason?: FeedbackReason | null;
  error?: string;
  errorStatus?: number;
}

export interface ChatThread {
  id: string;
  title: string;
  pinned: boolean;
  createdAt: number;
  updatedAt: number;
  entries: ConversationEntry[];
}

export const MAX_THREADS = 30;
export const DEFAULT_TITLE_MAX_LENGTH = 60;
export const RENAMED_TITLE_MAX_LENGTH = 80;

export function storageKeyForUser(username: string): string {
  return `vdb_chats_v1_${username}`;
}

function normalizeWhitespace(value: string): string {
  return value.replace(/\s+/g, " ").trim();
}

export function defaultTitleFromQuestion(question: string): string {
  const cleaned = normalizeWhitespace(question);
  if (!cleaned) return "Nieuwe chat";
  if (cleaned.length <= DEFAULT_TITLE_MAX_LENGTH) return cleaned;
  return `${cleaned.slice(0, DEFAULT_TITLE_MAX_LENGTH - 1).trimEnd()}…`;
}

export function sortThreads(threads: ChatThread[]): ChatThread[] {
  return [...threads].sort((a, b) => {
    if (a.pinned !== b.pinned) return a.pinned ? -1 : 1;
    if (b.updatedAt !== a.updatedAt) return b.updatedAt - a.updatedAt;
    return b.createdAt - a.createdAt;
  });
}

export function newClientUuid(): string {
  if (typeof globalThis.crypto !== "undefined" && typeof globalThis.crypto.randomUUID === "function") {
    return globalThis.crypto.randomUUID();
  }
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
    const r = Math.floor(Math.random() * 16);
    const v = c === "x" ? r : (r & 0x3) | 0x8;
    return v.toString(16);
  });
}

export function serializeEntryPayload(entry: ConversationEntry): Record<string, unknown> {
  const payload: Record<string, unknown> = {};
  if (entry.chatResponse !== undefined) payload.chatResponse = entry.chatResponse;
  if (entry.searchResponse !== undefined) payload.searchResponse = entry.searchResponse;
  if (entry.fallbackSearch !== undefined) payload.fallbackSearch = entry.fallbackSearch;
  if (entry.feedbackRating !== undefined) payload.feedbackRating = entry.feedbackRating;
  if (entry.feedbackReason !== undefined) payload.feedbackReason = entry.feedbackReason;
  if (entry.error !== undefined) payload.error = entry.error;
  if (entry.errorStatus !== undefined) payload.errorStatus = entry.errorStatus;
  return payload;
}

export function entryFromServerMessage(msg: ServerChatMessage): ConversationEntry {
  const p = isRecord(msg.payload_json) ? msg.payload_json : {};
  const entry: ConversationEntry = {
    id: msg.id,
    kind: msg.kind,
    question: msg.question,
  };
  if (isRecord(p.chatResponse)) entry.chatResponse = p.chatResponse as unknown as ChatResponse;
  if (isRecord(p.searchResponse)) entry.searchResponse = p.searchResponse as unknown as SearchResponse;
  if (isRecord(p.fallbackSearch)) entry.fallbackSearch = p.fallbackSearch as unknown as SearchResponse;
  if (p.feedbackRating === "helpful" || p.feedbackRating === "incorrect") {
    entry.feedbackRating = p.feedbackRating;
  }
  if (
    p.feedbackReason === null ||
    p.feedbackReason === "verouderd" ||
    p.feedbackReason === "verkeerde_bron" ||
    p.feedbackReason === "onvolledig" ||
    p.feedbackReason === "anders"
  ) {
    entry.feedbackReason = p.feedbackReason;
  }
  if (typeof p.error === "string") entry.error = p.error;
  if (typeof p.errorStatus === "number") entry.errorStatus = p.errorStatus;
  return entry;
}

export function threadFromServer(thread: ServerChatThread): ChatThread {
  const createdMs = Date.parse(thread.created_at);
  const updatedMs = Date.parse(thread.updated_at);
  return {
    id: thread.id,
    title: thread.title,
    pinned: thread.pinned,
    createdAt: Number.isFinite(createdMs) ? createdMs : Date.now(),
    updatedAt: Number.isFinite(updatedMs) ? updatedMs : Date.now(),
    entries: Array.isArray(thread.messages)
      ? thread.messages.map(entryFromServerMessage)
      : [],
  };
}

export function createThread(
  question: string,
  initialEntry: ConversationEntry,
  now: number = Date.now(),
  id?: string,
): ChatThread {
  const threadId = id ?? newClientUuid();
  return {
    id: threadId,
    title: defaultTitleFromQuestion(question),
    pinned: false,
    createdAt: now,
    updatedAt: now,
    entries: [initialEntry],
  };
}

export function renameThread(
  threads: ChatThread[],
  threadId: string,
  newTitle: string,
): ChatThread[] {
  const cleaned = normalizeWhitespace(newTitle);
  if (!cleaned) return threads;
  const capped = cleaned.slice(0, RENAMED_TITLE_MAX_LENGTH);
  return threads.map((t) => (t.id === threadId ? { ...t, title: capped } : t));
}

export function togglePinThread(threads: ChatThread[], threadId: string): ChatThread[] {
  const updated = threads.map((t) =>
    t.id === threadId ? { ...t, pinned: !t.pinned } : t,
  );
  return sortThreads(updated);
}

export function deleteThread(threads: ChatThread[], threadId: string): ChatThread[] {
  return threads.filter((t) => t.id !== threadId);
}

export function appendEntryToThread(
  threads: ChatThread[],
  threadId: string,
  entry: ConversationEntry,
  now: number = Date.now(),
): ChatThread[] {
  const exists = threads.some((t) => t.id === threadId);
  if (!exists) {
    return sortThreads([createThread(entry.question, entry, now, threadId), ...threads]).slice(
      0,
      MAX_THREADS,
    );
  }
  const updated = threads.map((t) =>
    t.id === threadId
      ? {
          ...t,
          updatedAt: now,
          entries: [...t.entries, entry],
        }
      : t,
  );
  return sortThreads(updated).slice(0, MAX_THREADS);
}

export function updateEntryInThread(
  threads: ChatThread[],
  threadId: string,
  entryId: string,
  updater: (entry: ConversationEntry) => ConversationEntry,
): ChatThread[] {
  return threads.map((t) =>
    t.id === threadId
      ? {
          ...t,
          entries: t.entries.map((entry) =>
            entry.id === entryId ? updater(entry) : entry,
          ),
        }
      : t,
  );
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isValidEntry(value: unknown): value is ConversationEntry {
  if (!isRecord(value)) return false;
  if (typeof value.id !== "string" || typeof value.question !== "string") return false;
  if (value.kind !== "rag" && value.kind !== "retrieval") return false;
  return true;
}

function isValidThread(value: unknown): value is ChatThread {
  if (!isRecord(value)) return false;
  if (
    typeof value.id !== "string" ||
    typeof value.title !== "string" ||
    typeof value.pinned !== "boolean" ||
    typeof value.createdAt !== "number" ||
    typeof value.updatedAt !== "number" ||
    !Array.isArray(value.entries)
  ) {
    return false;
  }
  return value.entries.every(isValidEntry);
}

export function loadThreadsFromStorage(username: string): ChatThread[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = window.localStorage.getItem(storageKeyForUser(username));
    if (!raw) return [];
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    const valid = parsed.filter(isValidThread).map((thread) => ({
      ...thread,
      entries: thread.entries.map((entry) =>
        entry.fallbackLoading ? { ...entry, fallbackLoading: false } : entry,
      ),
    }));
    return sortThreads(valid).slice(0, MAX_THREADS);
  } catch {
    return [];
  }
}

export function saveThreadsToStorage(username: string, threads: ChatThread[]): void {
  if (typeof window === "undefined") return;
  try {
    const capped = sortThreads(threads).slice(0, MAX_THREADS);
    window.localStorage.setItem(storageKeyForUser(username), JSON.stringify(capped));
  } catch {
    // Negeer opslagfouten (bijv. quota overschreden of geblokkeerde storage).
  }
}
