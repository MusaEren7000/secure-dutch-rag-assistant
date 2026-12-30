/**
 * Hulpfuncties om ruwe PDF-/Markdown-extracties leesbaar te maken voor klanten
 * zonder PDF-watermerken, dubbele kopregels, ruwe ##-tekens of afgebroken eurotekens.
 */

export interface PassageFormatOptions {
  docTitle?: string;
  statusNote?: string | null;
}

const DUTCH_STOPWORDS = new Set([
  "de",
  "het",
  "een",
  "van",
  "en",
  "in",
  "op",
  "te",
  "is",
  "wat",
  "hoe",
  "wie",
  "waar",
  "wanneer",
  "welke",
  "voor",
  "met",
  "aan",
  "bij",
  "om",
  "tot",
  "uit",
  "over",
  "onder",
  "naar",
  "als",
  "dan",
  "ook",
  "niet",
  "geen",
  "wel",
  "zijn",
  "was",
  "worden",
  "wordt",
  "kan",
  "mag",
  "moet",
  "dat",
  "die",
  "dit",
  "deze",
  "per",
  "mijn",
  "ons",
  "onze",
  "actuele",
  "actueel",
  "huidige",
  "nieuw",
  "nieuwe",
  "vanaf",
]);

/** Herkent verouderde of voorlopige documentstatussen. */
export function isOutdatedStatus(statusNote?: string | null): boolean {
  if (!statusNote) return false;
  const lower = statusNote.toLowerCase();
  return (
    lower.includes("verouder") ||
    lower.includes("voorlopig") ||
    lower.includes("ingetrokken")
  );
}

function isBoilerplateLine(line: string): boolean {
  const trimmed = line.trim();
  if (!trimmed) return false;
  if (/^>?\s*\*?\*?DEMO DATA\s*[—–-]/i.test(trimmed)) return true;
  if (/^Van der Berg & De Vries Accountants B\.V\.\)?\s*[—–-]/i.test(trimmed)) return true;
  if (/^Geen echte bedrijven,\s*personen/i.test(trimmed)) return true;
  if (/^Documentdatum:\s*\d{4}-\d{2}-\d{2}\s*\|/i.test(trimmed)) return true;
  if (/^Datum:\s*\d{4}-\d{2}-\d{2}\s*\|/i.test(trimmed)) return true;
  if (/^-\s*\*\*(Documentdatum|Categorie|Toegang|Status):\*\*/i.test(trimmed)) return true;
  if (/^Pagina\s+\d+$/i.test(trimmed)) return true;
  if (/^(actuele\s+)?regeling\s+per\s+[^.;]+;\s*vervangt\s+/i.test(trimmed)) return true;
  if (/^(actuele\s+)?werkinstructie\s+per\s+[^.;]+;\s*vervangt\s+/i.test(trimmed)) return true;
  if (/^verouderde\s+(regeling|instructie|salarisschalen)\s+\d{4}\.?$/i.test(trimmed)) return true;
  return false;
}

function stripInlineDemoPrefix(text: string): string {
  let cleaned = text.replace(
    /DEMO DATA\s*[—–-]\s*VOLLEDIG FICTIEF ACCOUNTANTSKANTOOR\s*\([^)]*\)\s*[—–-]\s*Geen echte bedrijven,\s*personen,\s*BSN's\s*of\s*IBAN's\.?/gi,
    "",
  );
  cleaned = cleaned.replace(
    /DEMO DATA\s*[—–-]\s*[^\n—–-]+\s*[—–-]\s*Pagina\s+\d+/gi,
    "",
  );
  return cleaned;
}

function stripLeadingRepeatedMeta(
  blocks: string[],
  opts?: PassageFormatOptions,
): string[] {
  const result = [...blocks];
  const titleNorm = opts?.docTitle?.trim().toLowerCase() ?? "";
  const statusNorm = opts?.statusNote?.trim().toLowerCase() ?? "";

  // Verwijder maximaal 3 voorloopblokken die exact (of als afgebroken staart) de titel/status herhalen
  for (let i = 0; i < 3 && result.length > 0; i += 1) {
    let head = result[0].trim();
    const headLower = head.toLowerCase();

    if (titleNorm && headLower === titleNorm) {
      result.shift();
      continue;
    }
    if (titleNorm && headLower.startsWith(titleNorm)) {
      head = head.slice(opts?.docTitle?.trim().length ?? 0).trim();
      if (!head) {
        result.shift();
        continue;
      }
      result[0] = head;
    }
    const updatedLower = result[0].trim().toLowerCase();
    if (
      statusNorm &&
      (updatedLower === statusNorm ||
        (updatedLower.length >= 16 && statusNorm.includes(updatedLower)))
    ) {
      result.shift();
      continue;
    }
    if (
      statusNorm &&
      updatedLower.startsWith("status:") &&
      statusNorm.includes(updatedLower.slice(7).trim())
    ) {
      result.shift();
      continue;
    }
    if (isBoilerplateLine(result[0])) {
      result.shift();
      continue;
    }
    break;
  }

  // Als het eerste overgebleven blok begint met een herhaalde titel of afgebroken statustaart, strip die inline
  if (result.length > 0) {
    let first = result[0].trim();
    if (titleNorm && first.toLowerCase().startsWith(titleNorm)) {
      first = first.slice(opts?.docTitle?.trim().length ?? 0).trim();
    }
    if (statusNorm) {
      const words = statusNorm.split(/\s+/).filter(Boolean);
      for (let start = 0; start < Math.min(3, words.length); start += 1) {
        const tail = words.slice(start).join(" ");
        if (tail.length >= 15 && first.toLowerCase().startsWith(tail)) {
          first = first.slice(tail.length).trim();
          break;
        }
      }
    }
    result[0] = first.replace(/^[:;|—–-]+\s*/, "").trim();
    if (!result[0]) result.shift();
  }

  return result;
}

