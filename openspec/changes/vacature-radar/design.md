# Design

## Context

Zie `proposal.md` voor de motivatie. `vacature-radar` is een nieuw, leeg project met alleen een OpenSpec-structuur; er is geen bestaande applicatiecode of spec om op voort te bouwen. De projectlocatie is beslist: dit is een aparte repo, niet `bikes4kids`. De inspiratiebron `sandeep-miriyala/job-finder` is CC BY-NC 4.0 gelicentieerd, dus alleen het gedrag en de architectuur worden nagevolgd, niet de broncode.

## Goals / Non-Goals

**Goals:**

- Een volledig automatische, goedkope pijplijn die zonder laptop draait.
- Betrouwbaarheid ondanks uitgestelde of overgeslagen GitHub-cronruns en veranderende Groq-modellen.
- Configuratie via bestanden, zodat zoekopdrachten en profiel aanpasbaar zijn zonder code te wijzigen.

**Non-Goals:**

- Geen inloggen op, of scrapen van, jobplatformen.
- Geen automatisch solliciteren of berichten versturen.
- Geen betaalde database of externe hosting in de eerste versie.
- Geen extern notificatiekanaal (Slack, Discord of e-mail); resultaten verschijnen in de Actions-samenvatting, als artifact en op het dashboard.
- Geen interactieve tracker (sollicitatiestatus, notities, filters opslaan) in het dashboard van de eerste versie.

## Decisions

**Zoeken via Groq web search in plaats van job-board-API's of scraping.** Groq biedt een gratis tier met webzoektoegang; de referentieprojecten gebruiken dit met succes. Alternatieven: JSearch/RapidAPI (extra API-key en afhankelijkheid), JobSpy (scraping met ToS- en blokkaderisico) of directe ATS-API's (alleen bedrijfspagina's, niet de gewenste platforms). Web search past bij "opgegeven webplatformen" en houden van de kosten nul.

**Python 3.11+ als implementatietaal.** Eén script met `requests` en de officiële Groq SDK is snel te lezen en te wijzigen; GitHub Actions heeft Python vooraf geïnstalleerd. Alternatief: Rust zoals het referentieproject, dat een enkel binary oplevert maar langzamer compileert en meer boilerplate heeft. Bij grote zoekvolumes kan later alsnog naar Rust worden overgestapt.

**Slot-tracking in een bestand in de repo in plaats van alleen cron.** GitHub voert cronruns soms laat uit of slaat ze over. De workflow controleert elk uur binnen vier vensters of het tijdvak al is verwerkt en voert het alsnog uit. Alternatief: een zuivere cron — dat verliest runs.

**Historie als bestand dat terug naar de repo wordt gepusht.** Eenvoudig, gratis en direct zichtbaar in git. Alternatieven: GitHub Actions cache (verdwijnt bij branchwissel) of Turso/SQLite in de cloud (extra service en secrets). Bij grotere schaal is een database een logische latere stap.

**Modelontdekking bij elke run via `GET /v1/models`.** Gescoorde modellen die niet (meer) bestaan worden gefilterd voordat er tokens worden verbruikt; bij een daglimiet wordt het volgende model gebruikt. Zo voorkomt een uitgefaseerd model dat een run stil valt. Alternatief: modellen hardcoderen en alleen op HTTP-fouten reageren — dat faalt pas nadat een run al nutteloos is gestart.

**Dashboard als statische GitHub Pages-pagina.** De workflow genereert HTML en JSON in `site/` en publiceert die via de ingebouwde Pages-actie. Alternatieven: een React-app (te veel bouwstappen voor een lijst met resultaten), een externe database/dashboarddienst (extra kosten en secrets) of alleen e-maildigest (geen historisch overzicht). De eerste versie toont een eenvoudige, sorteerbare lijst met score, reden, bron en link.

**Profiel en zoekopdrachten in versiebeheer, geheimen in Actions secrets.** `GROQ_API_KEY` staat nooit in de repo. De repo is publiek, dus `profile.example.json` bevat alleen placeholders en het dashboard toont geen naam, e-mail of telefoonnummer. Wie die gegevens wil gebruiken, zet ze in Actions secrets of vult ze lokaal in een niet-gevolgd bestand.

## Risks / Trade-offs

- **GitHub cron is onbetrouwbaar** → uurlijkse controle met slot-tracking, zoals hierboven beschreven.
- **Groq gratis limieten raken op** → beperk het aantal zoekregels per run en roteer modellen; bij volledige uitputting valt het systeem terug op trefwoordscoring.
- **Web search toont verouderde of al vervulde vacatures** → leeftijdsfilter en een expliciete waarschuwing om de originele pagina te controleren vóór sollicitatie.
- **Modellen worden uitgefaseerd** → modelbeschikbaarheidscheck bij elke run.
- **Persoonsgegevens in een publieke repo** → placeholderprofiel in versiebeheer, geen contactgegevens in `jobs.json` of dashboard, geheimen alleen via secrets.
- **Licentie van de inspiratiebron** → geen code kopiëren; eigen implementatie op basis van beschreven gedrag.

## Migration Plan

Greenfield: geen bestaande data om te migreren.

1. Maak de configuratie, het profiel, de workflow en de dashboardgenerator aan; voeg `GROQ_API_KEY` toe als repository secret.
2. Stel Pages in op "GitHub Actions" als source.
3. Draai de workflow eenmalig handmatig en controleer artifact, historie en de gepubliceerde pagina.
4. Activeer scheduled runs en verifieer na één dag dat de vier tijdvakken zijn geregistreerd.
5. Rollback: workflow uitschakelen, Pages uitzetten en de toegevoegde bestanden verwijderen; er zijn geen externe systemen om terug te draaien.
