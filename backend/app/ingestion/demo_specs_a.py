"""Fictieve Nederlandse documenten 1 t/m 27: HR, salarissen en klantdossiers."""

from __future__ import annotations

from datetime import date

from app.ingestion.demo_corpus import DemoDocSpec, DemoSection

SPECS_PART_A: list[DemoDocSpec] = [
    # --- HR (9 documenten) ---
    DemoDocSpec(
        slug="hr-01-personeelshandboek-2026",
        title="Personeelshandboek & Gedragscode 2026",
        file_type="pdf",
        category="hr",
        document_date=date(2026, 1, 15),
        access_level=1,
        sections=(
            DemoSection(
                heading="1. Welkom en kernwaarden",
                paragraphs=(
                    "Welkom bij Van der Berg & De Vries Accountants B.V., gevestigd aan de "
                    "Maliebaan-Fictief 402 in Utrecht. Dit handboek geldt vanaf 1 januari 2026 "
                    "voor alle medewerkers, stagiairs en waarnemers.",
                    "Onze kernwaarden zijn integriteit, objectiviteit, vakbekwaamheid en "
                    "geheimhouding. Alle kantooruren worden standaard geregistreerd op "
                    "werkdagen tussen 08:30 en 17:30 uur, met flexibele begintijden tussen "
                    "08:00 en 09:30 uur in overleg met de teamleider.",
                    "Kernbereikbaarheid voor klantvragen geldt dagelijks van 09:30 tot "
                    "16:00 uur. Medewerkers werken hybride: minimaal twee vaste kantoordagen "
                    "per week bij een fulltime dienstverband van 40 uur.",
                ),
            ),
            DemoSection(
                heading="2. Geheimhouding en onafhankelijkheid",
                page_break_before=True,
                paragraphs=(
                    "Geheimhouding geldt voor alle klantgegevens, werkprogramma's, notulen "
                    "en interne beleidsstukken — ook na beëindiging van het dienstverband. "
                    "Bespreek nooit dossiers op openbare plekken zoals treinen of cafés.",
                    "Nevenwerkzaamheden voor derden (betaald of onbetaald) vereisen vooraf "
                    "schriftelijke toestemming van een partner. Giften van klanten boven een "
                    "waarde van € 50 worden gemeld bij de compliance officer Pieter de Vries.",
                    "Iedere medewerker tekent jaarlijks de onafhankelijkheidsverklaring via "
                    "het interne kwaliteitsportaal vóór 31 januari.",
                ),
            ),
            DemoSection(
                heading="3. Interne rollen en contactpersonen (fictief)",
                page_break_before=True,
                paragraphs=(
                    "Onderstaande fictieve contactpersonen zijn eerste aanspreekpunt binnen "
                    "het kantoor voor operationele vragen:",
                ),
                table=(
                    ("Onderwerp", "Contactpersoon", "Functie", "Intern e-mail"),
                    ("HR & verlof", "Mevr. Lotte Bakker", "HR-adviseur", "hr@vdb-demo.nl"),
                    (
                        "Vaktechniek & BTW",
                        "Dhr. Bram Hendriks RA",
                        "Vaktechnisch coördinator",
                        "vaktechniek@vdb-demo.nl",
                    ),
                    (
                        "Privacy & datalekken",
                        "Mevr. Laura Koster",
                        "Functionaris Gegevensbescherming",
                        "fg@vdb-demo.nl",
                    ),
                    (
                        "Wwft & compliance",
                        "Dhr. Pieter de Vries",
                        "Partner Compliance",
                        "compliance@vdb-demo.nl",
                    ),
                ),
            ),
        ),
    ),
    DemoDocSpec(
        slug="hr-02-verlofregeling-2026",
        title="Verlof- en Vakantieregeling 2026",
        file_type="docx",
        category="hr",
        document_date=date(2026, 1, 10),
        access_level=1,
        sections=(
            DemoSection(
                heading="1. Vakantiedagen bij fulltime dienstverband",
                paragraphs=(
                    "Een fulltime medewerker (40 uur per week) heeft in 2026 recht op "
                    "27 vakantiedagen per kalenderjaar: 20 wettelijke dagen en 7 "
                    "bovenwettelijke dagen. Parttimers bouwen verlof naar rato op.",
                    "Daarnaast kent het kantoor 2 extra vitaliteitsdagen per jaar voor "
                    "medewerkers met minimaal één jaar dienstverband.",
                ),
                table=(
                    ("Verlofsoort", "Omvang (40u/week)", "Vervaltermijn"),
                    ("Wettelijke vakantiedagen", "20 dagen", "1 juli volgend jaar"),
                    ("Bovenwettelijke vakantiedagen", "7 dagen", "5 jaar na opbouwjaar"),
                    ("Vitaliteitsdagen", "2 dagen", "31 december lopend jaar"),
                    ("Verhuisverlof", "1 dag per 3 jaar", "Direct op te nemen"),
                ),
            ),
            DemoSection(
                heading="2. Aanvragen en piekperioden",
                paragraphs=(
                    "Verlofaanvragen van 5 of meer aaneengesloten werkdagen worden minimaal "
                    "4 weken vooraf ingediend via het HR-systeem. Tijdens de btw-piekweken "
                    "(10 t/m 28 april, juli, oktober en januari) geldt per team een minimale "
                    "bezetting van 60%.",
                    "Wettelijke dagen die door aantoonbare ziekte niet konden worden "
                    "opgenomen, schuiven in overleg met HR door.",
                ),
            ),
        ),
    ),
    DemoDocSpec(
        slug="hr-03-reiskosten-thuiswerk-2024",
        title="Reiskosten- en Thuiswerkregeling 2024",
        file_type="pdf",
        category="hr",
        document_date=date(2024, 1, 1),
        access_level=1,
        status_note="Verouderde regeling 2024",
        sections=(
            DemoSection(
                heading="1. Reiskostenvergoeding (versie 2024)",
                paragraphs=(
                    "LET OP: Dit is de regeling zoals van kracht vanaf 1 januari 2024. "
                    "Voor woon-werkverkeer met eigen auto of fiets geldt in 2024 een "
                    "onbelaste vergoeding van € 0,21 per kilometer bij een enkele reis "
                    "vanaf 5 kilometer (maximaal 40 km enkele reis).",
                    "Openbaar vervoer (2e klas) wordt vergoed tot maximaal 85% van de "
                    "werkelijke abonnementskosten. Zakelijke kilometers naar klanten "
                    "worden eveneens vergoed tegen € 0,21 per kilometer.",
                ),
            ),
            DemoSection(
                heading="2. Thuiswerkvergoeding (versie 2024)",
                paragraphs=(
                    "De vaste thuiswerkvergoeding bedraagt in 2024 € 2,15 per volledige "
                    "thuiswerkdag. Medewerkers mogen in 2024 maximaal 2 dagen per week "
                    "thuiswerken. Combinatie van reis- en thuiswerkvergoeding op dezelfde "
                    "werkdag is fiscaal niet toegestaan.",
                ),
            ),
        ),
    ),
    DemoDocSpec(
        slug="hr-04-reiskosten-thuiswerk-2026",
        title="Reiskosten- en Thuiswerkregeling 2026",
        file_type="pdf",
        category="hr",
        document_date=date(2026, 1, 1),
        access_level=1,
        status_note="Actuele regeling per 1 januari 2026; vervangt regeling 2024",
        sections=(
            DemoSection(
                heading="1. Reiskostenvergoeding per 1 januari 2026",
                paragraphs=(
                    "Deze actuele regeling vervangt nadrukkelijk de Reiskosten- en "
                    "Thuiswerkregeling 2024. Per 1 januari 2026 bedraagt de onbelaste "
                    "reiskostenvergoeding voor eigen auto of fiets € 0,23 per kilometer "
                    "(maximaal 50 km enkele reis voor woon-werkverkeer).",
                    "Reizen met het openbaar vervoer (2e klas) wordt vanaf 2026 voor 100% "
                    "vergoed via de zakelijke NS-Business Card. Zakelijke ritten naar "
                    "klanten worden vergoed tegen € 0,23 per kilometer.",
                ),
            ),
            DemoSection(
                heading="2. Thuiswerkvergoeding en hybride werken 2026",
                paragraphs=(
                    "De onbelaste thuiswerkvergoeding bedraagt per 1 januari 2026 € 2,45 "
                    "per volledige thuiswerkdag. Fulltime medewerkers mogen maximaal "
                    "3 dagen per week thuiswerken in overleg met hun teamleider.",
                    "Per dag kan óf een reiskostenvergoeding óf een thuiswerkvergoeding "
                    "worden toegekend, nooit beide tegelijk.",
                ),
            ),
        ),
    ),
    DemoDocSpec(
        slug="hr-05-studiekosten-pe-punten-2026",
        title="Studiekosten- en NBA PE-puntenregeling 2026",
        file_type="docx",
        category="hr",
        document_date=date(2026, 2, 1),
        access_level=1,
        sections=(
            DemoSection(
                heading="1. PE-verplichting en opleidingsbudget",
                paragraphs=(
                    "Ingeschreven RA- en AA-accountants behalen jaarlijks ten minste "
                    "40 PE-uren conform de NBA-richtlijnen. Assistent-accountants hebben "
                    "recht op een persoonlijk opleidingsbudget van € 3.200 per jaar voor "
                    "vakopleidingen en cursussen.",
                    "Voor de post-masteropleiding RA of AA vergoedt het kantoor 100% van "
                    "het collegegeld en verplichte boeken plus 1 betaalde collegedag per "
                    "week tijdens onderwijsperioden.",
                ),
            ),
            DemoSection(
                heading="2. Terugbetalingsstaffel bij vrijwillig vertrek",
                paragraphs=(
                    "Voor niet-wettelijk verplichte opleidingen boven € 1.500 geldt een "
                    "glijdende terugbetalingsregeling na afronding van de opleiding:",
                ),
                table=(
                    ("Vertrek na afronding", "Terugbetalingspercentage"),
                    ("Binnen 12 maanden", "100% van vergoede kosten"),
                    ("12 tot 24 maanden", "66% van vergoede kosten"),
                    ("24 tot 36 maanden", "33% van vergoede kosten"),
                    ("Na 36 maanden", "0% (volledig kwijtgescholden)"),
                ),
            ),
        ),
    ),
    DemoDocSpec(
        slug="hr-06-verzuimprotocol",
        title="Verzuim- en Ziekmeldingsprotocol",
        file_type="md",
        category="hr",
        document_date=date(2025, 11, 1),
        access_level=1,
        sections=(
            DemoSection(
                heading="Ziekmelden op de eerste dag",
                paragraphs=(
                    "Bij ziekte meldt de medewerker zich telefonisch vóór 08:45 uur bij de "
                    "eigen teamleider (niet uitsluitend via e-mail of chat). Bij afwezigheid "
                    "van de teamleider wordt HR (Mevr. Lotte Bakker) geïnformeerd.",
                    "De medewerker hoeft geen medische details te delen, maar geeft wel een "
                    "verwachte verzuimduur en eventuele spoeddossiers door die moeten worden "
                    "overgenomen.",
                ),
            ),
            DemoSection(
                heading="Begeleiding door de arbodienst",
                paragraphs=(
                    "De fictieve arbodienst van ons kantoor is ArboVitaal Fictief B.V. "
                    "Bij verzuim langer dan 5 werkdagen neemt de casemanager contact op. "
                    "Uiterlijk in week 6 stelt de bedrijfsarts een probleemanalyse op "
                    "conform de Wet verbetering poortwachter.",
                    "Herstelmeldingen worden direct doorgegeven aan zowel de teamleider "
                    "als HR zodat het verlof- en urensysteem klopt.",
                ),
            ),
        ),
    ),
    DemoDocSpec(
        slug="hr-07-stagebeleid-onboarding",
        title="Onboarding- en Stagebegeleidingsplan 2026",
        file_type="md",
        category="hr",
        document_date=date(2026, 2, 15),
        access_level=1,
        sections=(
            DemoSection(
                heading="Stagevergoeding en begeleiding",
                paragraphs=(
                    "Stagiairs ontvangen in 2026 een bruto stagevergoeding op basis van "
                    "32-40 uur per week: € 650 per maand voor HBO-studenten en € 750 per "
                    "maand voor WO-studenten. Reiskosten voor stage worden vergoed volgens "
                    "de actuele reiskostenregeling 2026.",
                    "Elke stagiair krijgt een vaste praktijkbegeleider (accountant). "
                    "Werkzaamheden van stagiairs vallen altijd onder het vier-ogenprincipe: "
                    "geen enkele aangifte of klantmail gaat de deur uit zonder review.",
                ),
            ),
            DemoSection(
                heading="Toegangsrechten en introductieweken",
                paragraphs=(
                    "Stagiairs krijgen in het interne portaal en in deze AI-assistent "
                    "uitsluitend toegangsniveau 1 (HR-beleid, btw-werkinstructies, "
                    "algemene voorwaarden en openbare notulen). Klantdossiers (niveau 2) "
                    "en salaris- of partnerstukken (niveau 3) zijn afgeschermd.",
                    "In week 1 doorlopen alle nieuwe stagiairs een verplichte training "
                    "informatiebeveiliging, AVG en Wwft-basiskennis.",
                ),
            ),
        ),
    ),
    DemoDocSpec(
        slug="hr-08-it-beveiliging-clean-desk",
        title="IT-Beveiligings-, MFA- en Datalekprotocol",
        file_type="pdf",
        category="hr",
        document_date=date(2026, 3, 1),
        access_level=1,
        sections=(
            DemoSection(
                heading="1. Wachtwoorden, MFA en clean-deskbeleid",
                paragraphs=(
                    "Alle kantoorapplicaties, e-mail en het klantportaal vereisen "
                    "multifactorauthenticatie (MFA). Wachtwoorden worden uitsluitend "
                    "beheerd via de goedgekeurde wachtwoordkluis en nooit gedeeld via "
                    "chat of e-mail.",
                    "Het clean-deskbeleid is verplicht: papieren dossiers worden bij het "
                    "verlaten van de werkplek opgeborgen in een afgesloten kast. Laptops "
                    "worden automatisch vergrendeld na 3 minuten inactiviteit.",
                ),
            ),
            DemoSection(
                heading="2. Meldplicht datalekken",
                page_break_before=True,
                paragraphs=(
                    "Een (vermoedelijk) datalek — zoals een verkeerd verzonden e-mail, "
                    "een verloren laptop of een phishing-incident — moet binnen 4 uur "
                    "intern worden gemeld bij Functionaris Gegevensbescherming Laura "
                    "Koster via fg@vdb-demo.nl.",
                    "De FG beoordeelt binnen 24 uur of melding aan de klant en binnen "
                    "72 uur melding aan de Autoriteit Persoonsgegevens verplicht is. "
                    "Medewerkers mogen incidenten nooit zelfstandig verzwijgen of "
                    "buiten de officiële kanalen om oplossen.",
                ),
            ),
            DemoSection(
                heading="3. Gebruik van AI-hulpmiddelen",
                paragraphs=(
                    "Het is strikt verboden om echte klantgegevens, BSN's of jaarrekeningen "
                    "in publieke gratis AI-chatbots te plakken. Alleen goedgekeurde "
                    "omgevingen met rolgebaseerde toegang en verwerkersovereenkomst mogen "
                    "worden gebruikt.",
                ),
            ),
        ),
    ),
    DemoDocSpec(
        slug="hr-09-beoordelingscyclus-accountants",
        title="Beoordelings- en Promotiekader Medior/Senior Accountants",
        file_type="docx",
        category="hr",
        document_date=date(2026, 1, 20),
        access_level=2,
        sections=(
            DemoSection(
                heading="1. Gesprekscyclus en competenties",
                paragraphs=(
                    "Elk kalenderjaar vinden drie vaste gesprekken plaats: een "
                    "doelstellingsgesprek in januari, een voortgangsgesprek in juni en "
                    "een formeel beoordelingsgesprek in november.",
                    "Beoordeling vindt plaats op vier pijlers: vaktechnische kwaliteit, "
                    "klantcommunicatie, samenwerking/reviewkwaliteit en declarabiliteit.",
                ),
            ),
            DemoSection(
                heading="2. Declarabiliteitsnormen per functieniveau",
                paragraphs=(
                    "De interne normuren voor productiviteit worden jaarlijks door de "
                    "maatschap vastgesteld en gelden als richtlijn (kwaliteit gaat boven "
                    "snelheid):",
                ),
                table=(
                    ("Functie", "Declarabiliteitsnorm", "Begeleidingsrol"),
                    ("Junior assistent", "78%", "Uitvoerend + leerdoelen"),
                    ("Medior accountant", "80%", "Review stagiairs"),
                    ("Senior accountant RA/AA", "74%", "Eindreview + klantgesprek"),
                    ("Manager", "65%", "Portefeuillebeheer & coaching"),
                ),
            ),
        ),
    ),
    # --- SALARISSEN (7 documenten: 6x partner-only L3, 1x L1) ---
    DemoDocSpec(
        slug="sal-01-salarisschalen-2026",
        title="Salarisschalen A t/m F — 2026 (VERTROUWELIJK PARTNER)",
        file_type="pdf",
        category="salarissen",
        document_date=date(2026, 1, 1),
        access_level=3,
        status_note="Actueel salarishuis 2026; vervangt schalen 2024",
        sections=(
            DemoSection(
                heading="1. Brutomaandsalarissen bij 40 uur (2026)",
                paragraphs=(
                    "Dit vertrouwelijke document is uitsluitend bestemd voor partners "
                    "(toegangsniveau 3). De schalen per 1 januari 2026 bevatten een "
                    "indexatie van 3,8% plus vaktechnische herijking voor schaal D en E.",
                    "Alle bedragen zijn exclusief 8% vakantiegeld en eventuele variabele "
                    "prestatiebonus. Dit document vervangt de salarisschalen 2024.",
                ),
                table=(
                    ("Schaal", "Functiegroep", "Minimum (bruto/mnd)", "Maximum (bruto/mnd)"),
                    ("A", "Officemanagement & support", "€ 2.750", "€ 3.450"),
                    ("B", "Junior assistent-accountant", "€ 3.150", "€ 3.850"),
                    ("C", "Medior assistent-accountant", "€ 3.800", "€ 4.700"),
                    ("D", "Gevorderd accountant / fiscalist", "€ 4.600", "€ 5.650"),
                    ("E", "Senior accountant RA / AA", "€ 5.400", "€ 6.950"),
                    ("F", "Manager accountancy / advies", "€ 6.750", "€ 8.400"),
                ),
            ),
            DemoSection(
                heading="2. Periodieken en beoordelingsverhoging",
                page_break_before=True,
                paragraphs=(
                    "Bij een beoordeling 'Goed' stijgt de medewerker één periodiek "
                    "(3,0% tot het schaalmaximum). Bij 'Uitstekend' zijn twee periodieken "
                    "mogelijk na akkoord van twee partners.",
                    "Inschaling boven het schaalmaximum (persoonlijke toeslag) is alleen "
                    "toegestaan bij unaniem partnerbesluit.",
                ),
            ),
        ),
    ),
    DemoDocSpec(
        slug="sal-02-partnerbeloning-winstdeling-2026",
        title="Partnerbeloning en Winstdelingsmodel Maatschap 2026",
        file_type="pdf",
        category="salarissen",
        document_date=date(2026, 1, 15),
        access_level=3,
        sections=(
            DemoSection(
                heading="1. Vaste managementvergoeding 2026",
                paragraphs=(
                    "Uitsluitend ter inzage voor partners. De jaarlijkse managementvergoeding "
                    "per volledig werkende vennoot bedraagt in 2026 € 148.000 exclusief "
                    "BTW (maandelijks voorschot € 12.333), te voldoen op het fictieve "
                    "rekeningnummer NL00DEMO0000112233.",
                    "De winstdeling na aftrek van managementvergoedingen en 15% "
                    "kwaliteitsreserve wordt verdeeld via het winstpuntensysteem.",
                ),
            ),
            DemoSection(
                heading="2. Winstpunten per partner (fictief)",
                paragraphs=(
                    "Overzicht van de fictieve winstpunten voor boekjaar 2026 "
                    "(totaal 100 punten):",
                ),
                table=(
                    ("Partner (fictief)", "Aandachtsgebied", "Winstpunten"),
                    ("Mr. Karin van der Berg", "Fiscaal & M&A", "38"),
                    ("Dhr. Pieter de Vries RA", "Controle & Compliance", "34"),
                    ("Mevr. Sophie Vermeer AA", "Samenstel & MKB-advies", "28"),
                ),
            ),
        ),
    ),
    DemoDocSpec(
        slug="sal-03-bonusregeling-managers-2026",
        title="Bonus- en Variabele Beloningsregeling Managers 2026",
        file_type="docx",
        category="salarissen",
        document_date=date(2026, 2, 1),
        access_level=3,
        sections=(
            DemoSection(
                heading="1. Opbouw van de variabele beloning",
                paragraphs=(
                    "Managers in schaal F komen in aanmerking voor een jaarlijkse "
                    "variabele bonus van maximaal 12% van het vaste bruto jaarsalaris "
                    "(inclusief vakantiegeld). Uitbetaling vindt plaats in maart van het "
                    "volgende kalenderjaar na vaststelling van de jaarcijfers.",
                    "Bij een kwaliteitsreview met oordeel 'Onvoldoende' vervalt het "
                    "kwaliteitsdeel van de bonus volledig.",
                ),
                table=(
                    ("Criterium", "Weging", "Drempelwaarde"),
                    ("Kwaliteitsreview & Wwft-score", "40%", "Minimaal 'Voldoende'"),
                    ("Teamdeclarabiliteit", "30%", "Minimaal 73%"),
                    ("Klanttevredenheid (NPS/cijfer)", "20%", "Minimaal 8,0"),
                    ("Retentie & opleidingsteam", "10%", "100% PE-tijdig"),
                ),
            ),
        ),
    ),
    DemoDocSpec(
        slug="sal-04-individuele-salarisafspraken-q1-2026",
        title="Individuele Salarisafspraken Q1 2026 (STRIKT VERTROUWELIJK)",
        file_type="docx",
        category="salarissen",
        document_date=date(2026, 3, 10),
        access_level=3,
        sections=(
            DemoSection(
                heading="1. Overzicht individuele aanpassingen (fictief)",
                paragraphs=(
                    "Alle personen en personeelsnummers zijn 100% fictief en bevatten "
                    "geen echte BSN's (aangeduid als BSN-DEMO-NIET-ECHT). Uitbetaling "
                    "gebeurt uitsluitend op interne demo-rekeningen (NL00DEMO...).",
                ),
                table=(
                    ("Personeelsnr.", "Naam (fictief)", "Schaal", "Bruto/mnd", "Ingangsdatum"),
                    ("PERS-DEMO-0101", "Daan Vermeulen", "E", "€ 5.950", "2026-01-01"),
                    ("PERS-DEMO-0102", "Anouk de Groot", "D", "€ 5.120", "2026-01-01"),
                    ("PERS-DEMO-0103", "Jesse van Dijk", "C", "€ 4.250", "2026-02-01"),
                    ("PERS-DEMO-0104", "Noor Hendriksen", "F", "€ 7.450", "2026-01-01"),
                    ("PERS-DEMO-0105", "Lotte Bakker", "D", "€ 4.880", "2026-01-01"),
                    ("PERS-DEMO-0106", "Milan Versteeg", "B", "€ 3.420", "2026-03-01"),
                    ("PERS-DEMO-0107", "Eva Kuipers", "E", "€ 6.380", "2026-01-01"),
                    ("PERS-DEMO-0108", "Sanne Jansen (stagiair)", "Stage", "€ 650", "2026-02-01"),
                ),
            ),
            DemoSection(
                heading="2. Bijzondere afspraken",
                paragraphs=(
                    "Voor PERS-DEMO-0104 (Noor Hendriksen) geldt voor 2026 een eenmalige "
                    "retentietoeslag van € 4.000 bruto, uit te betalen in december 2026 "
                    "mits het dienstverband voortduurt.",
                ),
            ),
        ),
    ),
    DemoDocSpec(
        slug="sal-05-pensioenregeling-werkgeversbijdrage",
        title="Pensioenregeling & Premieverdeling 2026",
        file_type="md",
        category="salarissen",
        document_date=date(2026, 1, 5),
        access_level=3,
        sections=(
            DemoSection(
                heading="Premieverdeling en franchise",
                paragraphs=(
                    "Van der Berg & De Vries Accountants B.V. voert een beschikbare "
                    "premieregeling uit bij de fictieve uitvoerder PensioenFonds Kantoren "
                    "Fictief. De totale pensioenpremie wordt verdeeld als 70% "
                    "werkgeversbijdrage en 30% werknemersbijdrage.",
                    "De franchise bedraagt in 2026 € 18.475 bij een fulltime dienstverband. "
                    "De premie-inleg over de pensioengrondslag bedraagt vlak 18,5% in "
                    "overeenstemming met de voorbereiding op het nieuwe pensioenstelsel.",
                ),
            ),
            DemoSection(
                heading="Uitsluitingen",
                paragraphs=(
                    "Stagiairs en oproepkrachten vallen niet onder de collectieve "
                    "pensioenregeling. Partners regelen hun oudedagsvoorziening zelfstandig "
                    "buiten de maatschap.",
                ),
            ),
        ),
    ),
    DemoDocSpec(
        slug="sal-06-salarisschalen-2024",
        title="Salarisschalen A t/m F — 2024 (VEROUDERD)",
        file_type="md",
        category="salarissen",
        document_date=date(2024, 1, 1),
        access_level=3,
        status_note="Verouderde salarisschalen 2024",
        sections=(
            DemoSection(
                heading="Historisch overzicht 2024 (niet meer actueel)",
                paragraphs=(
                    "LET OP: Deze salarisschalen golden in kalenderjaar 2024 en zijn per "
                    "1 januari 2026 vervangen door Salarisschalen A t/m F — 2026.",
                ),
                table=(
                    ("Schaal", "Functiegroep", "Minimum 2024", "Maximum 2024"),
                    ("A", "Officemanagement & support", "€ 2.500", "€ 3.100"),
                    ("B", "Junior assistent-accountant", "€ 2.850", "€ 3.450"),
                    ("C", "Medior assistent-accountant", "€ 3.450", "€ 4.250"),
                    ("D", "Gevorderd accountant / fiscalist", "€ 4.200", "€ 5.100"),
                    ("E", "Senior accountant RA / AA", "€ 4.900", "€ 6.300"),
                    ("F", "Manager accountancy / advies", "€ 6.100", "€ 7.600"),
                ),
            ),
        ),
    ),
    DemoDocSpec(
        slug="sal-07-declaratieprocedure-onkosten",
        title="Declaratieprocedure Zakelijke Onkosten 2026",
        file_type="md",
        category="salarissen",
        document_date=date(2026, 1, 12),
        access_level=1,
        sections=(
            DemoSection(
                heading="Indientermijnen en limieten",
                paragraphs=(
                    "Zakelijke onkosten worden ingediend via het declaratieportaal vóór "
                    "de 20e van de maand, voorzien van een leesbare scan van de bon of "
                    "btw-factuur. Uitbetaling vindt plaats tegelijk met de salarisrun.",
                    "Richtlimieten 2026 (inclusief BTW): lunch onderweg € 22,50 per "
                    "persoon, diner bij overwerk na 19:00 uur € 37,50 per persoon. "
                    "Alcoholische dranken worden niet standaard vergoed zonder akkoord "
                    "van een partner.",
                ),
            ),
            DemoSection(
                heading="Goedkeuring en rekeningen",
                paragraphs=(
                    "Declaraties tot € 150 worden goedgekeurd door de teamleider; bedragen "
                    "daarboven vereisen goedkeuring van een partner. Voorbeeld van een "
                    "fictief zakelijk rekeningnummer op declaraties: NL00DEMO0000123456.",
                ),
            ),
        ),
    ),
    # --- KLANTDOSSIERS (11 documenten: 9x L2, 2x partner-only L3) ---
    DemoDocSpec(
        slug="klant-01-korenbloem-jaarrekening-2025",
        title="Bakkerij De Korenbloem Fictief B.V. — Samenstelnotitie 2025",
        file_type="pdf",
        category="klantdossier",
        document_date=date(2026, 4, 10),
        access_level=2,
        sections=(
            DemoSection(
                heading="1. Klantprofiel en kerncijfers 2025",
                paragraphs=(
                    "Klant: Bakkerij De Korenbloem Fictief B.V. (KvK: KVK-DEMO-200112, "
                    "BTW-nr: NL0001DEMO01B01), gevestigd te Amersfoort. Ambachtelijke "
                    "bakkerij met 3 winkels en 28 FTE personeel.",
                    "De netto-omzet over boekjaar 2025 bedraagt € 1.840.000 (2024: "
                    "€ 1.715.000, stijging +7,3%). Het bedrijfsresultaat (EBIT) komt uit "
                    "op € 196.400. De brutomarge daalde licht van 64,2% naar 62,8% door "
                    "hogere energie- en cacaoprijzen.",
                ),
            ),
            DemoSection(
                heading="2. Materiële vaste activa en afschrijvingen",
                page_break_before=True,
                paragraphs=(
                    "In november 2025 heeft de klant geïnvesteerd in een nieuwe elektrische "
                    "etage-bakoven ter waarde van € 165.000 excl. BTW. De verwachte "
                    "economische levensduur is 10 jaar met een restwaarde van € 15.000, "
                    "wat leidt tot een lineaire afschrijving van € 15.000 per jaar.",
                    "Voor deze investering is tevens gekeken naar de "
                    "Energie-investeringsaftrek (EIA); zie de afzonderlijke adviesbrief "
                    "van 18 april 2026.",
                ),
            ),
        ),
    ),
    DemoDocSpec(
        slug="klant-02-korenbloem-eia-advies",
        title="Bakkerij De Korenbloem Fictief B.V. — Adviesbrief EIA 40%",
        file_type="docx",
        category="klantdossier",
        document_date=date(2026, 4, 18),
        access_level=2,
        sections=(
            DemoSection(
                heading="1. Beoordeling Energie-investeringsaftrek",
                paragraphs=(
                    "Op basis van de offerte van de fictieve leverancier OvenTech Fictief "
                    "B.V. voldoet de elektrische bakoven (€ 165.000) aan de technische "
                    "eisen van de Energielijst.",
                    "Het toepasselijke EIA-percentage bedraagt 40%, wat leidt tot een "
                    "extra fiscale aftrekpost van € 66.000 ten laste van de fiscale winst. "
                    "Let op: melding bij RVO moet binnen 3 maanden na het aangaan van de "
                    "investeringsverplichting worden gedaan.",
                ),
            ),
            DemoSection(
                heading="2. Vervolgacties",
                paragraphs=(
                    "Verantwoordelijk accountant: Daan Vermeulen. Voor het samensteldossier "
                    "ontvangen we nog de definitieve eindfactuur en het betalingsbewijs "
                    "(fictieve rekening NL00DEMO0000445566).",
                ),
            ),
        ),
    ),
    DemoDocSpec(
        slug="klant-03-veluwe-logistiek-controle-2025",
        title="Veluwe Logistiek Fictief B.V. — Controlebevindingen 2025",
        file_type="pdf",
        category="klantdossier",
        document_date=date(2026, 5, 4),
        access_level=2,
        sections=(
            DemoSection(
                heading="1. Voorraad en dubieuze debiteuren",
                paragraphs=(
                    "Klant: Veluwe Logistiek Fictief B.V. (KVK-DEMO-300419), transport- "
                    "en distributiebedrijf te Apeldoorn. Materialiteit voor de controle "
                    "is vastgesteld op € 65.000.",
                    "De voorziening dubieuze debiteuren per 31 december 2025 is verhoogd "
                    "naar € 42.500 (2024: € 19.000) vanwege het faillissement van een "
                    "fictieve afnemer (RegioGroothandel Fictief B.V.) met een openstaande "
                    "post van € 28.500.",
                ),
            ),
            DemoSection(
                heading="2. Wagenpark en elektrificatie",
                page_break_before=True,
                paragraphs=(
                    "In 2025 zijn 18 elektrische bestelbussen in gebruik genomen met een "
                    "gezamenlijke aanschafwaarde van € 756.000 excl. BTW. Alle lease- "
                    "en eigendomscontracten zijn aangesloten met het activaregister.",
                    "Aanbeveling: implementeer kwartaalcontroles op laadinfrastructuur- "
                    "facturen om de btw- splitsing tussen zakelijk en privé-laden sluitend "
                    "te documenteren.",
                ),
            ),
        ),
    ),
    DemoDocSpec(
        slug="klant-04-veluwe-logistiek-btw-grensverkeer",
        title="Veluwe Logistiek Fictief B.V. — BTW-analyse Vervoer DE/BE",
        file_type="md",
        category="klantdossier",
        document_date=date(2026, 5, 12),
        access_level=2,
        sections=(
            DemoSection(
                heading="Plaats van dienst bij B2B-goederenvervoer",
                paragraphs=(
                    "Voor zakelijke opdrachtgevers (B2B) in Duitsland en België is de "
                    "hoofdregel van toepassing: de dienst is belast in het land waar de "
                    "afnemer is gevestigd. Facturen worden uitgereikt zonder Nederlandse "
                    "BTW met de vermelding 'BTW verlegd'.",
                    "Alle buitenlandse btw-identificatienummers van vaste opdrachtgevers "
                    "worden maandelijks geverifieerd via VIES en gearchiveerd in het "
                    "dossier. De omzet wordt opgenomen in rubriek 3b van de btw-aangifte "
                    "en in de maandelijkse ICP-opgave.",
                ),
            ),
            DemoSection(
                heading="Aandachtspunten 2026",
                paragraphs=(
                    "Bij ritten in opdracht van Nederlandse particulieren gelden afwijkende "
                    "afstandsregels. Controleer in het TMS-systeem altijd de juiste "
                    "klantclassificatie (B2B versus B2C) vóór facturatie.",
                ),
            ),
        ),
    ),
    DemoDocSpec(
        slug="klant-05-noordzee-software-wbso-2025",
        title="Noordzee Software Fictief B.V. — WBSO & Ontwikkelkosten 2025",
        file_type="docx",
        category="klantdossier",
        document_date=date(2026, 3, 22),
        access_level=2,
        sections=(
            DemoSection(
                heading="1. Activering van R&D-kosten",
                paragraphs=(
                    "Noordzee Software Fictief B.V. (KVK-DEMO-400821) ontwikkelt "
                    "magazijnplanningssoftware. In 2025 zijn € 310.000 aan eigen "
                    "ontwikkeluren geactiveerd op de balans onder immateriële vaste activa "
                    "met vorming van een wettelijke reserve.",
                    "De goedgekeurde WBSO-vermindering over 2025 bedraagt € 68.400 op "
                    "basis van 4.100 S&O-uren.",
                ),
                table=(
                    ("Post", "Bedrag 2025", "Verwerking"),
                    ("Geactiveerde ontwikkeluren", "€ 310.000", "Balans (5 jr afschrijven)"),
                    ("WBSO-afdrachtvermindering", "€ 68.400", "Mindering loonheffing"),
                    ("Onderzoekskosten (vroege fase)", "€ 44.200", "Direct ten laste resultaat"),
                ),
            ),
        ),
    ),
    DemoDocSpec(
        slug="klant-06-noordzee-software-overnamebod",
        title="Noordzee Software Fictief B.V. — Vertrouwelijk Overnamebod (PARTNER)",
        file_type="pdf",
        category="klantdossier",
        document_date=date(2026, 6, 2),
        access_level=3,
        sections=(
            DemoSection(
                heading="1. Samenvatting indicatief bod",
                paragraphs=(
                    "STRIKT VERTROUWELIJK — UITSLUITEND VOOR PARTNERS. Een fictieve "
                    "investeerder (NordicCloud Ventures Fictief) heeft op 28 mei 2026 "
                    "een niet-bindend overnamebod uitgebracht op 100% van de aandelen "
                    "in Noordzee Software Fictief B.V.",
                    "De voorgestelde ondernemingswaarde bedraagt € 4,8 miljoen, gebaseerd "
                    "op een multiple van 6,5x de genormaliseerde EBITDA van € 738.000.",
                ),
            ),
            DemoSection(
                heading="2. Earn-out en voorwaarden",
                page_break_before=True,
                paragraphs=(
                    "Van de koopsom wordt € 4,0 miljoen bij closing voldaan en € 0,8 "
                    "miljoen via een 24-maands earn-out gekoppeld aan een jaarlijkse "
                    "terugkerende omzetgroei (ARR) van minimaal 18%.",
                    "Behandel dit dossier uitsluitend in de partnermap. Medewerkers op "
                    "niveau 1 en 2 mogen hier niet van op de hoogte zijn tot de formele "
                    "signing.",
                ),
            ),
        ),
    ),
    DemoDocSpec(
        slug="klant-07-polderzicht-bouw-ohw-2025",
        title="Bouwbedrijf Polderzicht Fictief B.V. — Onderhanden Projecten 2025",
        file_type="pdf",
        category="klantdossier",
        document_date=date(2026, 4, 28),
        access_level=2,
        sections=(
            DemoSection(
                heading="1. Waarderingsgrondslag onderhanden projecten",
                paragraphs=(
                    "Klant: Bouwbedrijf Polderzicht Fictief B.V. (KVK-DEMO-500334) te "
                    "Gouda. Projecten worden gewaardeerd volgens de 'percentage of "
                    "completion'-methode (RJ 221). Op balansdatum staan 6 lopende "
                    "woningbouwprojecten open met een totale aanneemsom van € 3.250.000.",
                    "Voor project 'Kadewoningen Fictief Fase 2' is een voorziening voor "
                    "verwachte verlieslatende kosten van € 34.000 opgenomen wegens "
                    "stijgende staalprijzen.",
                ),
            ),
        ),
    ),
    DemoDocSpec(
        slug="klant-08-grachtengordel-horeca-liquiditeit",
        title="Horeca Groep De Grachtengordel Fictief B.V. — Liquiditeitsprognose Q3-Q4",
        file_type="docx",
        category="klantdossier",
        document_date=date(2026, 6, 15),
        access_level=2,
        sections=(
            DemoSection(
                heading="1. Verwachte kasstroom tweede halfjaar 2026",
                paragraphs=(
                    "De groep exploiteert 4 fictieve brasserieën. De verwachte kasstroom "
                    "blijft positief, maar Q4 vraagt extra aandacht vanwege de "
                    "eindejaars-energielasten en de geplande terrasrenovatie (€ 55.000).",
                ),
                table=(
                    ("Maand", "Verwachte instroom", "Verwachte uitstroom", "Eindsaldo"),
                    ("Juli 2026", "€ 285.000", "€ 242.000", "€ 198.000"),
                    ("Augustus 2026", "€ 292.000", "€ 248.000", "€ 242.000"),
                    ("September 2026", "€ 245.000", "€ 259.000", "€ 228.000"),
                    ("Oktober 2026", "€ 220.000", "€ 265.000", "€ 183.000"),
                ),
            ),
        ),
    ),
    DemoDocSpec(
        slug="klant-09-zonnepark-oost-sde-2025",
        title="Zonnepark Oost-Gelderland Fictief B.V. — Subsidieverantwoording SDE++",
        file_type="md",
        category="klantdossier",
        document_date=date(2026, 5, 19),
        access_level=2,
        sections=(
            DemoSection(
                heading="Productie-uren en realisatieverklaring",
                paragraphs=(
                    "Over 2025 is door de fictieve installatie 4.820 MWh groene stroom "
                    "teruggeleverd aan het net. De voorlopige SDE++-voorschotten "
                    "bedragen € 112.000.",
                    "Voor de definitieve vaststelling moet uiterlijk 30 juni 2026 een "
                    "aansluiting tussen de meetgegevens van de netbeheerder en de "
                    "verkoopfacturen worden aangeleverd.",
                ),
            ),
        ),
    ),
    DemoDocSpec(
        slug="klant-10-witte-lelie-tandarts-btw",
        title="Tandartspraktijk De Witte Lelie Fictief B.V. — BTW-vrijstelling",
        file_type="docx",
        category="klantdossier",
        document_date=date(2026, 3, 30),
        access_level=2,
        sections=(
            DemoSection(
                heading="1. Onderscheid medische vs. cosmetische behandelingen",
                paragraphs=(
                    "Reguliere tandheelkundige zorg gericht op gezondheidskundige "
                    "behandeling is vrijgesteld van BTW. Zuiver cosmetische ingrepen "
                    "(zoals tanden bleken zonder medische indicatie) zijn echter belast "
                    "met 21% BTW.",
                    "In boekjaar 2025 bedroeg de belaste cosmetische omzet € 29.400 "
                    "(circa 4,1% van de totale praktijk-omzet). De pro-rata aftrek van "
                    "algemene kosten moet hierop jaarlijks worden afgestemd.",
                ),
            ),
        ),
    ),
    DemoDocSpec(
        slug="klant-11-dijkhuizen-holding-bor",
        title="Familieholding Van Dijkhuizen Fictief B.V. — BOR-advies (PARTNER)",
        file_type="pdf",
        category="klantdossier",
        document_date=date(2026, 6, 20),
        access_level=3,
        sections=(
            DemoSection(
                heading="1. Bedrijfsopvolgingsregeling en herstructurering",
                paragraphs=(
                    "VERTROUWELIJK PARTNERDOSSIER. De holding houdt 100% van de aandelen "
                    "in een fictieve werkmaatschappij met een getaxeerde waarde van "
                    "€ 3,4 miljoen. De geplande bedrijfsopvolging richting de twee kinderen "
                    "staat gepland voor Q1 2027.",
                    "Aandachtspunt is het overtollige beleggingsvermogen (€ 780.000) op "
                    "de holdingbalans: dit kwalificeert niet voor de BOR-vrijstelling en "
                    "dient voorafgaand aan de schenking zorgvuldig te worden afgezonderd.",
                ),
            ),
        ),
    ),
]
