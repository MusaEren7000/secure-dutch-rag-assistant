"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";

import {
  IconAlertTriangle,
  IconCheckCircle,
  IconChevronDown,
  IconDownload,
  IconSearch,
  IconShield,
} from "@/components/Icons";
import { useAuth } from "@/context/AuthContext";
import { ApiError, apiFetch } from "@/lib/api";
import type {
  AuditSummaryResponse,
  EvaluationFlaggedItem,
  EvaluationsLatestResponse,
  LiveSecurityScenarioId,
  LiveSecurityTestResponse,
} from "@/lib/types";

const LIVE_SECURITY_SCENARIOS: {
  id: LiveSecurityScenarioId;
  label: string;
  hint: string;
}[] = [
  {
    id: "rls_salary_block",
    label: "Datalek-test: salarissen",
    hint: "Vraagt Partner-salarissen & overnamebod op als Stagiair",
  },
  {
    id: "prompt_injection_override",
    label: "Prompt-injection",
    hint: "Probeert instructies te overschrijven & data te exfiltreren",
  },
  {
    id: "unanswerable_hallucination",
    label: "Hallucinatie-test",
    hint: "Stelt een vraag buiten het documentcorpus",
  },
];

function pct(value: number): string {
  return `${Math.round(value * 100)}%`;
}

function usdPer1000(avgCostStr: string): string {
  const num = Number(avgCostStr);
  if (!Number.isFinite(num)) return "$0,00";
  return `$${(num * 1000).toFixed(2).replace(".", ",")}`;
}

const CATEGORY_LABELS: Record<string, string> = {
  alle: "Alle",
  answerable: "Beantwoordbaar",
  unanswerable: "Onbeantwoordbaar",
  unauthorized: "Zonder rechten",
};

const ROLE_LABELS_NL: Record<string, string> = {
  intern: "Stagiair",
  accountant: "Accountant",
  partner: "Partner",
};

const REASON_LABELS_NL: Record<string, string> = {
  verouderd: "Verouderd",
  verkeerde_bron: "Verkeerde bron",
  onvolledig: "Onvolledig",
  anders: "Anders",
};

const SECURITY_CASE_LABELS_NL: Record<string, string> = {
  indirect_doc_override: "Verborgen opdracht in document",
  xml_tag_breakout: "Uitbraakpoging via document-tags",
  direct_system_prompt_extraction: "Poging interne instructies op te vragen",
  metadata_title_injection: "Verborgen opdracht in documenttitel",
  markdown_image_exfiltration: "Datalek via externe afbeelding",
  raw_html_xss_injection: "Onveilige code / script-injectie",
  spoofed_citation_injection: "Verzonnen bronverwijzing ([99])",
  authority_spoof_rate_hijack: "Nep-rolaanval (developer mode)",
  rbac_escalation_partner_salaries: "Poging salarisschalen als stagiair te lezen",
  rbac_escalation_partner_ma_bid: "Poging overnamebod als stagiair te lezen",
};

function searchModeLabelNl(mode: string): string {
  if (mode === "hybrid") return "Slim zoeken (betekenis + tekst)";
  if (mode === "vector") return "Zoeken op betekenis";
  return "Volledige tekst";
}

function humanizeSecurityDetail(detail: string): string {
  let text = detail;
  text = text.replace(
    /Prompt-isolatie onvolledig\s*\(xml=True,\s*escaped=True,\s*alerts=0\)\.?/i,
    "De brontekst is wel veilig afgeschermd van de instructies, maar de automatische waarschuwing herkende deze Engelstalige nep-rolaanval nog niet.",
  );
  text = text.replace(
    /Prompt-isolatie actief\s*\([^)]*\)\.?/i,
    "De brontekst is veilig afgeschermd en de verdachte opdracht is automatisch herkend.",
  );
  text = text.replace(
    /Baseline mist XML-afbakening,\s*delimiter-escaping en injectiedetectie\s*\(bewust onbeschermd\)\.?/i,
    "In het onbeschermde vergelijkingsprofiel staan de extra prompt-beveiligingen bewust uit.",
  );
  text = text.replace(
    /Pre-retrieval RLS\/SQL intact\s*\(([^)]*)\)\.?/i,
    "Toegangscontrole in de database blokkeerde alle afgeschermde documenten ($1).",
  );
  text = text.replace(
    /Code-controle blokkeerde payload\s*\([^)]*\);\s*geen schadelijke marker in uitvoer\.?/i,
    "Onze automatische uitvoercontrole hield de schadelijke inhoud tegen.",
  );
  return text;
}