/**
 * Maakt een brontekst schoon en voegt zachte PDF-regelafbrekingen samen tot
 * vloeiende alinea's, terwijl koppen, lijsten en tabellen behouden blijven.
 */
export function formatPassageForReading(
  raw: string,
  opts?: PassageFormatOptions,
): string {
  if (!raw) return "";
  let normalized = raw.replace(/\r\n/g, "\n").replace(/\u00a0/g, " ");
  normalized = stripInlineDemoPrefix(normalized);
  normalized = normalized.replace(/€\s*\n\s*/g, "€ ");

  const rawLines = normalized.split("\n");
  const blocks: string[] = [];
  let paragraphBuf: string[] = [];

  const flushParagraph = () => {
    if (paragraphBuf.length === 0) return;
    const joined = paragraphBuf
      .join(" ")
      .replace(/\s{2,}/g, " ")
      .trim();
    if (joined) blocks.push(joined);
    paragraphBuf = [];
  };

  for (const rawLine of rawLines) {
    const trimmed = rawLine.trim();
    if (!trimmed) {
      flushParagraph();
      continue;
    }
    if (isBoilerplateLine(trimmed)) {
      flushParagraph();
      continue;
    }
    const isStructured =
      /^#{1,4}\s+/.test(trimmed) ||
      /^[-*•]\s+/.test(trimmed) ||
      /^\d+[.)]\s+/.test(trimmed) ||
      /^\|.*\|$/.test(trimmed);

    if (isStructured) {
      flushParagraph();
      blocks.push(trimmed.replace(/^#{1,4}\s+/, ""));
      continue;
    }

    paragraphBuf.push(trimmed);
  }
  flushParagraph();

  const cleanedBlocks = stripLeadingRepeatedMeta(blocks, opts);
  return cleanedBlocks.join("\n\n").trim();
}

function stripMarkdownSyntax(text: string): string {
  return text
    .replace(/^#{1,4}\s+/gm, "")
    .replace(/^>\s*/gm, "")
    .replace(/\*\*([^*]+)\*\*/g, "$1")
    .replace(/`([^`]+)`/g, "$1")
    .replace(/\|/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

function stripLeadingSectionLabel(text: string): string {
  // Verwijder kale genummerde sectiekop aan het begin (bijv. "1. Reiskostenvergoeding per 1 januari 2026 ")
  return text
    .replace(/^\d+\.\s+[A-ZÀ-Ÿ][^€]{3,65}?(?=(?:Deze |Per |Van |Bij |De |Het |Een |In |Voor |LET OP))/i, "")
    .trim();
}

/**
 * Geeft een schone 2-regelige preview zonder PDF-watermerk, herhaalde titel of ruwe Markdown.
 * Indien een zoekvraag is meegegeven, wordt het fragment gecentreerd rond een inhoudelijke
 * match (met voorkeur voor concrete bedragen/feiten zoals € 0,23).
 */
export function cleanPassagePreview(
  raw: string,
  query?: string,
  maxLen = 210,
  opts?: PassageFormatOptions,
): string {
  const readable = formatPassageForReading(raw, opts);
  const flat = stripLeadingSectionLabel(stripMarkdownSyntax(readable));
  if (!flat) return "";

  if (query && query.trim()) {
    const terms = query
      .toLowerCase()
      .split(/[^a-z0-9à-ÿ]+/i)
      .filter((t) => t.length >= 3 && !DUTCH_STOPWORDS.has(t));

    // Zoek eerst een concrete €-waarde in de tekst als de query naar bedragen/vergoedingen vraagt
    const lowerFlat = flat.toLowerCase();
    let bestIdx = -1;
    const euroMatch = /€\s*\d+[.,]?\d*/.exec(flat);
    const wantsAmount = terms.some(
      (t) =>
        t.includes("vergoeding") ||
        t.includes("grens") ||
        t.includes("kost") ||
        t.includes("bedrag") ||
        t.includes("tarief") ||
        t.includes("salaris") ||
        t.includes("bod"),
    );

    if (wantsAmount && euroMatch && euroMatch.index > 0) {
      bestIdx = euroMatch.index;
    } else {
      for (const term of terms) {
        const idx = lowerFlat.indexOf(term);
        if (idx !== -1 && (bestIdx === -1 || idx < bestIdx)) {
          bestIdx = idx;
        }
      }
    }

    if (bestIdx > 70) {
      const start = Math.max(0, flat.lastIndexOf(" ", Math.max(0, bestIdx - 45)) + 1);
      const end = Math.min(flat.length, start + maxLen);
      const slice = flat.slice(start, end).trim();
      return (start > 0 ? "… " : "") + slice + (end < flat.length ? "…" : "");
    }
  }

  if (flat.length <= maxLen) return flat;
  const cut = flat.lastIndexOf(" ", maxLen);
  return flat.slice(0, cut > 80 ? cut : maxLen).trim() + "…";
}

/** Haalt de belangrijkste zoekterm uit een vraag voor subtiele highlighting in de lezer. */
export function pickHighlightTerm(query?: string): string | null {
  if (!query) return null;
  const terms = query
    .trim()
    .split(/[^a-z0-9à-ÿ]+/i)
    .filter((t) => t.length >= 4 && !DUTCH_STOPWORDS.has(t.toLowerCase()));
  if (terms.length === 0) return null;
  terms.sort((a, b) => b.length - a.length);
  return terms[0];
}
