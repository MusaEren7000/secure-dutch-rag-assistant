"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";

import { useAuth } from "@/context/AuthContext";
import { apiFetch } from "@/lib/api";
import {
  MAX_THREADS,
  appendEntryToThread,
  createThread,
  deleteThread,
  renameThread,
  serializeEntryPayload,
  sortThreads,
  threadFromServer,
  togglePinThread,
  updateEntryInThread,
  type ChatThread,
  type ConversationEntry,
} from "@/lib/chatHistory";
import type { ServerChatThread } from "@/lib/types";

interface ScopedThreadsState {
  userId: string | null;
  items: ChatThread[];
}

interface SessionHistoryContextValue {
  threads: ChatThread[];
  activeThreadId: string | null;
  activeThread: ChatThread | null;
  selectThread: (threadId: string) => void;
  startNewChat: () => void;
  appendEntryToActiveOrNew: (question: string, entry: ConversationEntry) => string;
  updateEntry: (
    threadId: string,
    entryId: string,
    updater: (entry: ConversationEntry) => ConversationEntry,
  ) => void;
  renameChat: (threadId: string, newTitle: string) => void;
  togglePinChat: (threadId: string) => void;
  deleteChat: (threadId: string) => void;
  refreshThreadTitle: (threadId: string) => void;
}

const SessionHistoryContext = createContext<SessionHistoryContextValue | null>(null);

