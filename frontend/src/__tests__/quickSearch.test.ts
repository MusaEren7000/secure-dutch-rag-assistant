import { describe, expect, it } from "vitest";

import type { ChatThread } from "@/lib/chatHistory";
import { searchDocuments, searchThreads } from "@/lib/quickSearch";
import type { DocumentSummary } from "@/lib/types";

const THREADS: ChatThread[] = [
  {
    id: "t-old",
    title: "Oud gesprek",
    pinned: false,
    createdAt: 100,
    updatedAt: 100,
    entries: [
      {
        id: "e1",
        kind: "rag",
        question: "Wat zegt het beleid over thuiswerken?",
        chatResponse: {
          status: "answered",
          answer_markdown:
            "De thuiswerkvergoeding bedraagt in 2026 € 2,45 per dag volgens het HR-handboek [1].",
          citations: [],
          security_profile: "hardened",
          provider: "gemini",
          chat_model: "gemini-3.5-flash-lite",
          embedding_model_id: "gemini:gemini-embedding-2:768",
          search_mode: "hybrid",
          latency_ms: 100,
          input_tokens: 10,
          output_tokens: 10,
          thinking_tokens: 0,
          estimated_cost_usd: "0",
          paid_equivalent_cost_usd: "0",
          injection_alerts: [],
          citation_validation_failed: false,
          unsafe_output_blocked: false,
        },
      },
    ],
  },
  {
    id: "t-pin",
    title: "BTW-suppletie controle",
    pinned: true,
    createdAt: 200,
    updatedAt: 200,
    entries: [
      {
        id: "e2",
        kind: "retrieval",
        question: "Vanaf welke grens is BTW-suppletie verplicht?",
      },
    ],
  },
  {
    id: "t-new",
    title: "Reiskosten 2026",
    pinned: false,
    createdAt: 300,
    updatedAt: 300,
    entries: [
      {
        id: "e3",
        kind: "retrieval",
        question: "Wat is de kilometervergoeding in 2026?",
      },
    ],
  },
];

const DOCS: DocumentSummary[] = [
  {
    id: "d1",
    title: "Reiskosten- en Thuiswerkregeling 2026",
    filename: "hr_reiskosten_2026.pdf",
    file_type: "pdf",
    category: "hr",
    document_date: "2026-01-12",
    access_level: 1,
    is_demo: true,
    status_note: null,
    chunk_count: 4,
  },
  {
    id: "d2",
    title: "Klantdossier Bakkerij De Korenbloem",
    filename: "bakkerij_korenbloem_2025.docx",
    file_type: "docx",
    category: "klantdossier",
    document_date: "2025-11-04",
    access_level: 2,
    is_demo: true,
    status_note: null,
    chunk_count: 3,
  },
  {
    id: "d3",
    title: "Reiskostenregeling 2024",
    filename: "hr_reiskosten_2024.pdf",
    file_type: "pdf",
    category: "hr",
    document_date: "2024-02-01",
    access_level: 1,
    is_demo: true,
    status_note: "VEROUDERD",
    chunk_count: 2,
  },
];

describe("quickSearch helpers", () => {
  it("returns capped recent threads and newest documents for an empty query", () => {
    const tMatches = searchThreads(THREADS, "   ", 2);
    expect(tMatches.map((m) => m.thread.id)).toEqual(["t-old", "t-pin"]);
    expect(tMatches[0].snippet).toContain("thuiswerken");

    const dMatches = searchDocuments(DOCS, "", { hr: "HR" }, 2);
    expect(dMatches.map((d) => d.id)).toEqual(["d1", "d2"]);
  });

  it("matches multi-word queries across thread titles and nested answer text with snippets", () => {
    const byAnswer = searchThreads(THREADS, "2,45 thuiswerkvergoeding");
    expect(byAnswer).toHaveLength(1);
    expect(byAnswer[0].thread.id).toBe("t-old");
    expect(byAnswer[0].snippet).toContain("2,45");

    const byTitle = searchThreads(THREADS, "btw suppletie");
    expect(byTitle).toHaveLength(1);
    expect(byTitle[0].thread.id).toBe("t-pin");
  });

  it("matches documents by title, filename, date, and Dutch category label", () => {
    const byLabel = searchDocuments(DOCS, "klantdossiers korenbloem", {
      klantdossier: "Klantdossiers",
    });
    expect(byLabel.map((d) => d.id)).toEqual(["d2"]);

    const byYear = searchDocuments(DOCS, "reiskosten 2026", { hr: "HR" });
    expect(byYear.map((d) => d.id)).toEqual(["d1"]);
  });
});
