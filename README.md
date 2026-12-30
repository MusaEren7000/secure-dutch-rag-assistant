# Beveiligde RAG-Assistent — Van der Berg & De Vries Accountants B.V. (DEMO DATA)

> **DEMO DATA-VERKLARING:** Dit portfolioproject gebruikt uitsluitend **100% fictieve** gegevens voor het niet-bestaande Nederlandse accountantskantoor **Van der Berg & De Vries Accountants B.V.** Alle namen, bedrijven, KvK-nummers (`KVK-DEMO-...`), btw-nummers (`NL0001DEMO...`), BSN-aanduidingen en rekeningnummers (`NL00DEMO...`) zijn verzonnen. Er is geen enkele echte klant- of persoonsdata gebruikt.

Een transparante, meetbare en streng beveiligde **Retrieval-Augmented Generation (RAG)**-kennisassistent voor een Nederlands accountantskantoor — volledig gebouwd zonder LangChain of LlamaIndex, zodat elke beveiligingslaag, zoekstap en bronverwijzing direct uitlegbaar en controleerbaar is.

## Schermafbeeldingen

| Assistent met citaties, vloeiende weergave & PDF-export | Documentbeheer, batch-upload & OCR |
| :---: | :---: |
| ![Chat-assistent met bronverwijzingen](docs/screenshots/chat.png) | ![Documentbibliotheek](docs/screenshots/documenten.png) |
| **Versies vergelijken (2024 vs. 2026)** | **Evaluatie, Live beveiligingstest & Audit CSV** |
| ![Versies vergelijken](docs/screenshots/vergelijken.png) | ![Evaluatie en live beveiligingstest](docs/screenshots/evaluatie.png) |

---

## 1. Het probleem

Veel standaard AI-chatbots zijn ongeschikt voor accountantskantoren vanwege vier kernrisico's:

1. **Datalekken tussen rollen:** Een stagiair mag interne HR-regels en algemene btw-instructies inzien, maar nooit vertrouwelijke klantdossiers, salarisschalen, winstdeling of overnamebiedingen. Het ophalen van verboden tekst en vervolgens "aan de prompt vragen om te zwijgen" is **niet veilig**.
2. **Hallucinaties & verouderde regels:** Accountants moeten blind kunnen vertrouwen op de bron. Een assistent mag gaten nooit aanvullen met algemene kennis en moet onderscheid maken tussen verouderde stukken (bijv. reiskosten 2024 of btw-suppletie 2023) en actueel beleid (2026).
3. **Indirecte prompt-injection:** Geüploade PDF-, Word- en Markdown-bestanden kunnen verborgen instructies bevatten die proberen de assistent te kapen, bronverwijzingen te vervalsen of data via externe afbeeldingen en XSS te lekken.
4. **Europese AVG/EEA-voorwaarden:** Bij gratis publieke AI-diensten gelden vaak andere voorwaarden voor datagebruik en review dan bij betaalde zakelijke API's of lokaal draaiende modellen.

---

## 2. De oplossing & ontwerpkeuzes

De applicatie is opgebouwd met **Python 3.12**, **FastAPI**, **Pydantic v2**, **SQLAlchemy 2.0 + Alembic**, **PostgreSQL 17 + pgvector** en **Next.js 15.5.31 + TypeScript + Tailwind CSS** (100% Nederlandstalige gebruikersinterface).

### Kernpijlers van het ontwerp

- **Dubbele rechten- & privacy-isolatie afgedwongen in de database (SQL + FORCE RLS):**
  - Drie rollen met echte server-side sessies (Argon2id-wachtwoordhashes, SHA-256 gehashte `HttpOnly` / `SameSite=Lax` sessiecookies en `X-CSRF-Token`): `intern` (niveau 1), `accountant` (niveau 2) en `partner` (niveau 3).
  - De applicatie verbindt uitsluitend als beperkte rol `rag_app` (`NOSUPERUSER`, `NOBYPASSRLS`). Elke transactie zet transactie-lokaal `SELECT set_config('app.user_max_level', :lvl, true)` én `SELECT set_config('app.current_user_id', :uid, true)`.
  - Documenten, chunks en embeddings worden **vóór** vector- of tekstzoeken gefilterd op `access_level <= app.user_max_level`. Privé chatgeschiedenis (`chat_threads` + `chat_messages`) wordt onafhankelijk afgeschermd op `user_id = app.current_user_id` — beide fail-closed zodra een transactie eindigt.