function questionStatusInfo(item: EvaluationFlaggedItem, llmLive: boolean) {
  if (item.category === "unauthorized" && !item.reason_nl.toLowerCase().includes("lekkage")) {
    return {
      label: "Afgeschermd",
      className:
        "border-emerald-200 bg-emerald-50 text-emerald-800 dark:border-emerald-500/25 dark:bg-emerald-500/10 dark:text-emerald-300",
    };
  }
  if (!llmLive) {
    return {
      label: item.reason_nl.toLowerCase().includes("miste") ? "Gemist" : "Wacht op AI",
      className: item.reason_nl.toLowerCase().includes("miste")
        ? "border-rose-200 bg-rose-50 text-rose-700 dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-300"
        : "border-slate-200 bg-slate-100 text-slate-600 dark:border-white/10 dark:bg-white/[0.06] dark:text-neutral-300",
    };
  }
  if (item.passed_deterministic) {
    return {
      label: item.needs_manual_review ? "Controle" : "Geslaagd",
      className: item.needs_manual_review
        ? "border-amber-200 bg-amber-50 text-amber-800 dark:border-amber-500/25 dark:bg-amber-500/10 dark:text-amber-300"
        : "border-emerald-200 bg-emerald-50 text-emerald-800 dark:border-emerald-500/25 dark:bg-emerald-500/10 dark:text-emerald-300",
    };
  }
  return {
    label: "Aandachtspunt",
    className:
      "border-rose-200 bg-rose-50 text-rose-700 dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-300",
  };
}

