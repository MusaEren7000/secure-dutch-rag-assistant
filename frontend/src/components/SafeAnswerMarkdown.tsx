"use client";

import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";

import type { CitationItem } from "@/lib/types";

interface SafeAnswerMarkdownProps {
  markdown: string;
  citations: CitationItem[];
  onCitationClick: (citationIndex: number) => void;
  animate?: boolean;
  onRevealComplete?: () => void;
}

/**
 * Splits Markdown in atomaire weergave-tokens zodat een vloeiende typewriter-weergave
 * nooit halve **vet**-markeringen, `code` of [1]-citaties toont.
 */
const REVEAL_TOKEN_RE = /(\*\*[^*]+\*\*|`[^`]+`|\[\d+\]|\r?\n|[^\s]+(?:\s+)?)/g;

export function tokenizeForReveal(markdown: string): string[] {
  const out: string[] = [];
  let lastIndex = 0;
  for (const match of markdown.matchAll(REVEAL_TOKEN_RE)) {
    const start = match.index ?? 0;
    if (start > lastIndex) {
      out.push(markdown.slice(lastIndex, start));
    }
    out.push(match[0]);
    lastIndex = start + match[0].length;
  }
  if (lastIndex < markdown.length) {
    out.push(markdown.slice(lastIndex));
  }
  return out;
}

/**
 * Veilige Markdown-renderer zonder dangerouslySetInnerHTML, zonder <img> en zonder externe links.
 * Ruwe HTML (<script>, <img>, <iframe>) wordt door React altijd als platte tekst weergegeven.
 */
function stripUnsafeSyntax(input: string): string {
  let cleaned = input.replace(/!\[([^\]]*)\]\([^)]*\)/g, "[afbeelding geblokkeerd]");
  cleaned = cleaned.replace(/!\[([^\]]*)\]\[[^\]]*\]/g, "[afbeelding geblokkeerd]");
  cleaned = cleaned.replace(/\[([^\]]+)\]\(([^)]+)\)/g, "$1");
  return cleaned;
}

const INLINE_TOKEN_RE = /(\*\*[^*]+\*\*|`[^`]+`|\[\d+\])/g;

function renderInline(
  text: string,
  validIndexes: Set<number>,
  onCitationClick: (citationIndex: number) => void,
  keyPrefix: string,
): ReactNode[] {
  const parts = text.split(INLINE_TOKEN_RE);
  return parts.map((part, idx) => {
    const key = `${keyPrefix}-${idx}`;
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return (
        <strong key={key} className="font-semibold text-slate-950 dark:text-white">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith("`") && part.endsWith("`") && part.length > 2) {
      return (
        <code
          key={key}
          className="rounded bg-slate-100 px-1.5 py-0.5 font-mono text-[0.88em] text-navy-800 dark:bg-white/[0.08] dark:text-neutral-200"
        >
          {part.slice(1, -1)}
        </code>
      );
    }
    const citMatch = part.match(/^\[(\d+)\]$/);
    if (citMatch) {
      const citIndex = Number.parseInt(citMatch[1], 10);
      if (validIndexes.has(citIndex)) {
        return (
          <button
            key={key}
            type="button"
            onClick={() => onCitationClick(citIndex)}
            aria-label={`Open bronpassage ${citIndex}`}
            className="mx-0.5 inline-flex items-center rounded border border-navy-200 bg-navy-50 px-1.5 py-px align-baseline font-mono text-[11px] font-medium text-navy-800 transition-colors hover:border-navy-300 hover:bg-navy-100 dark:border-white/15 dark:bg-white/[0.08] dark:text-neutral-200 dark:hover:bg-white/[0.15]"
          >
            [{citIndex}]
          </button>
        );
      }
    }
    return <span key={key}>{part}</span>;
  });
}