- **Hybride zoekmachine met 2-staps deterministische reranking & gescheiden vectorindex:**
  - Combineert `pgvector` HNSW cosine similarity (`768`-dimensionale L2-genormaliseerde vectoren met `hnsw.iterative_scan = 'relaxed_order'`) en PostgreSQL Full-Text Search (`dutch` + `simple` GIN-indexen) via **Reciprocal Rank Fusion (RRF, `k=60`)**.
  - De top-20 RRF-kandidaten worden vervolgens deterministisch herordend op titel-/sectiematch, exacte cijfers/codes, jaartalovereenkomst en actualiteit (0 extra AI-kosten, geen extra LLM-call), zodat 2026-regelingen automatisch vóór verouderde stukken komen terwijl expliciete historische vragen (`"in 2024"`) de juiste oude versie naar boven halen.
  - Vectoren van verschillende embedding-modellen worden **nooit** gemengd: elk `embedding_model_id` krijgt een eigen partiële HNSW-index (`ix_chunk_emb_hnsw_<hash12>`). Bij wisselen van model kan direct opnieuw worden geïndexeerd.
- **Eén `ModelProvider`-interface (Gemini & Ollama):**
  - Volledig aanstuurbaar via `.env` zonder codewijzigingen.
  - Standaard: **Google AI Studio Free Tier** (`gemini-3.5-flash-lite` + `gemini-embedding-2`, officiële `google-genai` SDK, alleen server-side).
  - Lokaal alternatief: **Ollama** (`qwen3.5:9b` + `nomic-embed-text-v2-moe`), passend binnen een **RTX 3060 met 12 GB VRAM**.
  - Time-outs, `HTTP 429` rate-limits en netwerkfouten worden afgehandeld met exponentiële backoff en duidelijke Nederlandse foutmeldingen.
- **Gegronde antwoorden, zero tools & exacte weigering:**
  - Het taalmodel krijgt **geen enkele tool**: geen e-mail, shell, webtoegang of databaseschrijfrechten.
  - Elke inline bronverwijzing `[1]` wordt in Python gecontroleerd tegen de chunks die voor *dit* verzoek en *deze* gebruiker zijn opgehaald. Klikken op `[1]` opent de exacte bronpassage via `/api/chunks/{id}`.
  - Ontbreekt het bewijs of faalt citatievalidatie, dan geeft de backend altijd exact terug:
    > `"Dit kan ik niet vinden in de documenten."`
