import type { ChatThread } from "@/lib/chatHistory";
import type { DocumentSummary } from "@/lib/types";

export interface ThreadSearchMatch {
  thread: ChatThread;
  snippet: string | null;
}

const SNIPPET_MAX_LEN = 96;

export function tokenizeQuery(query: string): string[] {
  return query
    .toLowerCase()
    .trim()
    .split(/\s+/)
    .filter((token) => token.length > 0);
}

function compactText(value: string): string {
  return value.replace(/\[\d+\]/g, "").replace(/\s+/g, " ").trim();
}

function clipAroundToken(raw: string, token: string): string {
  const clean = compactText(raw);
  if (clean.length <= SNIPPET_MAX_LEN) return clean;
  const idx = token ? clean.toLowerCase().indexOf(token) : -1;
  if (idx === -1 || idx < 30) {
    return `${clean.slice(0, SNIPPET_MAX_LEN - 1).trimEnd()}…`;
  }
  const start = Math.max(0, idx - 28);
  const end = Math.min(clean.length, start + SNIPPET_MAX_LEN);
  const prefix = start > 0 ? "…" : "";
  const suffix = end < clean.length ? "…" : "";
  return `${prefix}${clean.slice(start, end).trim()}${suffix}`;
}

export function searchThreads(
  threads: ChatThread[],
  query: string,
  limit = 8,
): ThreadSearchMatch[] {
  const tokens = tokenizeQuery(query);
  if (tokens.length === 0) {
    return threads.slice(0, limit).map((thread) => {
      const lastEntry = thread.entries[thread.entries.length - 1];
      return {
        thread,
        snippet: lastEntry ? clipAroundToken(lastEntry.question, "") : null,
      };
    });
  }

  const scored: { match: ThreadSearchMatch; titleHit: boolean }[] = [];

  for (const thread of threads) {
    const titleLower = thread.title.toLowerCase();
    const entryTexts = thread.entries.flatMap((entry) => {
      const list: { raw: string; lower: string }[] = [
        { raw: entry.question, lower: entry.question.toLowerCase() },
      ];
      if (entry.chatResponse?.answer_markdown) {
        const answer = entry.chatResponse.answer_markdown;
        list.push({ raw: answer, lower: answer.toLowerCase() });
      }
      return list;
    });

    const combinedLower = [titleLower, ...entryTexts.map((t) => t.lower)].join(" ");
    const allMatch = tokens.every((tok) => combinedLower.includes(tok));
    if (!allMatch) continue;

    const titleHit = tokens.every((tok) => titleLower.includes(tok));
    let snippet: string | null = null;
    const snippetSource = entryTexts.find((item) =>
      tokens.some((tok) => item.lower.includes(tok)),
    );
    if (snippetSource) {
      const firstTok = tokens.find((tok) => snippetSource.lower.includes(tok)) ?? "";
      snippet = clipAroundToken(snippetSource.raw, firstTok);
    } else if (thread.entries.length > 0) {
      snippet = clipAroundToken(thread.entries[thread.entries.length - 1].question, "");
    }

    scored.push({ match: { thread, snippet }, titleHit });
  }

  scored.sort((a, b) => {
    if (a.titleHit !== b.titleHit) return a.titleHit ? -1 : 1;
    if (a.match.thread.pinned !== b.match.thread.pinned) {
      return a.match.thread.pinned ? -1 : 1;
    }
    return b.match.thread.updatedAt - a.match.thread.updatedAt;
  });

  return scored.slice(0, limit).map((s) => s.match);
}

export function searchDocuments(
  docs: DocumentSummary[],
  query: string,
  categoryLabels: Record<string, string>,
  limit = 8,
): DocumentSummary[] {
  const tokens = tokenizeQuery(query);
  const byDateDesc = (a: DocumentSummary, b: DocumentSummary) =>
    b.document_date.localeCompare(a.document_date) || a.title.localeCompare(b.title);

  if (tokens.length === 0) {
    return [...docs].sort(byDateDesc).slice(0, limit);
  }

  const scored: { doc: DocumentSummary; titleHit: boolean }[] = [];

  for (const doc of docs) {
    const titleLower = doc.title.toLowerCase();
    const labelLower = (categoryLabels[doc.category] ?? "").toLowerCase();
    const haystack = [
      titleLower,
      doc.filename.toLowerCase(),
      doc.category.toLowerCase(),
      labelLower,
      doc.document_date.toLowerCase(),
    ].join(" ");

    if (!tokens.every((tok) => haystack.includes(tok))) continue;
    const titleHit = tokens.every((tok) => titleLower.includes(tok));
    scored.push({ doc, titleHit });
  }

  scored.sort((a, b) => {
    if (a.titleHit !== b.titleHit) return a.titleHit ? -1 : 1;
    return byDateDesc(a.doc, b.doc);
  });

  return scored.slice(0, limit).map((s) => s.doc);
}