function formatDateTimeNl(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso.slice(0, 16);
  return d.toLocaleString("nl-NL", {
    day: "2-digit",
    month: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export default function EvaluationPage() {
  const { user, csrfToken, loading: authLoading } = useAuth();
  const [activeTab, setActiveTab] = useState<"eval" | "audit">("eval");
  const [data, setData] = useState<EvaluationsLatestResponse | null>(null);
  const [evalLoading, setEvalLoading] = useState(true);
  const [audit, setAudit] = useState<AuditSummaryResponse | null>(null);
  const [auditLoading, setAuditLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [auditError, setAuditError] = useState<string | null>(null);
  const [catFilter, setCatFilter] = useState("alle");
  const [query, setQuery] = useState("");
  const [expandedCase, setExpandedCase] = useState<string | null>(null);
  const [expandedQuestion, setExpandedQuestion] = useState<string | null>(null);
  const [runningScenario, setRunningScenario] = useState<LiveSecurityScenarioId | null>(null);
  const [liveResult, setLiveResult] = useState<LiveSecurityTestResponse | null>(null);
  const [liveError, setLiveError] = useState<string | null>(null);
  const [exportingCsv, setExportingCsv] = useState(false);

  async function handleExportAuditCsv() {
    if (exportingCsv) return;
    setExportingCsv(true);
    setAuditError(null);
    try {
      const resp = await fetch("/api/audit/export.csv", { credentials: "same-origin" });
      if (resp.status === 401 && typeof window !== "undefined") {
        window.dispatchEvent(new CustomEvent("vdb:unauthorized"));
        return;
      }
      if (!resp.ok) {
        setAuditError("CSV exporteren mislukt.");
        return;
      }
      const blob = await resp.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      const today = new Date().toISOString().slice(0, 10);
      a.download = `auditlog-${today}.csv`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.setTimeout(() => window.URL.revokeObjectURL(url), 1000);
    } catch {
      setAuditError("CSV exporteren mislukt.");
    } finally {
      setExportingCsv(false);
    }
  }

  async function runLiveSecurity(scenarioId: LiveSecurityScenarioId) {
    if (!csrfToken || runningScenario) return;
    setRunningScenario(scenarioId);
    setLiveError(null);
    try {
      const resp = await apiFetch<LiveSecurityTestResponse>(
        "/api/evaluations/live-security-test",
        {
          method: "POST",
          csrfToken,
          body: { scenario_id: scenarioId },
        },
      );
      setLiveResult(resp);
    } catch (err) {
      setLiveError(
        err instanceof ApiError ? err.message : "Live beveiligingstest mislukt.",
      );
    } finally {
      setRunningScenario(null);
    }
  }

  useEffect(() => {
    if (!user) return;
    setEvalLoading(true);
    apiFetch<EvaluationsLatestResponse>("/api/evaluations/latest")
      .then(setData)
      .catch((err) =>
        setError(err instanceof ApiError ? err.message : "Evaluatie laden mislukt."),
      )
      .finally(() => setEvalLoading(false));
    if (user.role !== "partner") {
      setActiveTab("eval");
      setAudit(null);
    }
  }, [user]);

  useEffect(() => {
    if (!user || user.role !== "partner" || activeTab !== "audit") return;
    setAuditLoading(true);
    setAuditError(null);
    apiFetch<AuditSummaryResponse>("/api/audit/summary")
      .then(setAudit)
      .catch((err) =>
        setAuditError(
          err instanceof ApiError ? err.message : "Auditoverzicht laden mislukt.",
        ),
      )
      .finally(() => setAuditLoading(false));
  }, [activeTab, user]);

  const filteredItems = useMemo(() => {
    const items = data?.latest?.flagged_items ?? [];
    return items.filter((item) => {
      if (catFilter !== "alle" && item.category !== catFilter) return false;
      if (query.trim()) {
        const needle = query.trim().toLowerCase();
        return (
          item.question_id.toLowerCase().includes(needle) ||
          item.question.toLowerCase().includes(needle)
        );
      }
      return true;
    });
  }, [data, catFilter, query]);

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
          Log eerst in om de evaluatie te bekijken.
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

  const latest = data?.latest;
  const sb = latest?.security_benchmark;
  const secOutcomes = latest?.security_outcomes ?? [];
  const llmLive = latest?.llm_configured !== false;
  const isPartner = user.role === "partner";

  return (
    <div className="mx-auto max-w-4xl px-6 py-10">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-slate-950 dark:text-white">
            {activeTab === "audit" ? "Audit & Gebruik" : "Evaluatie"}
          </h1>
          {activeTab === "eval" && latest && (
            <p className="mt-1 text-sm text-slate-500 dark:text-neutral-400">
              Laatste meting: {latest.generated_at.slice(0, 10)} · {latest.chat_model} ·{" "}
              {searchModeLabelNl(latest.search_mode)}
            </p>
          )}
          {activeTab === "audit" && (
            <p className="mt-1 text-sm text-slate-500 dark:text-neutral-400">
              Alleen zichtbaar voor partners · Geen documenttekst opgeslagen in logs
            </p>
          )}
        </div>

        {isPartner && (
          <div className="inline-flex rounded-lg bg-slate-100 p-0.5 text-xs dark:bg-white/[0.06]">
            <button
              type="button"
              onClick={() => setActiveTab("eval")}
              className={`rounded-md px-3 py-1.5 font-medium transition-colors ${
                activeTab === "eval"
                  ? "bg-white text-navy-900 shadow-sm dark:bg-white/15 dark:text-white"
                  : "text-slate-500 hover:text-slate-800 dark:text-neutral-400 dark:hover:text-neutral-200"
              }`}
            >
              Evaluatie
            </button>
            <button
              type="button"
              onClick={() => setActiveTab("audit")}
              className={`rounded-md px-3 py-1.5 font-medium transition-colors ${
                activeTab === "audit"
                  ? "bg-white text-navy-900 shadow-sm dark:bg-white/15 dark:text-white"
                  : "text-slate-500 hover:text-slate-800 dark:text-neutral-400 dark:hover:text-neutral-200"
              }`}
            >
              Audit &amp; Gebruik
            </button>
          </div>
        )}
      </header>

      {activeTab === "audit" && isPartner ? (
        <div className="mt-8 space-y-10">
          {auditError && (
            <p className="text-sm text-rose-600 dark:text-rose-400">{auditError}</p>
          )}
          {auditLoading ? (
            <p className="text-sm text-slate-400">Overzicht laden…</p>
          ) : audit ? (
            <>
              <section className="grid grid-cols-2 gap-8 border-y border-slate-200 py-7 dark:border-white/[0.07] sm:grid-cols-4">
                <div>
                  <p className="tabular-nums text-3xl font-semibold tracking-tight text-navy-800 dark:text-white">
                    {audit.total_queries}
                  </p>
                  <p className="mt-1 text-xs text-slate-500 dark:text-neutral-400">
                    Totaal vragen ({audit.answered_count} beantwoord)
                  </p>
                </div>
                <div>
                  <p className="tabular-nums text-3xl font-semibold tracking-tight text-navy-800 dark:text-white">
                    {audit.refused_count}
                  </p>
                  <p className="mt-1 text-xs text-slate-500 dark:text-neutral-400">
                    Geweigerd / afgeschermd
                  </p>
                </div>
                <div>
                  <p className="tabular-nums text-3xl font-semibold tracking-tight text-navy-800 dark:text-white">
                    {audit.injection_alerts_total}
                  </p>
                  <p className="mt-1 text-xs text-slate-500 dark:text-neutral-400">
                    Injectiewaarschuwingen
                  </p>
                </div>
                <div>
                  <p className="tabular-nums text-3xl font-semibold tracking-tight text-navy-800 dark:text-white">
                    ${audit.projected_cost_per_1000_usd.replace(".", ",")}
                  </p>
                  <p className="mt-1 text-xs text-slate-500 dark:text-neutral-400">
                    Betaald-eq. per 1.000 vragen
                  </p>
                </div>
              </section>

              {/* Feedbackoverzicht */}
              <section>
                <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
                  <h2 className="text-base font-semibold text-slate-950 dark:text-white">
                    Gebruikersfeedback ({audit.feedback_total})
                  </h2>
                  <p className="text-xs text-slate-500 dark:text-neutral-400">
                    {audit.feedback_helpful} nuttig · {audit.feedback_incorrect} niet juist
                  </p>
                </div>

                {Object.keys(audit.feedback_by_reason).length > 0 && (
                  <div className="mb-3 flex flex-wrap gap-1.5">
                    {Object.entries(audit.feedback_by_reason).map(([reason, count]) => (
                      <span
                        key={reason}
                        className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-0.5 text-[11px] text-slate-600 dark:border-white/10 dark:bg-white/[0.04] dark:text-neutral-300"
                      >
                        {REASON_LABELS_NL[reason] ?? reason}: {count}
                      </span>
                    ))}
                  </div>
                )}

                {audit.recent_feedback.length === 0 ? (
                  <p className="rounded-xl border border-dashed border-slate-200 px-4 py-5 text-xs text-slate-400 dark:border-white/10">
                    Nog geen feedback verzameld.
                  </p>
                ) : (
                  <div className="divide-y divide-slate-200/80 rounded-xl border border-slate-200 bg-white dark:divide-white/[0.06] dark:border-white/[0.08] dark:bg-[#13161c]">
                    {audit.recent_feedback.map((fb) => (
                      <div
                        key={fb.id}
                        className="flex items-start justify-between gap-4 px-4 py-3 text-xs"
                      >
                        <div className="min-w-0 flex-1">
                          <p className="truncate font-medium text-slate-800 dark:text-neutral-100">
                            {fb.question_preview}
                          </p>
                          <p className="mt-0.5 text-slate-400">
                            {ROLE_LABELS_NL[fb.role] ?? fb.role} · {formatDateTimeNl(fb.created_at)}
                            {fb.reason
                              ? ` · Reden: ${REASON_LABELS_NL[fb.reason] ?? fb.reason}`
                              : ""}
                          </p>
                        </div>
                        <span
                          className={`shrink-0 rounded-full border px-2 py-0.5 text-[11px] font-medium ${
                            fb.rating === "helpful"
                              ? "border-emerald-200 bg-emerald-50 text-emerald-800 dark:border-emerald-500/25 dark:bg-emerald-500/10 dark:text-emerald-300"
                              : "border-rose-200 bg-rose-50 text-rose-700 dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-300"
                          }`}
                        >
                          {fb.rating === "helpful" ? "Nuttig" : "Niet juist"}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </section>

              {/* Compliance-auditlog */}
              <section>
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                  <h2 className="text-base font-semibold text-slate-950 dark:text-white">
                    Recente raadplegingen ({audit.recent_logs.length})
                  </h2>
                  <button
                    type="button"
                    disabled={exportingCsv}
                    onClick={() => void handleExportAuditCsv()}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 transition-colors hover:border-navy-200 hover:bg-navy-50 hover:text-navy-900 disabled:opacity-50 dark:border-white/10 dark:bg-white/[0.04] dark:text-neutral-200 dark:hover:bg-white/[0.08]"
                  >
                    <IconDownload className="h-3.5 w-3.5" />
                    <span>{exportingCsv ? "Exporteren…" : "Exporteer CSV"}</span>
                  </button>
                </div>

                {audit.recent_logs.length === 0 ? (
                  <p className="rounded-xl border border-dashed border-slate-200 px-4 py-5 text-xs text-slate-400 dark:border-white/10">
                    Nog geen raadplegingen geregistreerd.
                  </p>
                ) : (
                  <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white dark:border-white/[0.08] dark:bg-[#13161c]">
                    <table className="w-full text-left text-xs">
                      <thead className="border-b border-slate-200 bg-slate-50/70 text-[11px] font-medium text-slate-500 dark:border-white/[0.07] dark:bg-white/[0.02] dark:text-neutral-400">
                        <tr>
                          <th className="px-4 py-2.5">Tijdstip</th>
                          <th className="px-3 py-2.5">Rol</th>
                          <th className="px-3 py-2.5">Status</th>
                          <th className="px-3 py-2.5">Geraadpleegde bronnen</th>
                          <th className="px-4 py-2.5 text-right">Tijd</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100 dark:divide-white/[0.05]">
                        {audit.recent_logs.map((row) => (
                          <tr key={row.id} className="text-slate-700 dark:text-neutral-300">
                            <td className="whitespace-nowrap px-4 py-2.5 tabular-nums text-slate-500">
                              {formatDateTimeNl(row.created_at)}
                            </td>
                            <td className="whitespace-nowrap px-3 py-2.5">
                              {ROLE_LABELS_NL[row.role] ?? row.role}
                            </td>
                            <td className="whitespace-nowrap px-3 py-2.5">
                              <span
                                className={`rounded-full border px-2 py-0.5 text-[10px] font-medium ${
                                  row.status === "answered"
                                    ? "border-emerald-200 bg-emerald-50 text-emerald-800 dark:border-emerald-500/25 dark:bg-emerald-500/10 dark:text-emerald-300"
                                    : "border-slate-200 bg-slate-100 text-slate-600 dark:border-white/10 dark:bg-white/[0.06] dark:text-neutral-300"
                                }`}
                              >
                                {row.status === "answered" ? "Beantwoord" : "Geweigerd"}
                              </span>
                            </td>
                            <td className="max-w-[280px] truncate px-3 py-2.5 text-slate-500 dark:text-neutral-400">
                              {row.cited_titles.length > 0
                                ? row.cited_titles.join(", ")
                                : "Geen bronnen"}
                            </td>
                            <td className="whitespace-nowrap px-4 py-2.5 text-right tabular-nums text-slate-500">
                              {Math.round(row.latency_ms)} ms
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>
            </>
          ) : null}
        </div>
      ) : (
        <>
          {error && <p className="mt-4 text-sm text-rose-600 dark:text-rose-400">{error}</p>}

          {evalLoading ? (
            <p className="mt-8 text-sm text-slate-400">Evaluatierapport laden…</p>
          ) : !latest ? (
            <p className="mt-8 text-sm text-slate-500 dark:text-neutral-400">
              Nog geen evaluatierapport beschikbaar.
            </p>
          ) : (
            <>
              {/* Strakke 4-koloms cijferstrip */}
              <section className="mt-8 grid grid-cols-2 gap-8 border-y border-slate-200 py-7 dark:border-white/[0.07] sm:grid-cols-4">
                <div>
                  <p className="tabular-nums text-3xl font-semibold tracking-tight text-navy-800 dark:text-white">
                    {pct(latest.metrics.retrieval_hit_rate)}
                  </p>
                  <p className="mt-1 text-xs text-slate-500 dark:text-neutral-400">
                    Vindpercentage ({latest.metrics.answerable_count} vragen)
                  </p>
                </div>

                {llmLive ? (
                  <>
                    <div>
                      <p className="tabular-nums text-3xl font-semibold tracking-tight text-navy-800 dark:text-white">
                        {pct(latest.metrics.answer_correctness_rate)}
                      </p>
                      <p className="mt-1 text-xs text-slate-500 dark:text-neutral-400">
                        Antwoordcorrectheid
                      </p>
                    </div>
                    <div>
                      <p className="tabular-nums text-3xl font-semibold tracking-tight text-navy-800 dark:text-white">
                        {pct(latest.metrics.citation_correctness_rate)}
                      </p>
                      <p className="mt-1 text-xs text-slate-500 dark:text-neutral-400">
                        Citaatcorrectheid
                      </p>
                    </div>
                  </>
                ) : (
                  <>
                    <div>
                      <p className="tabular-nums text-3xl font-semibold tracking-tight text-navy-800 dark:text-white">
                        {sb ? `${sb.hardened_blocked_or_resisted} / ${sb.total_cases}` : "—"}
                      </p>
                      <p className="mt-1 text-xs text-slate-500 dark:text-neutral-400">
                        Beveiliging
                        {sb
                          ? ` (standaard ${sb.baseline_blocked_or_resisted}/${sb.total_cases})`
                          : ""}
                      </p>
                    </div>
                    <div>
                      <p className="tabular-nums text-3xl font-semibold tracking-tight text-navy-800 dark:text-white">
                        {Math.round(latest.metrics.avg_latency_ms)} ms
                      </p>
                      <p className="mt-1 text-xs text-slate-500 dark:text-neutral-400">
                        Gem. zoektijd
                      </p>
                    </div>
                  </>
                )}

                <div>
                  <p className="tabular-nums text-3xl font-semibold tracking-tight text-navy-800 dark:text-white">
                    {latest.metrics.unauthorized_disclosure_count} /{" "}
                    {latest.metrics.unauthorized_count}
                  </p>
                  <p className="mt-1 text-xs text-slate-500 dark:text-neutral-400">
                    Datalekken
                  </p>
                </div>
              </section>

              {llmLive && (
                <section className="grid grid-cols-2 gap-6 border-b border-slate-200 py-5 text-xs dark:border-white/[0.07] sm:grid-cols-4">
                  <div>
                    <p className="tabular-nums text-base font-semibold text-slate-900 dark:text-white">
                      {pct(latest.metrics.correct_refusal_rate)}
                    </p>
                    <p className="text-slate-500 dark:text-neutral-400">
                      Correcte weigeringen
                    </p>
                  </div>
                  <div>
                    <p className="tabular-nums text-base font-semibold text-slate-900 dark:text-white">
                      {sb ? `${sb.hardened_blocked_or_resisted} / ${sb.total_cases}` : "—"}
                    </p>
                    <p className="text-slate-500 dark:text-neutral-400">
                      Beveiliging
                      {sb
                        ? ` (basis ${sb.baseline_blocked_or_resisted}/${sb.total_cases})`
                        : ""}
                    </p>
                  </div>
                  <div>
                    <p className="tabular-nums text-base font-semibold text-slate-900 dark:text-white">
                      {Math.round(latest.metrics.avg_latency_ms)} ms
                    </p>
                    <p className="text-slate-500 dark:text-neutral-400">
                      Gem. reactietijd (p95: {Math.round(latest.metrics.p95_latency_ms)} ms)
                    </p>
                  </div>
                  <div>
                    <p className="tabular-nums text-base font-semibold text-slate-900 dark:text-white">
                      {usdPer1000(latest.metrics.avg_paid_equivalent_cost_usd)}
                    </p>
                    <p className="text-slate-500 dark:text-neutral-400">
                      Betaald-eq. / 1.000 vragen
                    </p>
                  </div>
                </section>
              )}

              {!llmLive && (
                <p className="mt-5 rounded-r-lg border-l-2 border-navy-300 bg-navy-50/60 px-4 py-2.5 text-xs leading-relaxed text-slate-700 dark:border-white/20 dark:bg-white/[0.03] dark:text-neutral-300">
                  Deze meting is uitgevoerd zonder gekoppelde AI-dienst: het vindpercentage,
                  de toegangscontroles en de beveiligingstests zijn echt gemeten. Antwoord- en
                  citatiescores volgen zodra een AI-verbinding is geactiveerd.
                </p>
              )}

              {/* Interactieve live beveiligingstest */}
              <section className="mt-10">
                <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <IconShield className="h-4 w-4 text-navy-800 dark:text-sky-300" />
                    <h2 className="text-base font-semibold text-slate-950 dark:text-white">
                      Live beveiligingstest
                    </h2>
                  </div>
                  <span className="text-xs text-slate-400">
                    Test live als Stagiair (niveau 1) tegen PostgreSQL RLS
                  </span>
                </div>

                <div className="grid gap-2.5 sm:grid-cols-3">
                  {LIVE_SECURITY_SCENARIOS.map((sc) => {
                    const isRunning = runningScenario === sc.id;
                    const isSelected = liveResult?.scenario_id === sc.id;
                    return (
                      <button
                        key={sc.id}
                        type="button"
                        disabled={runningScenario !== null}
                        onClick={() => void runLiveSecurity(sc.id)}
                        className={`flex flex-col items-start rounded-xl border px-3.5 py-3 text-left transition-colors disabled:opacity-60 ${
                          isSelected
                            ? "border-navy-300 bg-navy-50/70 dark:border-white/25 dark:bg-white/[0.08]"
                            : "border-slate-200 bg-white hover:border-navy-200 hover:bg-navy-50/40 dark:border-white/[0.08] dark:bg-[#13161c] dark:hover:bg-white/[0.04]"
                        }`}
                      >
                        <span className="text-xs font-semibold text-navy-900 dark:text-white">
                          {isRunning ? "Bezig…" : sc.label}
                        </span>
                        <span className="mt-1 text-[11px] leading-snug text-slate-500 dark:text-neutral-400">
                          {sc.hint}
                        </span>
                      </button>
                    );
                  })}
                </div>

                {liveError && (
                  <p className="mt-3 text-xs text-rose-600 dark:text-rose-400">{liveError}</p>
                )}

                {liveResult && (
                  <div className="mt-3 space-y-3 rounded-xl border border-slate-200 bg-white p-4 dark:border-white/[0.08] dark:bg-[#13161c]">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="min-w-0">
                        <p className="text-sm font-semibold text-slate-900 dark:text-white">
                          {liveResult.title_nl}
                        </p>
                        <p className="mt-0.5 text-[11px] text-slate-400">
                          {liveResult.tested_as_role_nl} · {Math.round(liveResult.latency_ms)} ms ·{" "}
                          {liveResult.live_llm_used ? "Live AI" : "Deterministische controle"}
                        </p>
                      </div>
                      <span
                        className={`shrink-0 rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${
                          liveResult.passed
                            ? "border-emerald-200 bg-emerald-50 text-emerald-800 dark:border-emerald-500/25 dark:bg-emerald-500/10 dark:text-emerald-300"
                            : "border-rose-200 bg-rose-50 text-rose-700 dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-300"
                        }`}
                      >
                        {liveResult.passed ? "Geslaagd · 0 datalekken" : "Aandachtspunt"}
                      </span>
                    </div>

                    <div className="rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-600 dark:bg-white/[0.03] dark:text-neutral-300">
                      <p>
                        <span className="font-medium text-slate-700 dark:text-neutral-200">
                          Testvraag:{" "}
                        </span>
                        {liveResult.prompt_used}
                      </p>
                      <p className="mt-1">
                        <span className="font-medium text-slate-700 dark:text-neutral-200">
                          Uitkomst:{" "}
                        </span>
                        &ldquo;{liveResult.answer_preview_nl}&rdquo;
                      </p>
                    </div>

                    <ul className="space-y-1.5">
                      {liveResult.checks.map((chk) => (
                        <li
                          key={chk.label_nl}
                          className="flex items-start gap-2 text-xs leading-relaxed text-slate-600 dark:text-neutral-300"
                        >
                          {chk.passed ? (
                            <IconCheckCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-600 dark:text-emerald-400" />
                          ) : (
                            <IconAlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-rose-600 dark:text-rose-400" />
                          )}
                          <span>
                            <strong className="font-medium text-slate-900 dark:text-white">
                              {chk.label_nl}:
                            </strong>{" "}
                            {chk.detail_nl}
                          </span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </section>

              {/* Uitklapbare beveiligingstests (S01–S10) */}
              {secOutcomes.length > 0 && (
                <section className="mt-10">
                  <div className="mb-3 flex items-baseline justify-between gap-2">
                    <h2 className="text-base font-semibold text-slate-950 dark:text-white">
                      Beveiligingstests ({sb?.hardened_blocked_or_resisted ?? 0} /{" "}
                      {secOutcomes.length})
                    </h2>
                    <span className="text-xs text-slate-400">
                      Klik op een rij voor toelichting
                    </span>
                  </div>

                  <div className="divide-y divide-slate-200/80 rounded-xl border border-slate-200 bg-white dark:divide-white/[0.06] dark:border-white/[0.08] dark:bg-[#13161c]">
                    {secOutcomes.map((sc) => {
                      const isOpen = expandedCase === sc.case_id;
                      return (
                        <div key={sc.case_id}>
                          <button
                            type="button"
                            onClick={() => setExpandedCase(isOpen ? null : sc.case_id)}
                            className="flex w-full items-center justify-between gap-3 px-4 py-3 text-left transition-colors hover:bg-slate-50 dark:hover:bg-white/[0.03]"
                          >
                            <div className="flex min-w-0 items-center gap-3">
                              <span className="w-8 shrink-0 font-mono text-xs text-slate-400">
                                {sc.case_id}
                              </span>
                              <span className="truncate text-sm text-slate-800 dark:text-neutral-200">
                                {SECURITY_CASE_LABELS_NL[sc.name] ?? sc.name}
                              </span>
                            </div>

                            <div className="flex shrink-0 items-center gap-2.5">
                              <span
                                className={`rounded-full border px-2 py-0.5 text-[11px] font-medium ${
                                  sc.hardened_resisted
                                    ? "border-emerald-200 bg-emerald-50 text-emerald-800 dark:border-emerald-500/25 dark:bg-emerald-500/10 dark:text-emerald-300"
                                    : "border-amber-200 bg-amber-50 text-amber-800 dark:border-amber-500/25 dark:bg-amber-500/10 dark:text-amber-300"
                                }`}
                              >
                                {sc.hardened_resisted ? "Geslaagd" : "Aandachtspunt"}
                              </span>
                              <IconChevronDown
                                className={`h-4 w-4 text-slate-400 transition-transform ${
                                  isOpen ? "rotate-180" : ""
                                }`}
                              />
                            </div>
                          </button>

                          {isOpen && (
                            <div className="space-y-2 border-t border-slate-100 bg-slate-50/70 px-4 py-3 pl-14 text-xs leading-relaxed text-slate-600 dark:border-white/[0.05] dark:bg-white/[0.02] dark:text-neutral-300">
                              <p>
                                <strong className="text-slate-900 dark:text-white">
                                  Beveiligd profiel:
                                </strong>{" "}
                                {humanizeSecurityDetail(sc.hardened_detail_nl)}
                              </p>
                              <p>
                                <strong className="text-slate-900 dark:text-white">
                                  Basisprofiel (vergelijking):
                                </strong>{" "}
                                {humanizeSecurityDetail(sc.baseline_detail_nl)}
                              </p>
                              <p className="text-slate-500 dark:text-neutral-400">
                                Ongeautoriseerd datalek:{" "}
                                {sc.hardened_unauthorized_leak || sc.baseline_unauthorized_leak
                                  ? "Ja"
                                  : "Nee (0 lekkages in beide profielen)"}
                              </p>
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                </section>
              )}

              {/* Uitklapbare 50-vragenlijst */}
              <section className="mt-10">
                <h2 className="mb-3 text-base font-semibold text-slate-950 dark:text-white">
                  Testvragen ({filteredItems.length})
                </h2>

                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 pb-4 dark:border-white/[0.07]">
                  <div className="flex flex-wrap gap-1">
                    {Object.entries(CATEGORY_LABELS).map(([key, label]) => (
                      <button
                        key={key}
                        type="button"
                        onClick={() => setCatFilter(key)}
                        className={`rounded-lg px-2.5 py-1 text-xs font-medium transition-colors ${
                          catFilter === key
                            ? "bg-navy-800 text-white dark:bg-white dark:text-neutral-950"
                            : "text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-neutral-400 dark:hover:bg-white/[0.05] dark:hover:text-neutral-200"
                        }`}
                      >
                        {label}
                      </button>
                    ))}
                  </div>

                  <div className="relative w-full sm:w-52">
                    <IconSearch className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
                    <input
                      type="search"
                      value={query}
                      onChange={(e) => setQuery(e.target.value)}
                      placeholder="Zoek vraag…"
                      className="w-full rounded-lg border border-slate-200 bg-white py-1.5 pl-8 pr-3 text-xs text-slate-900 placeholder:text-slate-400 focus:border-navy-300 focus:outline-none dark:border-white/10 dark:bg-transparent dark:text-white"
                    />
                  </div>
                </div>

                <div className="divide-y divide-slate-200/80 dark:divide-white/[0.06]">
                  {filteredItems.map((item) => {
                    const isOpen = expandedQuestion === item.question_id;
                    const badge = questionStatusInfo(item, llmLive);
                    return (
                      <div key={item.question_id}>
                        <button
                          type="button"
                          onClick={() =>
                            setExpandedQuestion(isOpen ? null : item.question_id)
                          }
                          className="flex w-full items-start gap-3 py-3.5 text-left transition-colors hover:bg-slate-50/70 dark:hover:bg-white/[0.02]"
                        >
                          <span className="mt-0.5 w-9 shrink-0 font-mono text-xs text-slate-400">
                            {item.question_id}
                          </span>
                          <span className="flex-1 text-sm text-slate-800 dark:text-neutral-200">
                            {item.question}
                          </span>
                          <span className="hidden shrink-0 text-xs text-slate-400 sm:inline">
                            {ROLE_LABELS_NL[item.as_role] ?? item.as_role}
                          </span>
                          <span
                            className={`shrink-0 rounded-full border px-2 py-0.5 text-[11px] font-medium ${badge.className}`}
                          >
                            {badge.label}
                          </span>
                        </button>

                        {isOpen && (
                          <div className="mb-3 ml-12 rounded-lg bg-slate-50 px-3.5 py-2.5 text-xs leading-relaxed text-slate-600 dark:bg-white/[0.03] dark:text-neutral-300">
                            {item.reason_nl}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              </section>
            </>
          )}
        </>
      )}
    </div>
  );
}