export function SessionHistoryProvider({ children }: { children: ReactNode }) {
  const { user, csrfToken } = useAuth();
  const currentUserId = user?.id ?? null;

  const [threadsState, setThreadsState] = useState<ScopedThreadsState>({
    userId: null,
    items: [],
  });
  const [activeThreadId, setActiveThreadId] = useState<string | null>(null);

  const csrfTokenRef = useRef<string | null>(csrfToken);
  const userEpochRef = useRef<number>(0);
  const threadsRef = useRef<ChatThread[]>([]);
  const mutationQueuesRef = useRef<Map<string, Promise<void>>>(new Map());
  const manuallyRenamedIdsRef = useRef<Set<string>>(new Set());

  useEffect(() => {
    csrfTokenRef.current = csrfToken;
  }, [csrfToken]);

  useEffect(() => {
    threadsRef.current = threadsState.userId === currentUserId ? threadsState.items : [];
  }, [currentUserId, threadsState]);

  const enqueueThreadMutation = useCallback(
    (threadId: string, expectedEpoch: number, task: () => Promise<void>) => {
      const prev = mutationQueuesRef.current.get(threadId) ?? Promise.resolve();
      const next = prev
        .catch(() => {
          // Zorg dat een eerdere fout de wachtrij voor deze thread nooit blokkeert.
        })
        .then(async () => {
          if (userEpochRef.current !== expectedEpoch) return;
          if (!csrfTokenRef.current) return;
          await task();
        })
        .catch(() => {
          // Houd de interface stabiel; volgende sync vanaf de server herstelt staat.
        });
      mutationQueuesRef.current.set(threadId, next);
      void next.finally(() => {
        if (mutationQueuesRef.current.get(threadId) === next) {
          mutationQueuesRef.current.delete(threadId);
        }
      });
    },
    [],
  );

  // Laad chats server-side uit PostgreSQL (per-user FORCE RLS) bij inloggen/rolwissel.
  useEffect(() => {
    userEpochRef.current += 1;
    const epoch = userEpochRef.current;
    mutationQueuesRef.current.clear();
    manuallyRenamedIdsRef.current.clear();

    if (!currentUserId) {
      threadsRef.current = [];
      setThreadsState({ userId: null, items: [] });
      setActiveThreadId(null);
      return;
    }

    threadsRef.current = [];
    setThreadsState({ userId: currentUserId, items: [] });
    setActiveThreadId(null);

    apiFetch<ServerChatThread[]>("/api/threads")
      .then((serverThreads) => {
        if (userEpochRef.current !== epoch) return;
        const loaded = sortThreads(serverThreads.map(threadFromServer)).slice(0, MAX_THREADS);
        threadsRef.current = loaded;
        setThreadsState({ userId: currentUserId, items: loaded });
      })
      .catch(() => {
        if (userEpochRef.current !== epoch) return;
        threadsRef.current = [];
        setThreadsState({ userId: currentUserId, items: [] });
      });
  }, [currentUserId]);

  const threads = useMemo(
    () => (threadsState.userId === currentUserId ? threadsState.items : []),
    [currentUserId, threadsState],
  );

  const activeThread = useMemo(() => {
    if (!activeThreadId) return null;
    return threads.find((t) => t.id === activeThreadId) ?? null;
  }, [activeThreadId, threads]);

  const selectThread = useCallback(
    (threadId: string) => {
      if (threads.some((t) => t.id === threadId)) {
        setActiveThreadId(threadId);
      }
    },
    [threads],
  );

  const startNewChat = useCallback(() => {
    setActiveThreadId(null);
  }, []);

  const appendEntryToActiveOrNew = useCallback(
    (question: string, entry: ConversationEntry): string => {
      const now = Date.now();
      const epoch = userEpochRef.current;
      const targetExists =
        activeThreadId !== null && threadsRef.current.some((t) => t.id === activeThreadId);

      if (targetExists && activeThreadId) {
        const targetId = activeThreadId;
        setThreadsState((prev) => {
          if (prev.userId !== currentUserId) return prev;
          const nextItems = appendEntryToThread(prev.items, targetId, entry, now);
          threadsRef.current = nextItems;
          return { userId: prev.userId, items: nextItems };
        });

        enqueueThreadMutation(targetId, epoch, async () => {
          const token = csrfTokenRef.current;
          if (!token) return;
          await apiFetch(`/api/threads/${targetId}/messages`, {
            method: "POST",
            csrfToken: token,
            body: {
              id: entry.id,
              kind: entry.kind,
              question: entry.question,
              payload_json: serializeEntryPayload(entry),
            },
          });
        });

        return targetId;
      }

      const newThread = createThread(question, entry, now);
      setActiveThreadId(newThread.id);
      setThreadsState((prev) => {
        if (prev.userId !== currentUserId) return prev;
        const nextItems = sortThreads([newThread, ...prev.items]).slice(0, MAX_THREADS);
        threadsRef.current = nextItems;
        return { userId: prev.userId, items: nextItems };
      });

      enqueueThreadMutation(newThread.id, epoch, async () => {
        const token = csrfTokenRef.current;
        if (!token) return;
        await apiFetch("/api/threads", {
          method: "POST",
          csrfToken: token,
          body: {
            id: newThread.id,
            title: newThread.title,
            pinned: newThread.pinned,
            initial_message: {
              id: entry.id,
              kind: entry.kind,
              question: entry.question,
              payload_json: serializeEntryPayload(entry),
            },
          },
        });
      });

      return newThread.id;
    },
    [activeThreadId, currentUserId, enqueueThreadMutation],
  );

  const updateEntry = useCallback(
    (
      threadId: string,
      entryId: string,
      updater: (entry: ConversationEntry) => ConversationEntry,
    ) => {
      const epoch = userEpochRef.current;
      let persistPayload: Record<string, unknown> | null = null;

      const currentThread = threadsRef.current.find((t) => t.id === threadId);
      const existingEntry = currentThread?.entries.find((e) => e.id === entryId);
      if (existingEntry) {
        const nextEntry = updater(existingEntry);
        const prevSerialized = JSON.stringify(serializeEntryPayload(existingEntry));
        const nextPayload = serializeEntryPayload(nextEntry);
        if (JSON.stringify(nextPayload) !== prevSerialized) {
          persistPayload = nextPayload;
        }
      }

      setThreadsState((prev) => {
        if (prev.userId !== currentUserId) return prev;
        const nextItems = updateEntryInThread(prev.items, threadId, entryId, updater);
        threadsRef.current = nextItems;
        return { userId: prev.userId, items: nextItems };
      });

      if (persistPayload !== null) {
        const bodyPayload = persistPayload;
        enqueueThreadMutation(threadId, epoch, async () => {
          const token = csrfTokenRef.current;
          if (!token) return;
          await apiFetch(`/api/threads/${threadId}/messages/${entryId}`, {
            method: "PATCH",
            csrfToken: token,
            body: { payload_json: bodyPayload },
          });
        });
      }
    },
    [currentUserId, enqueueThreadMutation],
  );

  const renameChat = useCallback(
    (threadId: string, newTitle: string) => {
      const epoch = userEpochRef.current;
      const before = threadsRef.current.find((t) => t.id === threadId);
      const renamedList = renameThread(threadsRef.current, threadId, newTitle);
      const after = renamedList.find((t) => t.id === threadId);
      if (!before || !after || before.title === after.title) return;

      setThreadsState((prev) => {
        if (prev.userId !== currentUserId) return prev;
        const nextItems = renameThread(prev.items, threadId, newTitle);
        threadsRef.current = nextItems;
        return { userId: prev.userId, items: nextItems };
      });

      const finalTitle = after.title;
      manuallyRenamedIdsRef.current.add(threadId);
      enqueueThreadMutation(threadId, epoch, async () => {
        const token = csrfTokenRef.current;
        if (!token) return;
        await apiFetch(`/api/threads/${threadId}`, {
          method: "PATCH",
          csrfToken: token,
          body: { title: finalTitle },
        });
      });
    },
    [currentUserId, enqueueThreadMutation],
  );

  const togglePinChat = useCallback(
    (threadId: string) => {
      const epoch = userEpochRef.current;
      const before = threadsRef.current.find((t) => t.id === threadId);
      if (!before) return;
      const nextPinned = !before.pinned;

      setThreadsState((prev) => {
        if (prev.userId !== currentUserId) return prev;
        const nextItems = togglePinThread(prev.items, threadId);
        threadsRef.current = nextItems;
        return { userId: prev.userId, items: nextItems };
      });

      enqueueThreadMutation(threadId, epoch, async () => {
        const token = csrfTokenRef.current;
        if (!token) return;
        await apiFetch(`/api/threads/${threadId}`, {
          method: "PATCH",
          csrfToken: token,
          body: { pinned: nextPinned },
        });
      });
    },
    [currentUserId, enqueueThreadMutation],
  );

  const deleteChat = useCallback(
    (threadId: string) => {
      const epoch = userEpochRef.current;

      setThreadsState((prev) => {
        if (prev.userId !== currentUserId) return prev;
        const nextItems = deleteThread(prev.items, threadId);
        threadsRef.current = nextItems;
        return { userId: prev.userId, items: nextItems };
      });
      setActiveThreadId((prevId) => (prevId === threadId ? null : prevId));

      enqueueThreadMutation(threadId, epoch, async () => {
        const token = csrfTokenRef.current;
        if (!token) return;
        await apiFetch(`/api/threads/${threadId}`, {
          method: "DELETE",
          csrfToken: token,
        });
      });
    },
    [currentUserId, enqueueThreadMutation],
  );

  const refreshThreadTitle = useCallback(
    (threadId: string) => {
      const epoch = userEpochRef.current;
      if (manuallyRenamedIdsRef.current.has(threadId)) return;

      enqueueThreadMutation(threadId, epoch, async () => {
        if (manuallyRenamedIdsRef.current.has(threadId)) return;
        const token = csrfTokenRef.current;
        if (!token) return;
        const updated = await apiFetch<ServerChatThread>(
          `/api/threads/${threadId}/generate-title`,
          {
            method: "POST",
            csrfToken: token,
          },
        );
        if (userEpochRef.current !== epoch) return;
        if (manuallyRenamedIdsRef.current.has(threadId)) return;
        setThreadsState((prev) => {
          if (prev.userId !== currentUserId) return prev;
          const nextItems = prev.items.map((t) =>
            t.id === threadId ? { ...t, title: updated.title } : t,
          );
          threadsRef.current = nextItems;
          return { userId: prev.userId, items: nextItems };
        });
      });
    },
    [currentUserId, enqueueThreadMutation],
  );

  return (
    <SessionHistoryContext.Provider
      value={{
        threads,
        activeThreadId,
        activeThread,
        selectThread,
        startNewChat,
        appendEntryToActiveOrNew,
        updateEntry,
        renameChat,
        togglePinChat,
        deleteChat,
        refreshThreadTitle,
      }}
    >
      {children}
    </SessionHistoryContext.Provider>
  );
}

export function useSessionHistory(): SessionHistoryContextValue {
  const ctx = useContext(SessionHistoryContext);
  if (!ctx) {
    throw new Error("useSessionHistory moet binnen SessionHistoryProvider worden gebruikt.");
  }
  return ctx;
}
