export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

interface RequestOptions extends Omit<RequestInit, "body"> {
  body?: unknown;
  csrfToken?: string | null;
}

export async function apiFetch<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { body, csrfToken, headers, method = "GET", ...rest } = options;
  const finalHeaders = new Headers(headers);

  const isMutating = method !== "GET" && method !== "HEAD" && method !== "OPTIONS";
  if (isMutating && csrfToken) {
    finalHeaders.set("X-CSRF-Token", csrfToken);
  }

  let fetchBody: BodyInit | undefined;
  if (body instanceof FormData) {
    fetchBody = body;
  } else if (body !== undefined) {
    finalHeaders.set("Content-Type", "application/json");
    fetchBody = JSON.stringify(body);
  }

  let response: Response;
  try {
    response = await fetch(path, {
      ...rest,
      method,
      headers: finalHeaders,
      body: fetchBody,
      credentials: "include",
      cache: "no-store",
    });
  } catch {
    throw new ApiError(
      "Kan geen verbinding maken met de server. Controleer of Docker draait.",
      0,
    );
  }

  if (!response.ok) {
    if (
      response.status === 401 &&
      !path.startsWith("/api/auth/") &&
      typeof window !== "undefined"
    ) {
      window.dispatchEvent(new CustomEvent("vdb:unauthorized"));
    }
    let message = `Verzoek mislukt (HTTP ${response.status}).`;
    try {
      const errData = (await response.json()) as { detail?: unknown };
      if (typeof errData.detail === "string" && errData.detail.trim()) {
        message = errData.detail;
      }
    } catch {
      // Houd standaard Nederlandse foutmelding aan.
    }
    throw new ApiError(message, response.status);
  }

  return (await response.json()) as T;
}

export interface DemoPersona {
  username: "intern" | "accountant" | "partner";
  password: string;
  roleLabel: string;
  shortLabel: string;
  personName: string;
  initials: string;
  level: 1 | 2 | 3;
  visibleCount: number;
  totalCount: number;
  description: string;
  accentDotClass: string;
}

export const DEMO_PERSONAS: DemoPersona[] = [
  {
    username: "intern",
    password: "Demo-Stagiair-2026!",
    roleLabel: "Stagiair",
    shortLabel: "Stagiair",
    personName: "Sanne Jansen",
    initials: "SJ",
    level: 1,
    visibleCount: 20,
    totalCount: 50,
    description: "HR, btw-instructies en algemene stukken.",
    accentDotClass: "bg-emerald-500",
  },
  {
    username: "accountant",
    password: "Demo-Accountant-2026!",
    roleLabel: "Accountant",
    shortLabel: "Accountant",
    personName: "Daan Vermeulen",
    initials: "DV",
    level: 2,
    visibleCount: 39,
    totalCount: 50,
    description: "Alles van Stagiair plus klantdossiers.",
    accentDotClass: "bg-sky-500",
  },
  {
    username: "partner",
    password: "Demo-Partner-2026!",
    roleLabel: "Partner",
    shortLabel: "Partner",
    personName: "Mr. Karin van der Berg",
    initials: "KB",
    level: 3,
    visibleCount: 50,
    totalCount: 50,
    description: "Alle 50 documenten inclusief salarissen en M&A.",
    accentDotClass: "bg-rose-500",
  },
];

export const TOTAL_DEMO_DOCUMENTS = 50;

export const CATEGORY_LABELS_NL: Record<string, string> = {
  hr: "HR",
  salarissen: "Salarissen",
  klantdossier: "Klantdossiers",
  btw: "BTW",
  contracten: "Contracten",
  notulen: "Notulen",
  algemeen: "Algemeen",
};

export function accessLevelLabelNl(level: number): string {
  if (level <= 1) return "Stagiair+";
  if (level === 2) return "Accountant+";
  return "Partner";
}

export function accessLevelShortNl(level: number): string {
  if (level <= 1) return "L1";
  if (level === 2) return "L2";
  return "L3";
}

export function accessLevelBadgeClass(level: number): string {
  if (level <= 1) {
    return "border-neutral-200 bg-neutral-100 text-neutral-600 dark:border-white/[0.08] dark:bg-white/[0.05] dark:text-neutral-300";
  }
  if (level === 2) {
    return "border-neutral-200 bg-neutral-100 text-neutral-700 dark:border-white/[0.1] dark:bg-white/[0.06] dark:text-neutral-200";
  }
  return "border-neutral-300 bg-neutral-200/70 text-neutral-800 dark:border-white/[0.14] dark:bg-white/[0.1] dark:text-neutral-100";
}

export function fileTypeBadgeClass(_fileType: string): string {
  return "text-neutral-500 dark:text-neutral-400";
}

export function personaByLevel(level: number): DemoPersona {
  if (level >= 3) return DEMO_PERSONAS[2];
  if (level === 2) return DEMO_PERSONAS[1];
  return DEMO_PERSONAS[0];
}