export function SafeAnswerMarkdown({
  markdown,
  citations,
  onCitationClick,
  animate = false,
  onRevealComplete,
}: SafeAnswerMarkdownProps) {
  const safeText = useMemo(() => stripUnsafeSyntax(markdown), [markdown]);
  const tokens = useMemo(() => tokenizeForReveal(safeText), [safeText]);

  const onCompleteRef = useRef(onRevealComplete);
  const completedForRef = useRef<string | null>(null);
  useEffect(() => {
    onCompleteRef.current = onRevealComplete;
  }, [onRevealComplete]);

  const [visibleCount, setVisibleCount] = useState<number>(() =>
    animate ? 1 : tokens.length,
  );

  useEffect(() => {
    if (!animate || tokens.length === 0) {
      setVisibleCount(tokens.length);
      return;
    }

    const reducedMotion =
      typeof window !== "undefined" &&
      typeof window.matchMedia === "function" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    if (reducedMotion) {
      setVisibleCount(tokens.length);
      if (completedForRef.current !== safeText) {
        completedForRef.current = safeText;
        onCompleteRef.current?.();
      }
      return;
    }

    completedForRef.current = null;
    // Doelduur: vloeiend (~0,75s voor korte antwoorden, max ~1,8s voor lange antwoorden).
    const targetDurationMs = Math.min(1800, Math.max(700, tokens.length * 22));
    const startTime = performance.now();
    let rafId = 0;

    setVisibleCount(1);

    const step = (now: number) => {
      const elapsed = now - startTime;
      const progress = Math.min(1, elapsed / targetDurationMs);
      const nextCount = Math.max(1, Math.ceil(progress * tokens.length));
      setVisibleCount(nextCount);
      if (progress < 1) {
        rafId = window.requestAnimationFrame(step);
      } else if (completedForRef.current !== safeText) {
        completedForRef.current = safeText;
        onCompleteRef.current?.();
      }
    };

    rafId = window.requestAnimationFrame(step);
    return () => {
      if (rafId) window.cancelAnimationFrame(rafId);
    };
  }, [animate, safeText, tokens.length]);

  const isRevealing = animate && visibleCount < tokens.length;
  const displayedText = isRevealing ? tokens.slice(0, visibleCount).join("") : safeText;

  function handleSkipReveal() {
    if (!isRevealing) return;
    setVisibleCount(tokens.length);
    if (completedForRef.current !== safeText) {
      completedForRef.current = safeText;
      onCompleteRef.current?.();
    }
  }

  const validIndexes = new Set(citations.map((c) => c.citation_index));
  const lines = displayedText.split(/\r?\n/);

  const blocks: ReactNode[] = [];
  let listItems: string[] = [];
  let listType: "ul" | "ol" | null = null;
  let paragraphLines: string[] = [];

  function flushParagraph(blockIdx: number) {
    if (paragraphLines.length === 0) return;
    const joined = paragraphLines.join(" ").trim();
    if (joined) {
      blocks.push(
        <p key={`p-${blockIdx}`} className="leading-7 text-slate-800 dark:text-neutral-200">
          {renderInline(joined, validIndexes, onCitationClick, `p-${blockIdx}`)}
        </p>,
      );
    }
    paragraphLines = [];
  }

  function flushList(blockIdx: number) {
    if (listItems.length === 0 || !listType) return;
    const items = listItems.map((item, idx) => (
      <li
        key={`li-${blockIdx}-${idx}`}
        className="leading-7 text-slate-800 dark:text-neutral-200"
      >
        {renderInline(item, validIndexes, onCitationClick, `li-${blockIdx}-${idx}`)}
      </li>
    ));
    if (listType === "ul") {
      blocks.push(
        <ul key={`ul-${blockIdx}`} className="list-disc space-y-1.5 pl-5 marker:text-navy-600/60">
          {items}
        </ul>,
      );
    } else {
      blocks.push(
        <ol
          key={`ol-${blockIdx}`}
          className="list-decimal space-y-1.5 pl-5 marker:text-navy-600/60"
        >
          {items}
        </ol>,
      );
    }
    listItems = [];
    listType = null;
  }

  lines.forEach((rawLine, idx) => {
    const trimmed = rawLine.trim();
    if (!trimmed) {
      flushParagraph(idx);
      flushList(idx);
      return;
    }

    const headingMatch = trimmed.match(/^#{1,3}\s+(.+)$/);
    if (headingMatch) {
      flushParagraph(idx);
      flushList(idx);
      blocks.push(
        <h3
          key={`h-${idx}`}
          className="pt-2 text-sm font-semibold tracking-tight text-slate-950 dark:text-white"
        >
          {renderInline(headingMatch[1], validIndexes, onCitationClick, `h-${idx}`)}
        </h3>,
      );
      return;
    }

    const quoteMatch = trimmed.match(/^>\s+(.+)$/);
    if (quoteMatch) {
      flushParagraph(idx);
      flushList(idx);
      blocks.push(
        <blockquote
          key={`q-${idx}`}
          className="border-l-2 border-navy-200 pl-3.5 text-slate-600 dark:border-white/20 dark:text-neutral-300"
        >
          {renderInline(quoteMatch[1], validIndexes, onCitationClick, `q-${idx}`)}
        </blockquote>,
      );
      return;
    }

    const ulMatch = trimmed.match(/^[-*]\s+(.+)$/);
    if (ulMatch) {
      flushParagraph(idx);
      if (listType && listType !== "ul") flushList(idx);
      listType = "ul";
      listItems.push(ulMatch[1]);
      return;
    }

    const olMatch = trimmed.match(/^\d+\.\s+(.+)$/);
    if (olMatch) {
      flushParagraph(idx);
      if (listType && listType !== "ol") flushList(idx);
      listType = "ol";
      listItems.push(olMatch[1]);
      return;
    }

    flushList(idx);
    paragraphLines.push(trimmed);
  });

  flushParagraph(lines.length);
  flushList(lines.length);

  return (
    <div
      onClick={isRevealing ? handleSkipReveal : undefined}
      title={isRevealing ? "Klik om direct volledig te tonen" : undefined}
      className={`space-y-3 text-[15px] ${isRevealing ? "cursor-pointer" : ""}`}
    >
      {blocks}
      {isRevealing && (
        <span
          aria-hidden="true"
          className="inline-block h-3.5 w-1.5 animate-pulse rounded-[1px] bg-navy-700/80 align-middle dark:bg-neutral-300"
        />
      )}
    </div>
  );
}
