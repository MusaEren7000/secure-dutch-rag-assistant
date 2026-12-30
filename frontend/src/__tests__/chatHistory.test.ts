import { describe, expect, it } from "vitest";

import {
  RENAMED_TITLE_MAX_LENGTH,
  createThread,
  deleteThread,
  newClientUuid,
  renameThread,
  serializeEntryPayload,
  sortThreads,
  storageKeyForUser,
  threadFromServer,
  togglePinThread,
  type ChatThread,
  type ConversationEntry,
} from "@/lib/chatHistory";

function makeEntry(question: string, id = "e1"): ConversationEntry {
  return { id, kind: "retrieval", question };
}

describe("chatHistory helpers", () => {
  it("isolates storage keys per username", () => {
    expect(storageKeyForUser("intern")).toBe("vdb_chats_v1_intern");
    expect(storageKeyForUser("partner")).toBe("vdb_chats_v1_partner");
    expect(storageKeyForUser("intern")).not.toBe(storageKeyForUser("partner"));
  });

  it("creates a thread with a trimmed, capped default title", () => {
    const longQuestion =
      "  Wat is de exacte reiskostenvergoeding per kilometer in 2026 voor medewerkers in Utrecht en Amsterdam?  ";
    const thread = createThread(longQuestion, makeEntry(longQuestion), 1000, "t1");

    expect(thread.id).toBe("t1");
    expect(thread.pinned).toBe(false);
    expect(thread.createdAt).toBe(1000);
    expect(thread.updatedAt).toBe(1000);
    expect(thread.entries).toHaveLength(1);
    expect(thread.title.length).toBeLessThanOrEqual(60);
    expect(thread.title.endsWith("…")).toBe(true);
  });

  it("sorts pinned threads above unpinned threads and by updatedAt descending", () => {
    const threads: ChatThread[] = [
      {
        id: "old-unpinned",
        title: "Oud",
        pinned: false,
        createdAt: 100,
        updatedAt: 100,
        entries: [],
      },
      {
        id: "new-unpinned",
        title: "Nieuw",
        pinned: false,
        createdAt: 300,
        updatedAt: 300,
        entries: [],
      },
      {
        id: "old-pinned",
        title: "Vastgezet oud",
        pinned: true,
        createdAt: 50,
        updatedAt: 50,
        entries: [],
      },
      {
        id: "new-pinned",
        title: "Vastgezet nieuw",
        pinned: true,
        createdAt: 200,
        updatedAt: 200,
        entries: [],
      },
    ];

    expect(sortThreads(threads).map((t) => t.id)).toEqual([
      "new-pinned",
      "old-pinned",
      "new-unpinned",
      "old-unpinned",
    ]);
  });

  it("renames a thread, trims whitespace, ignores blank input, and caps at 80 chars", () => {
    const base = [createThread("Reiskosten 2026", makeEntry("Reiskosten 2026"), 100, "t1")];

    // Blank / whitespace-only rename is ignored
    expect(renameThread(base, "t1", "    ")[0].title).toBe("Reiskosten 2026");

    // Normal rename trims & collapses spaces
    const renamed = renameThread(base, "t1", "  Reiskosten   2026 controle  ");
    expect(renamed[0].title).toBe("Reiskosten 2026 controle");

    // Very long rename is capped at 80 characters
    const veryLong = "A".repeat(120);
    const capped = renameThread(base, "t1", veryLong);
    expect(capped[0].title).toHaveLength(RENAMED_TITLE_MAX_LENGTH);
  });

  it("toggles pin state and re-sorts threads", () => {
    const older = createThread("Eerste", makeEntry("Eerste"), 100, "t1");
    const newer = createThread("Tweede", makeEntry("Tweede"), 200, "t2");

    const pinned = togglePinThread([newer, older], "t1");
    expect(pinned.map((t) => t.id)).toEqual(["t1", "t2"]);
    expect(pinned[0].pinned).toBe(true);

    const unpinned = togglePinThread(pinned, "t1");
    expect(unpinned.map((t) => t.id)).toEqual(["t2", "t1"]);
    expect(unpinned[1].pinned).toBe(false);
  });

  it("deletes only the targeted thread", () => {
    const t1 = createThread("Een", makeEntry("Een"), 100, "t1");
    const t2 = createThread("Twee", makeEntry("Twee"), 200, "t2");

    const remaining = deleteThread([t1, t2], "t1");
    expect(remaining.map((t) => t.id)).toEqual(["t2"]);
  });

  it("generates valid RFC-4122 UUIDs via newClientUuid", () => {
    const id = newClientUuid();
    expect(id).toMatch(
      /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i,
    );
  });

  it("serializes only persistent entry fields and drops ephemeral loading flags", () => {
    const payload = serializeEntryPayload({
      id: "m1",
      kind: "rag",
      question: "Test?",
      progressStep: "Bezig…",
      fallbackLoading: true,
      feedbackRating: "helpful",
      feedbackReason: null,
      error: "Tijdelijke fout",
      errorStatus: 503,
    });

    expect(payload).toEqual({
      feedbackRating: "helpful",
      feedbackReason: null,
      error: "Tijdelijke fout",
      errorStatus: 503,
    });
    expect("progressStep" in payload).toBe(false);
    expect("fallbackLoading" in payload).toBe(false);
  });

  it("maps server thread records to frontend ChatThread objects", () => {
    const mapped = threadFromServer({
      id: "11111111-1111-4111-8111-111111111111",
      title: "Server chat",
      pinned: true,
      created_at: "2026-12-30T00:00:00Z",
      updated_at: "2026-12-30T00:05:00Z",
      messages: [
        {
          id: "22222222-2222-4222-8222-222222222222",
          thread_id: "11111111-1111-4111-8111-111111111111",
          kind: "retrieval",
          question: "Reiskosten 2026?",
          payload_json: { feedbackRating: "incorrect", feedbackReason: "verouderd" },
          created_at: "2026-12-30T00:00:00Z",
        },
      ],
    });

    expect(mapped.id).toBe("11111111-1111-4111-8111-111111111111");
    expect(mapped.pinned).toBe(true);
    expect(mapped.updatedAt).toBe(Date.parse("2026-12-30T00:05:00Z"));
    expect(mapped.entries).toHaveLength(1);
    expect(mapped.entries[0].feedbackRating).toBe("incorrect");
    expect(mapped.entries[0].feedbackReason).toBe("verouderd");
  });
});