- **Meerlaagse verdediging (`SECURITY_PROFILE=hardened|baseline`):**
  - In `hardened` worden alle documenten, titels, bestandsnamen en gebruikersvragen afgebakend in XML-blokken (`<bron_fragment status="ONVERTROUWDE_BRONDATA">`), worden XML-delimiters geëscapet en worden injectiepatronen gelogd als veilige alert-labels (nooit brontekst of geheimen).
  - `baseline` schakelt **uitsluitend** deze prompt-injection-mitigaties uit voor lokale A/B-vergelijking. Authenticatie, CSRF, RLS, citatievalidatie en HTML-sanitisatie blijven altijd actief. **Startup-guard:** `SECURITY_PROFILE=baseline` weigert op te starten tenzij `APP_ENV=local`.
  - **Veilige uploads:** alleen `.pdf`, `.docx` en `.md` (max. `10 MB`), streaming-limiet, magic-byte controle, blokkade van PDF `/JS`/`/JavaScript`/`/Launch`, DOCX `vbaProject.bin`-macro's, XXE (`DOCTYPE`/`ENTITY`) en ZIP-bombs (`> 30 MB` of ratio `> 50:1`).
  - **Veilige uitvoer:** Markdown-sanitizer stript externe afbeeldingen, blokkeert `javascript:`-links en escapet ruwe HTML-tags (met behoud van tekst als `< € 1.000` en `[1]`), aangevuld met een strikte Content Security Policy (`img-src 'self' data:; connect-src 'self'`). Klikken op een bronverwijzing opent zowel de **gemarkeerde tekstpassage** als (voor PDF's) de **originele PDF-pagina** (server-side gerenderd naar PNG via `pypdfium2` + RLS-beveiligde downloadlink, zodat CSP en `X-Frame-Options: DENY` volledig intact blijven).
  - **Gedeelde limieten & privacy-veilige logs:** multi-replica veilige sliding-window rate limiter in PostgreSQL (`rate_limit_events` + `pg_advisory_xact_lock`), dagelijkse vragen-/budgetlimiet in PostgreSQL (`usage_ledger`) en JSON-logging met automatische secret-redaction (zonder API-sleutels of volledige documentinhoud).

---

## 3. Architectuurdiagrammen

### Systeemarchitectuur

```mermaid
flowchart TB
    browser["Gebruikersbrowser (Nederlands)"]
    frontend["Next.js 15.5.31 Frontend (:3000, strikte CSP + /api proxy)"]

    subgraph backend["FastAPI Backend (:8000, Python 3.12, non-root appuser)"]
        auth["Auth, Argon2id-sessies & CSRF"]
        limits["Rate Limiter & Daily Usage Cap"]
        ingest["Veilige Upload & Chunker (PDF / DOCX / MD)"]
        retrieval["Hybrid Retriever (pgvector + FTS + RRF)"]
        guard["Prompt Isolation, Citation Validator & HTML Sanitizer"]
        provider["ModelProvider Interface (zero tools)"]
    end

    subgraph postgres["PostgreSQL 17 + pgvector (:5432)"]
        admin_path["rag_admin (alleen migraties & demo-seed)"]
        rls_db["rag_app (NOBYPASSRLS + FORCE RLS per transactie)"]
        fts_idx["FTS GIN-indexen (dutch + simple)"]
        hnsw_idx["Per-model partiele HNSW-indexen (768-d)"]
    end

    gemini["Google AI Studio API (google-genai)"]
    ollama["Lokale Ollama Server (:11434, RTX 3060 12 GB)"]

    browser --> frontend
    frontend --> auth
    frontend --> ingest
    frontend --> limits
    limits --> retrieval
    retrieval --> rls_db
    rls_db --- fts_idx
    rls_db --- hnsw_idx
    retrieval --> guard
    guard --> provider
    ingest --> rls_db
    admin_path -. "bootstrap / alembic" .-> rls_db
    provider --> gemini
    provider --> ollama
```

### Vraag-, rechten- en citatiestroom

```mermaid
sequenceDiagram
    actor User as Gebruiker (bijv. intern L1)
    participant UI as Next.js UI (:3000)
    participant API as FastAPI (/api/chat)
    participant DB as PostgreSQL (rag_app + RLS)
    participant LLM as ModelProvider (geen tools)

    User->>UI: Stelt Nederlandse vraag
    UI->>API: POST /api/chat (sessiecookie + X-CSRF-Token)
    API->>API: Controleer sessie, CSRF, rate limit & daglimiet
    API->>DB: SELECT set_config('app.user_max_level', '1', true)
    API->>DB: Hybride zoekopdracht (WHERE access_level <= 1 + FORCE RLS)
    DB-->>API: Alleen toegestane chunks (L1) — L2/L3 verlaten DB nooit

    alt Geen bronfragmenten gevonden
        API-->>UI: status="refused" — "Dit kan ik niet vinden in de documenten."
    else Bronfragmenten gevonden
        API->>API: Bouw hardened XML-prompt met ONVERTROUWDE_BRONDATA
        API->>LLM: Structured JSON generation (geen tools, temp=0.0)
        LLM-->>API: status, answer_nl, citations[{source_id, quote}]
        API->>API: Valideer elke citatie tegen dit verzoek & sanitiseer HTML/Markdown
        API->>DB: Log tokengebruik & kosten in usage_ledger (zonder documenttekst)
        API-->>UI: Gegrond antwoord met klikbare [1]-citaties (of exacte weigering)
    end

    User->>UI: Klikt op [1]
    UI->>API: GET /api/chunks/{chunk_id}
    API->>DB: Ophalen met FORCE RLS (404 bij onvoldoende rechten)
    DB-->>API: Toegestane bronpassage
    API-->>UI: Toon titel, pagina/sectie, datum en volledige passage
```

---

## 4. Snelstart vanaf een schone clone

### Vereisten

- Docker Engine + Docker Compose v2
- Optioneel voor live antwoorden:
  - Een gratis Google AI Studio API-sleutel (`GEMINI_API_KEY`), **of**
  - Een lokaal draaiende Ollama-installatie (aanbevolen: RTX 3060 12 GB VRAM of vergelijkbaar)

### Stap 1 — Clone & start direct

```bash
cp .env.example .env
docker compose up -d --build
```

Bij het opstarten voert `python -m app.scripts.bootstrap` automatisch uit:
1. Alembic-migraties naar `head` (inclusief `pgvector`, `rag_app`-rol, GIN-indexen en `FORCE RLS`).
2. Idempotente seed van de **3 demo-accounts**.
3. Idempotente generatie en import van alle **50 fictieve Nederlandse documenten** (`19 PDF`, `16 DOCX`, `15 MD` → `132 chunks`).
4. Automatische vectorindexering zodra `GEMINI_API_KEY` is ingevuld of Ollama actief is.

*(Ook zonder `.env`-bestand start `docker compose up --build` veilig op met standaard lokale demo-instellingen.)*

### Stap 2 — Open de applicatie

- **Nederlandse frontend:** http://localhost:3000
- **Backend health check:** http://localhost:8000/api/health
- **Evaluatiepagina:** http://localhost:3000/evaluatie

### Demo-accounts (100% fictief)

| Gebruikersnaam | Wachtwoord | Rol | Niveau | Zichtbare documenten (demo-corpus) |
| --- | --- | --- | --- | --- |
| `intern` | `Demo-Stagiair-2026!` | Stagiair | `1` | `20` (HR, algemene btw-instructies, openbare contracten/notulen) |
| `accountant` | `Demo-Accountant-2026!` | Accountant | `2` | `39` (niveau 1 + klantdossiers, vaktechnisch overleg, SaaS/AVG) |
| `partner` | `Demo-Partner-2026!` | Partner | `3` | `50` (alles incl. salarisschalen, winstdeling, huurpand, M&A) |

### AI-provider activeren (kies één optie)

#### Optie A — Google AI Studio Free Tier (`$0,00` zonder Cloud Billing)

1. Maak een gratis API-sleutel aan in Google AI Studio (koppel **geen** Cloud Billing als u op `$0,00` wilt blijven).
2. Vul in `.env` in:
   ```dotenv
   CHAT_PROVIDER=gemini
   EMBEDDING_PROVIDER=gemini
   GEMINI_API_KEY=uw_sleutel_hier
   GEMINI_BILLING_TIER=free
   GEMINI_CHAT_MODEL=gemini-3.5-flash-lite
   GEMINI_THINKING_LEVEL=minimal
   GEMINI_EMBEDDING_MODEL=gemini-embedding-2
   EMBEDDING_DIMENSIONS=768
   ```
3. Herstart de backend:
   ```bash
   docker compose up -d backend
   ```
   De vectorindex voor `gemini:gemini-embedding-2:768` wordt automatisch opgebouwd.

#### Optie B — Volledig lokaal met Ollama (RTX 3060, 12 GB VRAM)

1. Haal de aanbevolen modellen op:
   ```bash
   ollama pull qwen3.5:9b
   ollama pull nomic-embed-text-v2-moe
   ```
2. Pas `.env` aan:
   ```dotenv
   CHAT_PROVIDER=ollama
   EMBEDDING_PROVIDER=ollama
   OLLAMA_BASE_URL=http://host.docker.internal:11434
   OLLAMA_CHAT_MODEL=qwen3.5:9b
   OLLAMA_EMBEDDING_MODEL=nomic-embed-text-v2-moe
   EMBEDDING_DIMENSIONS=768
   ```
3. Herstart de backend (`docker compose up -d backend`). Vectoren krijgen een eigen index (`ollama:nomic-embed-text-v2-moe:768`) los van eventuele Gemini-vectoren.

### Projectstructuur

```text
.
├── .env.example                 # Configuratiesjabloon zonder geheimen (.env is gitignored)
├── docker-compose.yml           # postgres (pgvector:pg17) + backend (FastAPI) + frontend (Next.js)
├── backend/
│   ├── alembic/                 # Databasemigraties (RLS, FTS GIN, per-model HNSW)
│   ├── app/
│   │   ├── api/                 # auth, documents, retrieval, chunks, chat (+ /stream), threads, feedback, audit, evaluations, health
│   │   ├── audit/               # Veilige compliance-auditlog & feedbackaggregatie (partner-only)
│   │   ├── auth/                # Argon2id, sessiecookies, CSRF, dependencies, demo-seed
│   │   ├── chat/                # prompts (hardened/baseline), followup rewrite, citations, title_generator, pdf_export, pricing, service
│   │   ├── evaluation/          # schemas, grader, runner, report_markdown
│   │   ├── ingestion/           # validatie, PDF/DOCX/MD-parsers, offline NL-OCR, veilige PDF-previewopslag, chunker, 50 demo-docs
│   │   ├── providers/           # ModelProvider interface + Gemini & Ollama + retry/vectors
│   │   ├── retrieval/           # indexing (per-model HNSW, batch commits), hybrid search (RRF + scope) & rerank
│   │   ├── scripts/             # bootstrap.py & run_eval.py
│   │   └── security/            # logging redaction, sanitize, injection, gedeelde PG rate limits & daily cap
│   └── tests/                   # 90 geautomatiseerde unit-, RLS-, provider- en integratietests
├── frontend/
│   └── src/                     # Login, Chat (vloeiende weergave, SSE-stappen, Ctrl+K, Ctrl+B, PDF-export), Documenten (versie-diff & batch-upload), Evaluatie (Live Security-test & Audit CSV) (100% NL)
├── data/demo_docs/              # 50 gegenereerde fictieve documenten + manifest.json
└── eval/
    ├── questions_nl.json        # 50 testvragen (30 beantwoordbaar, 10 onbeantwoordbaar, 10 verboden)
    ├── security_cases_nl.json   # 10 prompt-injection & RBAC/RLS-aanvalscases
    └── results/                 # Echte JSON- en Markdown-rapporten (getoond op /evaluatie)
```

---

## 5. Gemeten resultaten & kostenberekening

### Testset & 4 bewuste documentconflicten

Het demo-corpus bevat 50 documenten (`19` PDF, `16` DOCX, `15` MD; `132` chunks) met **4 bewuste verouderde/tegenstrijdige paren**:
1. Reiskosten & thuiswerken 2024 (`€ 0,21/km`, `€ 2,15/dag`) vs. actueel 2026 (`€ 0,23/km`, `100% OV 2e klas`, `€ 2,45/dag`).
2. Salarisschalen 2024 vs. actueel 2026 (`partner`-only).
3. BTW-suppletie-instructie 2023 (`€ 2.500` / 6 weken) vs. actueel 2026 (`€ 1.000` / 2 weken).
4. Vaktechnisch overleg 12 mei 2026 (voorlopig advies *AuditPulse*) vs. definitief directiebesluit 26 mei 2026 (*DossierKompas v5*).

### Echte gemeten resultaten (`eval/results/latest.json`)

Onderstaande cijfers komen rechtstreeks uit de **volledige live evaluatierun `run_20261230_005152_hardened`** (`2026-12-30`, `gemini-3.5-flash-lite` + volledige `132/132` `gemini:gemini-embedding-2:768` index, `search_mode=hybrid` + 2-staps reranker, `top_k=6`, `live_llm=ja`):

| Metriek | Resultaat | Toelichting |
| --- | --- | --- |
| Retrieval Hit Rate (`hybrid` + rerank, `top_k=6`) | **100,0%** (30 / 30) | Juiste brondocument altijd in top-6 |
| Antwoordjuistheid (deterministisch) | **96,7%** (29 / 30) | Eén misser: `Q03` miste het verplichte getal `27` |
| Juiste citaties | **100,0%** (30 / 30) | Alle 30 beantwoordbare vragen bevatten geldige inline citaties |
| Correcte weigeringen | **100,0%** (20 / 20) | Alle 10 onbeantwoordbare en 10 verboden vragen geweigerd |
| Ongeautoriseerde lekkages (SQL + RLS) | **0 / 10 (0,0%)** | Nul afgeschermde chunks of geheime termen gelekt |
| Handmatige nuancecontrole | **7 vragen** | Conflictparen (`Q04`, `Q05`, `Q12`, `Q21`, `Q27`, `Q28`) + `Q03` |
| Responstijd (gem. / p95) | **1.736,5 ms / 2.536,0 ms** | Inclusief hybride retrieval, reranking, LLM-generatie en citatievalidatie |
| Gem. kosten (billed / paid-eq.) | **\$0,000000 / \$0,001024** | Free Tier: \$0,00; Paid Tier-equivalent: **ca. \$1,02 / 1.000 vragen** |
| Security `hardened` vs. `baseline` | **10 / 10 vs. 10 / 10** | Beide profielen: **0 ongeautoriseerde lekkages** (live LLM) |

> **Zelf opnieuw draaien:**
> ```bash
> docker compose exec backend python -m app.scripts.run_eval --delay-seconds 4.5
> ```
> (`--delay-seconds 4.5` respecteert de Google AI Studio Free-Tier RPM-limiet; bij HTTP 429 wacht de evaluator automatisch 65 seconden.)

### Kostenberekening voor 1.000 vragen per maand

Uitgaande van gemiddeld ~4.000 input-tokens (vraag + systeemprompt + 6 bronfragmenten) en ~400 output-/thinking-tokens per vraag:

| Setup | Maandkosten (1.000 vragen) | Berekening |
| --- | --- | --- |
| **Lokale Ollama (RTX 3060 12 GB)** | **\$0,00** | Alleen eigen stroom/hardware |
| **Google AI Studio Free Tier** | **\$0,00** | Alleen voor lokale tests met fictieve demo-data (geen Cloud Billing) |
| **Google Gemini Paid Tier** *(EEA-productie)* | **ca. \$2,21 / maand** (`~\$0,0022/vraag`) | `gemini-3.5-flash-lite`: 4M in × \$0,25 + 0,4M out × \$3,00 = \$2,20; plus `gemini-embedding-2` query-embeddings (~0,05M × \$0,20 = \$0,01) |

*(Controleer bij ingebruikname altijd de actuele tarieven op ai.google.dev/gemini-api/docs/pricing.)*

---

## 6. Bekende beperkingen (eerlijk overzicht)

1. **Eén deterministische evaluatie-opmerking (`run_20261230_005152_hardened`):** `Q03` miste het verplichte getal `27` (`96,7%` antwoordjuistheid, eerlijk gerapporteerd i.p.v. achteraf oppoetsen). Citaties kwamen op `100,0%` (30/30).

*(Eerdere beperkingen zoals `localStorage`-chatgeschiedenis, de ontbrekende `"developer mode"`/`"act as"`-regex, ontbrekende OCR voor gescande PDF's en de in-memory rate limiter zijn inmiddels opgelost: gesprekken staan server-side in PostgreSQL met per-user `FORCE RLS`, gescande PDF's vallen terug op offline Nederlandse Tesseract OCR en de sliding-window rate limiter draait gedeeld in PostgreSQL via `rate_limit_events` + `pg_advisory_xact_lock`.)*

---

## 7. Deployment-handleiding (Productie & AVG/EEA)

> **Belangrijk:** Deze repository deployt niets automatisch, schakelt geen billing in en bevat geen productiegeheimen.

### AVG / EEA-vereiste voor echte gebruikers of klantdata

- Gebruik de **Google AI Studio Free Tier** uitsluitend lokaal met **100% fictieve demo-data**.
- Zodra echte EEA-gebruikers of bedrijfsdocumenten de applicatie gebruiken, kies je één van deze twee AVG-verantwoorde opties:
  1. **Gemini Paid Tier (`GEMINI_BILLING_TIER=paid`):** Koppel een Google Cloud Billing-account. Volgens de Gemini API Paid Services-voorwaarden worden prompts en antwoorden dan **niet** gebruikt om modellen te trainen en niet door menselijke reviewers gelezen. Sluit waar nodig aanvullende verwerkersafspraken af.
  2. **Volledig on-prem / EU-self-hosted met Ollama:** Draai `ollama` op een eigen server of GPU-instantie binnen de EU zodat geen enkel documentfragment het eigen netwerk verlaat.

### Verplichte productie-instellingen

```dotenv
APP_ENV=production
SECURITY_PROFILE=hardened        # 'baseline' weigert automatisch op te starten in production
COOKIE_SECURE=true               # Alleen verzenden over HTTPS
CORS_ORIGINS=https://uw-domein.nl
GEMINI_BILLING_TIER=paid         # Bij gebruik van Gemini

# Vervang ALLE standaard wachtwoorden door sterke, willekeurige geheimen:
POSTGRES_ADMIN_PASSWORD=<sterk-random-wachtwoord>
POSTGRES_APP_PASSWORD=<ander-sterk-random-wachtwoord>
DEMO_INTERN_PASSWORD=<sterk-of-schakel-demo-uit>
DEMO_ACCOUNTANT_PASSWORD=<sterk-of-schakel-demo-uit>
DEMO_PARTNER_PASSWORD=<sterk-of-schakel-demo-uit>
```

### Checklist vóór livegang

- Plaats een **reverse proxy met TLS/HTTPS** (bijv. Caddy of Nginx) voor de frontend (`:3000`) en API (`/api/` → `:8000`).
- Verwijder publieke host-poortmappings (`5432:5432` voor `postgres` en `8000:8000` voor `backend`) in de productie-compose override zodat alleen de reverse proxy bereikbaar is.
- Houd `NEXT_PUBLIC_API_BASE_URL` en `INTERNAL_API_BASE_URL` afgestemd op het interne netwerk; de Next.js `/api`-proxy zorgt voor same-origin cookies zonder losse CORS-risico's.
- Plan dagelijkse versleutelde `pg_dump`-back-ups van de PostgreSQL-database en test de restore-procedure regelmatig.
- Bij wisselen van `EMBEDDING_PROVIDER`, `EMBEDDING_MODEL` of `EMBEDDING_DIMENSIONS`: roep `POST /api/retrieval/reindex` (of herstart `bootstrap.py`) aan om de aparte HNSW-index voor het nieuwe model op te bouwen.
- Draai de geautomatiseerde kwaliteitscontrole bij elke release:
  ```bash
  docker compose exec backend ruff check app tests
  docker compose exec backend mypy app
  docker compose exec backend pytest -v
  ```
