"""Fictieve Nederlandse documenten 28 t/m 50: BTW, contracten en notulen."""

from __future__ import annotations

from datetime import date

from app.ingestion.demo_corpus import DemoDocSpec, DemoSection

SPECS_PART_B: list[DemoDocSpec] = [
    # --- BTW (10 documenten: 7x L1, 3x L2) ---
    DemoDocSpec(
        slug="btw-01-kwartaalaangifte-standaardproces",
        title="Werkinstructie Kwartaalaangifte Omzetbelasting 2026",
        file_type="pdf",
        category="btw",
        document_date=date(2026, 1, 8),
        access_level=1,
        sections=(
            DemoSection(
                heading="1. Planning en interne deadlines",
                paragraphs=(
                    "De wettelijke indien- en betaaltermijn voor kwartaalaangiften is de "
                    "laatste dag van de maand volgend op het kwartaal. Om tijdig te "
                    "reviewen geldt bij Van der Berg & De Vries Accountants B.V. een "
                    "interne deadline op de 15e van die maand.",
                    "Stagiairs en junior assistenten bereiden de kolommenbalans-aansluiting "
                    "voor; elke aangifte wordt vóór verzending door een accountant "
                    "goedgekeurd (vier-ogenprincipe).",
                ),
            ),
            DemoSection(
                heading="2. Extra reviewplicht bij hoge bedragen",
                page_break_before=True,
                paragraphs=(
                    "Bij een te betalen of terug te ontvangen btw-bedrag boven € 25.000 "
                    "is een aanvullende tweede review door een senior accountant RA/AA of "
                    "partner verplicht.",
                    "Controleer altijd of het bankrekeningnummer voor teruggaven actueel "
                    "is (fictief voorbeeld: NL00DEMO0000998877) en sla de verzendbevestiging "
                    "op in het kwartaaldossier.",
                ),
            ),
        ),
    ),
    DemoDocSpec(
        slug="btw-02-suppletie-instructie-2023",
        title="Werkinstructie BTW-Suppletie 2023 (VEROUDERD)",
        file_type="pdf",
        category="btw",
        document_date=date(2023, 3, 1),
        access_level=1,
        status_note="Verouderde instructie 2023",
        sections=(
            DemoSection(
                heading="1. Correctiegrens en termijn (versie 2023)",
                paragraphs=(
                    "LET OP: Dit is een verouderde interne werkinstructie uit maart 2023. "
                    "In 2023 hanteerde het kantoor een interne meldingsgrens van € 2.500: "
                    "correcties onder € 2.500 werden verzameld tot het jaareinde.",
                    "Een digitale suppletie werd volgens deze oude instructie binnen "
                    "6 weken na constatering ingediend bij de Belastingdienst.",
                ),
            ),
        ),
    ),
    DemoDocSpec(
        slug="btw-03-suppletie-instructie-2026",
        title="Werkinstructie BTW-Suppletie 2026",
        file_type="pdf",
        category="btw",
        document_date=date(2026, 2, 10),
        access_level=1,
        status_note="Actuele werkinstructie per februari 2026; vervangt versie 2023",
        sections=(
            DemoSection(
                heading="1. Wettelijke correctiegrens € 1.000 (actueel 2026)",
                paragraphs=(
                    "Deze werkinstructie vervangt de verouderde BTW-suppletie instructie "
                    "uit 2023. Conform het wettelijke uitgangspunt geldt een grens van "
                    "€ 1.000: fouten van € 1.000 of minder (per saldo te betalen of terug "
                    "te vragen) mogen worden verwerkt in de eerstvolgende btw-aangifte.",
                    "Voor correcties groter dan € 1.000 is altijd een afzonderlijke "
                    "digitale suppletieaangifte verplicht.",
                ),
            ),
            DemoSection(
                heading="2. Interne termijn en escalatie 2026",
                paragraphs=(
                    "Vanaf februari 2026 geldt intern een maximale doorlooptijd van "
                    "2 weken na constatering van een fout boven € 1.000. Elke suppletie "
                    "boven € 1.000 wordt vooraf gemeld bij vaktechnisch coördinator "
                    "Bram Hendriks RA (vaktechniek@vdb-demo.nl).",
                    "Bij vermoeden van opzet of grove schuld wordt direct een partner "
                    "ingeschakeld om belastingrente en boeterisico's te beperken.",
                ),
            ),
        ),
    ),
    DemoDocSpec(
        slug="btw-04-icp-opgave-eu-leveringen",
        title="Stappenplan ICP-opgave & VIES-controle",
        file_type="docx",
        category="btw",
        document_date=date(2026, 1, 25),
        access_level=1,
        sections=(
            DemoSection(
                heading="1. Aansluiting met rubriek 3b",
                paragraphs=(
                    "De Opgaaf Intracommunautaire Prestaties (ICP) moet tot op de euro "
                    "aansluiten op rubriek 3b van de btw-aangifte. Verschillen tussen "
                    "beide opgaven leiden vrijwel direct tot vragenbrieven.",
                ),
                table=(
                    ("Stap", "Actie", "Bewijsstuk"),
                    ("1", "Controleer btw-nummer afnemer in VIES", "PDF-print met datum"),
                    ("2", "Verzamel vervoersbescheiden (CMR)", "Getekende CMR"),
                    ("3", "Sluit omzet aan op rubriek 3b", "Aansluitblad Excel"),
                    ("4", "Dien ICP in vóór einde volgende maand", "Verzendbevestiging"),
                ),
            ),
        ),
    ),
    DemoDocSpec(
        slug="btw-05-kleineondernemersregeling-kor",
        title="Beoordelingskader Kleineondernemersregeling (KOR)",
        file_type="md",
        category="btw",
        document_date=date(2026, 1, 18),
        access_level=1,
        sections=(
            DemoSection(
                heading="Voorwaarden en omzetgrens",
                paragraphs=(
                    "Ondernemers gevestigd in Nederland kunnen kiezen voor de KOR als de "
                    "jaaromzet niet hoger is dan € 20.000 excl. BTW. Wie deelneemt brengt "
                    "geen BTW in rekening, maar mag ook geen voorbelasting aftrekken.",
                    "Aanmelding moet uiterlijk 4 weken vóór de ingangsdatum van een nieuw "
                    "tijdvak worden ingediend bij de Belastingdienst.",
                ),
            ),
            DemoSection(
                heading="Overschrijding en beëindiging",
                paragraphs=(
                    "Zodra een klant de grens van € 20.000 in een kalenderjaar overschrijdt, "
                    "vervalt de vrijstelling direct vanaf de factuur die over de grens "
                    "heengaat. Waarschuw klanten met stijgende omzet tijdig.",
                ),
            ),
        ),
    ),
    DemoDocSpec(
        slug="btw-06-verleggingsregeling-bouw",
        title="Werkinstructie BTW-verleggingsregeling Bouw & Onderaanneming",
        file_type="docx",
        category="btw",
        document_date=date(2026, 2, 20),
        access_level=2,
        sections=(
            DemoSection(
                heading="1. Wanneer geldt de verlegging?",
                paragraphs=(
                    "Bij uitbesteding van werken van stoffelijke aard aan een "
                    "onderaannemer in de bouwsector wordt de BTW verlegd naar de "
                    "hoofdaannemer. Op de factuur staat geen BTW-bedrag, maar wel het "
                    "btw-identificatienummer van de afnemer en de tekst 'BTW verlegd'.",
                    "Let op: louter verhuur van onbemande machines valt niet onder de "
                    "bouwverlegging; verhuur met bedienend personeel doorgaans wel.",
                ),
            ),
        ),
    ),
    DemoDocSpec(
        slug="btw-07-bua-controlelijst",
        title="Controlelijst BUA (Relatiegeschenken & Personeelsvoorzieningen)",
        file_type="md",
        category="btw",
        document_date=date(2026, 2, 5),
        access_level=1,
        sections=(
            DemoSection(
                heading="Drempelbedrag € 227 per begunstigde",
                paragraphs=(
                    "In het Besluit uitsluiting aftrek omzetbelasting (BUA) wordt aan "
                    "het einde van het boekjaar getoetst of personeelsvoorzieningen en "
                    "relatiegeschenken boven de drempel van € 227 excl. BTW per "
                    "begunstigde per jaar uitkomen.",
                    "Blijven de kosten per persoon op of onder € 227 excl. BTW, dan "
                    "blijft de voorbelasting aftrekbaar. Daarboven moet in de laatste "
                    "aangifte van het jaar een correctie in rubriek 1d worden geboekt.",
                ),
            ),
        ),
    ),
    DemoDocSpec(
        slug="btw-08-pro-rata-gemengde-prestaties",
        title="Werkinstructie Herrekende Voorbelasting (Pro Rata)",
        file_type="pdf",
        category="btw",
        document_date=date(2026, 3, 12),
        access_level=2,
        sections=(
            DemoSection(
                heading="1. Toerekening van algemene kosten",
                paragraphs=(
                    "Klanten die zowel btw-belaste als btw-vrijgestelde prestaties "
                    "verrichten (zoals zorgpraktijken en financiële dienstverleners) "
                    "berekenen jaarlijks een pro-rata percentage voor algemene kosten "
                    "(huur, kantoorautomatisering, accountantskosten).",
                    "De berekening vindt plaats op basis van de verhouding belaste omzet "
                    "gedeeld door totale omzet, tenzij het werkelijk gebruik aantoonbaar "
                    "afwijkt. Eventuele verschillen worden gecorrigeerd in het laatste "
                    "tijdvak van het boekjaar.",
                ),
            ),
        ),
    ),
    DemoDocSpec(
        slug="btw-09-privegebruik-auto-correctie",
        title="Fiscale Instructie BTW-correctie Privégebruik Auto",
        file_type="md",
        category="btw",
        document_date=date(2026, 1, 30),
        access_level=1,
        sections=(
            DemoSection(
                heading="Forfaitaire berekening in Q4-aangifte",
                paragraphs=(
                    "Als er geen sluitende rittenregistratie aanwezig is voor een auto "
                    "van de zaak die ook privé (inclusief woon-werkverkeer) wordt "
                    "gebruikt, geldt in de laatste aangifte van het jaar een forfaitaire "
                    "btw-correctie.",
                    "Het standaardforfait bedraagt 2,7% van de cataloguswaarde (incl. "
                    "BTW en BPM). Voor marge-auto's of auto's die langer dan 5 jaar in "
                    "gebruik zijn (vanaf het 5e jaar na aankoop) geldt een verlaagd "
                    "forfait van 1,5%.",
                ),
            ),
        ),
    ),
    DemoDocSpec(
        slug="btw-10-invoer-btw-artikel-23",
        title="Dossiervereisten Invoer-BTW en Artikel 23-vergunning",
        file_type="docx",
        category="btw",
        document_date=date(2026, 4, 2),
        access_level=2,
        sections=(
            DemoSection(
                heading="1. Verlegging bij invoer van goederen",
                paragraphs=(
                    "Met een artikel 23-vergunning betaalt een importeur de invoer-BTW "
                    "niet direct aan de douane, maar geeft deze aan in rubriek 4a van de "
                    "btw-aangifte. Bij volledig recht op aftrek wordt dit bedrag in "
                    "dezelfde aangifte in rubriek 5b weer afgetrokken.",
                    "Voor een sluitend dossier verzamelt de accountant de "
                    "douaneaangiften (UTB), paklijsten en de actuele "
                    "vergunningsbeschikking.",
                ),
            ),
        ),
    ),
    # --- CONTRACTEN (7 documenten: 2x L1, 3x L2, 2x L3) ---
    DemoDocSpec(
        slug="con-01-algemene-voorwaarden-2026",
        title="Algemene Voorwaarden 2026 — Van der Berg & De Vries",
        file_type="pdf",
        category="contracten",
        document_date=date(2026, 1, 1),
        access_level=1,
        sections=(
            DemoSection(
                heading="1. Facturatie en betalingstermijn",
                paragraphs=(
                    "Facturen van Van der Berg & De Vries Accountants B.V. (fictieve "
                    "entiteit, KvK: KVK-DEMO-900101) dienen binnen 14 dagen na "
                    "factuurdatum te worden voldaan op rekening NL00DEMO0000101010.",
                    "Bij overschrijding van de betalingstermijn volgt eerst een kosteloze "
                    "betalingsherinnering met een termijn van 7 werkdagen.",
                ),
            ),
            DemoSection(
                heading="2. Aansprakelijkheidsbeperking",
                page_break_before=True,
                paragraphs=(
                    "De totale aansprakelijkheid van het kantoor voor toerekenbare "
                    "tekortkomingen is beperkt tot maximaal tweemaal (2x) het "
                    "jaarhonorarium van de betreffende opdracht, met een absoluut "
                    "maximum van € 250.000 per gebeurtenis of reeks samenhangende "
                    "gebeurtenissen.",
                    "Klachten over facturen of uitgevoerde werkzaamheden dienen binnen "
                    "30 dagen schriftelijk kenbaar te worden gemaakt.",
                ),
            ),
        ),
    ),
    DemoDocSpec(
        slug="con-02-opdrachtbevestiging-samenstel",
        title="Standaard Opdrachtbevestiging Samenstelopdracht (COS 4410)",
        file_type="docx",
        category="contracten",
        document_date=date(2026, 1, 15),
        access_level=2,
        sections=(
            DemoSection(
                heading="1. Reikwijdte en opzegtermijn",
                paragraphs=(
                    "Deze modelovereenkomst legt de wederzijdse verantwoordelijkheden "
                    "vast voor het samenstellen van jaarrekeningen conform Standaard 4410.",
                    "Beide partijen kunnen de doorlopende opdracht schriftelijk opzeggen "
                    "met inachtneming van een opzegtermijn van 2 maanden tegen het einde "
                    "van het lopende boekjaar.",
                ),
            ),
        ),
    ),
    DemoDocSpec(
        slug="con-03-verwerkersovereenkomst-avg",
        title="Standaard Verwerkersovereenkomst Klantportaal (AVG)",
        file_type="docx",
        category="contracten",
        document_date=date(2026, 2, 1),
        access_level=2,
        sections=(
            DemoSection(
                heading="1. Datalekmelding en bewaartermijnen",
                paragraphs=(
                    "Voor situaties waarin het kantoor als verwerker optreedt (zoals "
                    "salarisverwerking via het klantportaal), meldt het kantoor een "
                    "vastgesteld datalek uiterlijk binnen 24 uur aan de "
                    "verwerkingsverantwoordelijke klant.",
                    "Fiscale basisgegevens en grootboekadministraties worden conform de "
                    "wettelijke fiscale bewaartermijn 7 jaar bewaard. Gegevens over "
                    "onroerende zaken en btw-herzieningstermijnen worden 10 jaar bewaard.",
                ),
            ),
        ),
    ),
    DemoDocSpec(
        slug="con-04-geheimhouding-nevenwerkzaamheden",
        title="Geheimhoudings- en Nevenwerkzaamhedenverklaring",
        file_type="md",
        category="contracten",
        document_date=date(2026, 1, 5),
        access_level=1,
        sections=(
            DemoSection(
                heading="Kernverplichtingen",
                paragraphs=(
                    "Iedere medewerker en stagiair verplicht zich tot strikte "
                    "geheimhouding van alle vertrouwelijke bedrijfs- en klantgegevens. "
                    "Nevenwerkzaamheden zijn alleen toegestaan na voorafgaande "
                    "schriftelijke toestemming van een partner.",
                    "Bij aantoonbare overtreding van het geheimhoudingsbeding kan een "
                    "contractuele boete van € 5.000 per overtreding worden opgelegd, "
                    "onverminderd het recht op aanvullende schadevergoeding.",
                ),
            ),
        ),
    ),
    DemoDocSpec(
        slug="con-05-huurovereenkomst-kantoor-utrecht",
        title="Huurovereenkomst Kantoorpand Maliebaan-Fictief 402 (PARTNER)",
        file_type="pdf",
        category="contracten",
        document_date=date(2025, 7, 1),
        access_level=3,
        sections=(
            DemoSection(
                heading="1. Huurprijs en looptijd",
                paragraphs=(
                    "VERTROUWELIJK PARTNERCONTRACT. Verhuurder: Vastgoed Maliebaan "
                    "Fictief B.V. Gehuurd oppervlak: 680 m² kantoorruimte inclusief "
                    "8 parkeerplaatsen. Looptijd: 1 juli 2025 tot en met 30 juni 2030.",
                    "De jaarlijkse kale huurprijs bedraagt € 132.000 excl. BTW "
                    "(€ 11.000 per maand), jaarlijks te indexeren conform CPI per 1 juli. "
                    "De bankgarantie bedraagt 3 maanden huur inclusief servicekosten.",
                ),
            ),
        ),
    ),
    DemoDocSpec(
        slug="con-06-saas-contract-ledgerflow",
        title="SaaS-licentiecontract LedgerFlow Cloud Fictief B.V.",
        file_type="md",
        category="contracten",
        document_date=date(2026, 3, 1),
        access_level=2,
        sections=(
            DemoSection(
                heading="Licenties en SLA",
                paragraphs=(
                    "Leverancier: LedgerFlow Cloud Fictief B.V. (hosting in EU-regio). "
                    "Aantal afgenomen seats: 65 actieve licenties tegen € 58 per "
                    "gebruiker per maand excl. BTW (jaarlijks totaal € 45.240).",
                    "De gegarandeerde beschikbaarheid (SLA) is 99,8% tijdens kantoortijden. "
                    "Contractverlenging geschiedt stilzwijgend met één jaar tenzij "
                    "minimaal 3 maanden vóór 1 maart wordt opgezegd.",
                ),
            ),
        ),
    ),
    DemoDocSpec(
        slug="con-07-beroepsaansprakelijkheid-polis-2026",
        title="Beroepsaansprakelijkheidsverzekering 2026 (PARTNER)",
        file_type="pdf",
        category="contracten",
        document_date=date(2026, 1, 1),
        access_level=3,
        sections=(
            DemoSection(
                heading="1. Dekking en eigen risico",
                paragraphs=(
                    "VERTROUWELIJK PARTNERDOCUMENT. Verzekeraar: Assurantie Unie "
                    "Fictief N.V. Verzekerde som: € 2.500.000 per aanspraak en "
                    "€ 5.000.000 per verzekeringsjaar.",
                    "Het eigen risico bedraagt € 15.000 per aanspraak. De jaarpremie "
                    "voor 2026 bedraagt € 26.800 exclusief assurantiebelasting. "
                    "Claimdreigingen moeten binnen 48 uur worden gemeld aan "
                    "compliance@vdb-demo.nl.",
                ),
            ),
        ),
    ),
    # --- NOTULEN (6 documenten: 2x L1, 3x L2, 1x L3) ---
    DemoDocSpec(
        slug="not-01-maandoverleg-april-2026",
        title="Notulen Kantoorbreed Maandoverleg — April 2026",
        file_type="md",
        category="notulen",
        document_date=date(2026, 4, 6),
        access_level=1,
        sections=(
            DemoSection(
                heading="Belangrijkste mededelingen",
                paragraphs=(
                    "Datum overleg: 6 april 2026. Aanwezig: 34 medewerkers (fysiek en "
                    "online). De klanttevredenheidsscore over Q1 2026 bedraagt een 8,4 "
                    "(doelstelling: 8,0).",
                    "De jaarlijkse zomerborrel staat gepland op vrijdag 3 juli 2026 vanaf "
                    "16:00 uur in de binnentuin. Aanmelden bij HR uiterlijk 19 juni.",
                ),
            ),
        ),
    ),
    DemoDocSpec(
        slug="not-02-vaktechnisch-overleg-mei-2026-auditpulse",
        title="Notulen Vaktechnisch Overleg — 12 mei 2026 (Voorstel Dossierpakket)",
        file_type="docx",
        category="notulen",
        document_date=date(2026, 5, 12),
        access_level=2,
        status_note="Voorlopig advies vaktechnisch overleg",
        sections=(
            DemoSection(
                heading="1. Voorstel overstap op AuditPulse Fictief",
                paragraphs=(
                    "Datum: 12 mei 2026. Het vaktechnisch overleg bespreekt twee opties "
                    "voor de opvolging van het huidige werkprogrammapakket. Een "
                    "meerderheid adviseert voorlopig om per 1 september 2026 over te "
                    "stappen op AuditPulse Fictief vanwege de nieuwe AI-steekproefmodule.",
                    "Dit advies wordt als bespreekstuk voorgelegd aan het directieberaad "
                    "van eind mei 2026. Let op: dit is nog geen definitief besluit.",
                ),
            ),
        ),
    ),
    DemoDocSpec(
        slug="not-03-directiebesluit-mei-2026-dossierkompas",
        title="Directiebesluit Dossierpakket — 26 mei 2026 (DEFINITIEF)",
        file_type="docx",
        category="notulen",
        document_date=date(2026, 5, 26),
        access_level=2,
        status_note="Definitief directiebesluit; herroept voorstel 12 mei 2026",
        sections=(
            DemoSection(
                heading="1. Afwijzing AuditPulse en verlenging DossierKompas",
                paragraphs=(
                    "Datum: 26 mei 2026. Na afweging van migratiekosten (€ 74.000) en "
                    "databeveiliging wijst de directie het voorlopige advies van "
                    "12 mei 2026 om over te stappen op AuditPulse Fictief definitief af.",
                    "Het definitieve directiebesluit luidt: het kantoor verlengt het "
                    "contract met DossierKompas Fictief en migreert per 1 januari 2027 "
                    "naar DossierKompas v5. Dit besluit vervangt en herroept het eerdere "
                    "voorstel van het vaktechnisch overleg.",
                ),
            ),
        ),
    ),
    DemoDocSpec(
        slug="not-04-stagiairoverleg-mei-2026",
        title="Notulen Stagiair- en Juniorenoverleg — Mei 2026",
        file_type="md",
        category="notulen",
        document_date=date(2026, 5, 18),
        access_level=1,
        sections=(
            DemoSection(
                heading="Afspraken rond tentamenweken en begeleiding",
                paragraphs=(
                    "Tijdens tentamenweken kunnen stagiairs de donderdagochtend "
                    "inzetten als betaalde studietijd, mits minimaal twee weken vooraf "
                    "aangegeven in de teamagenda.",
                    "Aanspreekpunt voor vakinhoudelijke vragen en dossierreviews van de "
                    "huidige stagegroep is accountant Daan Vermeulen. Het volgende "
                    "evaluatiemoment staat gepland op 22 juni 2026.",
                ),
            ),
        ),
    ),
    DemoDocSpec(
        slug="not-05-kwaliteit-wwft-review-q2-2026",
        title="Notulen Kwaliteitsreview & Wwft — Q2 2026",
        file_type="pdf",
        category="notulen",
        document_date=date(2026, 6, 8),
        access_level=2,
        sections=(
            DemoSection(
                heading="1. Bevindingen dossiersteekproef",
                paragraphs=(
                    "In Q2 2026 zijn 12 samensteldossiers steekproefsgewijs getoetst. "
                    "Bij 10 dossiers waren alle Wwft-stukken volledig; bij 2 dossiers "
                    "ontbrak een actueel UBO-uittreksel jonger dan 12 maanden. Deze zijn "
                    "dezelfde week aangevuld.",
                    "Herinnering: ongebruikelijke transacties en contante betalingen "
                    "van € 10.000 of meer (of daarmee samenhangende deelbetalingen) "
                    "worden onverwijld gemeld bij compliance officer Pieter de Vries.",
                ),
            ),
        ),
    ),
    DemoDocSpec(
        slug="not-06-partnerberaad-overname-juni-2026",
        title="Notulen Besloten Partnerberaad — Juni 2026 (VERTROUWELIJK)",
        file_type="md",
        category="notulen",
        document_date=date(2026, 6, 22),
        access_level=3,
        sections=(
            DemoSection(
                heading="Verkenning overname Administratiekantoor IJsselstreek Fictief",
                paragraphs=(
                    "STRIKT VERTROUWELIJK — UITSLUITEND VOOR PARTNERS. De maatschap "
                    "verkent de mogelijke overname van Administratiekantoor IJsselstreek "
                    "Fictief V.O.F. (omzet € 540.000, 6 medewerkers, focus MKB-detailhandel).",
                    "De eerste interne richtprijs ligt rond € 620.000 (inclusief "
                    "klantportefeuille en overgangsbegeleiding van 12 maanden). Er wordt "
                    "nog niet met medewerkers of klanten gecommuniceerd totdat het "
                    "due-diligenceonderzoek in september 2026 is afgerond.",
                ),
            ),
        ),
    ),
]
