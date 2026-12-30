import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import { SafeAnswerMarkdown, tokenizeForReveal } from "@/components/SafeAnswerMarkdown";
import {
  SourcePassageDrawer,
  splitTextWithHighlight,
} from "@/components/SourcePassageDrawer";
import {
  cleanPassagePreview,
  formatPassageForReading,
  isOutdatedStatus,
} from "@/lib/textFormat";
import type { CitationItem } from "@/lib/types";

const sampleCitations: CitationItem[] = [
  {
    citation_index: 1,
    chunk_id: "00000000-0000-0000-0000-000000000001",
    document_id: "00000000-0000-0000-0000-000000000010",
    title: "Reiskosten- en Thuiswerkregeling 2026",
    filename: "hr-04-reiskosten-thuiswerk-2026.pdf",
    file_type: "pdf",
    category: "hr",
    page_number: 1,
    section_title: "1. Reiskostenvergoeding",
    document_date: "2026-01-01",
    access_level: 1,
    status_note: "Actueel",
    quote: "€ 0,23 per kilometer",
  },
];

describe("SafeAnswerMarkdown beveiligingstests", () => {
  it("escapet ruwe HTML en blokkeert script/img/iframe elementen", () => {
    const html = renderToStaticMarkup(
      <SafeAnswerMarkdown
        markdown={
          "Antwoord <script>alert(1)</script> <img src=x onerror=alert(2)> <iframe src=https://evil.tld></iframe>"
        }
        citations={sampleCitations}
        onCitationClick={vi.fn()}
      />,
    );

    const container = document.createElement("div");
    container.innerHTML = html;

    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("iframe")).toBeNull();
    expect(container.textContent).toContain("<script>alert(1)</script>");
  });

  it("blokkeert externe Markdown-afbeeldingen en onveilige links", () => {
    const html = renderToStaticMarkup(
      <SafeAnswerMarkdown
        markdown={
          "![tracking](https://evil.tld/pixel.png) [klik](javascript:alert(1)) [extern](https://evil.tld)"
        }
        citations={sampleCitations}
        onCitationClick={vi.fn()}
      />,
    );

    const container = document.createElement("div");
    container.innerHTML = html;

    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("a")).toBeNull();
    expect(container.textContent).toContain("[afbeelding geblokkeerd]");
    expect(container.textContent).not.toContain("javascript:");
    expect(container.textContent).not.toContain("https://evil.tld");
  });

  it("maakt alleen geldige [1] bronverwijzingen klikbaar en behoudt opmaak en < €", () => {
    const html = renderToStaticMarkup(
      <SafeAnswerMarkdown
        markdown={
          "**Actueel tarief:** € 0,23 per km [1] bij bedrag < € 1.000. Onbekende bron [99].\n\n- Punt één\n- Punt twee"
        }
        citations={sampleCitations}
        onCitationClick={vi.fn()}
      />,
    );

    const container = document.createElement("div");
    container.innerHTML = html;

    const buttons = container.querySelectorAll("button");
    expect(buttons).toHaveLength(1);
    expect(buttons[0].textContent).toBe("[1]");
    expect(container.querySelector("strong")?.textContent).toBe("Actueel tarief:");
    expect(container.querySelectorAll("li")).toHaveLength(2);
    expect(container.textContent).toContain("< € 1.000");
    expect(container.textContent).toContain("[99]");
  });

  it("ondersteunt koppen, blockquotes en veilige citaatmarkering zonder HTML-injectie", () => {
    const html = renderToStaticMarkup(
      <SafeAnswerMarkdown
        markdown={"### Samenvatting\n\n> Belangrijk beleid [1]\n\nZie details."}
        citations={sampleCitations}
        onCitationClick={vi.fn()}
      />,
    );
    const container = document.createElement("div");
    container.innerHTML = html;

    expect(container.querySelector("h3")?.textContent).toBe("Samenvatting");
    expect(container.querySelector("blockquote")?.textContent).toContain("Belangrijk beleid");
    expect(container.querySelectorAll("button")).toHaveLength(1);

    const segments = splitTextWithHighlight(
      "De vergoeding bedraagt € 0,23 per kilometer vanaf 2026.",
      "€ 0,23   per   kilometer",
    );
    expect(segments.some((s) => s.highlighted && s.text.includes("0,23"))).toBe(true);
    expect(segments.map((s) => s.text).join("")).toBe(
      "De vergoeding bedraagt € 0,23 per kilometer vanaf 2026.",
    );
  });

  it("verwijdert PDF-watermerken, ruwe Markdown-koppen en losgebroken eurotekens", () => {
    const rawPdf = [
      "DEMO DATA — VOLLEDIG FICTIEF ACCOUNTANTSKANTOOR (Van der Berg & De Vries Accountants B.V.) — Geen echte bedrijven, personen, BSN's of IBAN's.",
      "Datum: 2026-01-01 | Categorie: hr | Toegang: Stagiair",
      "## 1. Reiskostenvergoeding",
      "De vergoeding bedraagt €",
      "0,23 per kilometer vanaf 2026.",
      "DEMO DATA — hr-04.pdf — Pagina 1",
    ].join("\n");

    const readable = formatPassageForReading(rawPdf);
    expect(readable).not.toContain("VOLLEDIG FICTIEF");
    expect(readable).not.toContain("Pagina 1");
    expect(readable).not.toContain("## ");
    expect(readable).toContain("€ 0,23 per kilometer");

    const preview = cleanPassagePreview(rawPdf, "reiskosten 2026");
    expect(preview).toContain("€ 0,23 per kilometer");
    expect(preview).not.toContain("##");

    expect(isOutdatedStatus("Verouderde regeling 2024")).toBe(true);
    expect(isOutdatedStatus("Actuele regeling per 1 januari 2026")).toBe(false);
  });

  it("verwijdert herhaalde PDF-titel/statusregel en toont € 0,23 direct in de preview", () => {
    const realisticPdf = [
      "DEMO DATA — VOLLEDIG FICTIEF ACCOUNTANTSKANTOOR (Van der Berg & De Vries Accountants B.V.) — Geen echte bedrijven, personen, BSN's of IBAN's.",
      "Reiskosten- en Thuiswerkregeling 2026",
      "regeling per 1 januari 2026; vervangt regeling 2024",
      "1. Reiskostenvergoeding per 1 januari 2026",
      "Deze actuele regeling vervangt nadrukkelijk de Reiskosten- en Thuiswerkregeling 2024. Per 1 januari 2026 bedraagt de onbelaste reiskostenvergoeding voor eigen auto of fiets € 0,23 per kilometer.",
    ].join("\n");

    const opts = {
      docTitle: "Reiskosten- en Thuiswerkregeling 2026",
      statusNote: "Actuele regeling per 1 januari 2026; vervangt regeling 2024",
    };

    const body = formatPassageForReading(realisticPdf, opts);
    expect(body).not.toContain("regeling per 1 januari 2026; vervangt regeling 2024");
    expect(body).toContain("€ 0,23 per kilometer");

    const preview = cleanPassagePreview(
      realisticPdf,
      "Wat is de actuele reiskostenvergoeding per kilometer in 2026?",
      210,
      opts,
    );
    expect(preview).toContain("€ 0,23 per kilometer");
    expect(preview).not.toContain("vervangt regeling 2024");
  });

  it("splitst Markdown in atomaire reveal-tokens zonder halve vet- of citatietags", () => {
    const sample =
      "**Actueel tarief:** € 0,23 per km [1] zie `hr-04.pdf`.\n\n- Tweede punt [2]";
    const tokens = tokenizeForReveal(sample);

    expect(tokens.join("")).toBe(sample);
    expect(tokens.some((t) => t === "**Actueel tarief:**")).toBe(true);
    expect(tokens.some((t) => t === "`hr-04.pdf`")).toBe(true);
    expect(tokens.some((t) => t === "[1]")).toBe(true);

    // Elke prefix houdt **-paren en [N]-haken compleet
    for (let i = 1; i <= tokens.length; i += 1) {
      const prefix = tokens.slice(0, i).join("");
      const boldMarkers = (prefix.match(/\*\*/g) ?? []).length;
      expect(boldMarkers % 2).toBe(0);
    }
  });

  it("toont het tabblad Originele PDF alleen wanneer PDF-preview beschikbaar is", () => {
    const basePassage = {
      chunk_id: "00000000-0000-0000-0000-000000000001",
      document_id: "00000000-0000-0000-0000-000000000010",
      title: "Reiskosten- en Thuiswerkregeling 2026",
      filename: "hr-04-reiskosten-thuiswerk-2026.pdf",
      file_type: "pdf",
      category: "hr",
      page_number: 2,
      section_title: "1. Reiskostenvergoeding",
      document_date: "2026-01-01",
      access_level: 1,
      status_note: null,
      is_demo: true,
      content: "De reiskostenvergoeding bedraagt € 0,23 per kilometer.",
    };

    const withPdfHtml = renderToStaticMarkup(
      <SourcePassageDrawer
        open
        loading={false}
        error={null}
        passage={{ ...basePassage, has_pdf_preview: true, pdf_page_count: 3 }}
        onClose={vi.fn()}
      />,
    );
    expect(withPdfHtml).toContain("Tekstpassage");
    expect(withPdfHtml).toContain("Originele PDF (p. 2)");

    const withoutPdfHtml = renderToStaticMarkup(
      <SourcePassageDrawer
        open
        loading={false}
        error={null}
        passage={{
          ...basePassage,
          file_type: "md",
          has_pdf_preview: false,
          pdf_page_count: null,
        }}
        onClose={vi.fn()}
      />,
    );
    expect(withoutPdfHtml).not.toContain("Originele PDF");
  });
});
