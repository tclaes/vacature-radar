# Proposal

## Why

Vacatures die bij mijn profiel passen verschijnen verspreid over meerdere platforms en verdwijnen snel; handmatig meerdere keren per dag zoeken kost tijd en levert gemiste kansen op. Een opensource referentieproject (`sandeep-miriyala/job-finder`) toont dat een GitHub Action met Groq-websearch dit zonder abonnementen, logins of scraping kan automatiseren. Dit project bouwt een eigen, configureerbare vacature-radar die nieuwe vacatures vindt, tegen mijn profiel scoort en bewaart.

## What Changes

- Nieuwe GitHub Action die meerdere keren per dag (standaard 4×) draait, met een slot-mechanisme dat ook werkt als GitHub een cron-run overslaat.
- Configureerbare lijst van te doorzoeken webplatformen (standaard Indeed, LinkedIn, Naukri, Glassdoor) via Groq web search; geen inloggen op platforms, geen direct scrapen van jobpagina's.
- Profielbestand met rollen, vaardigheden, locatie, salarisverwachting en uitsluitcriteria als invoer voor de matching.
- Scoring van elke nieuwe vacature met reden en ontbrekende vaardigheden, met een configureerbare drempel.
- Deduplicatie, leeftijdsfilter en bewaarde historie, zodat alleen echt nieuwe en relevante vacatures overblijven.
- Modelbeschikbaarheidscheck bij elke run via de Groq `/models`-endpoint, met fallback naar een ander beschikbaar model zodat een uitgefaseerd of uitgeput model de run niet laat falen.
- Rapportage als GitHub Actions-artifact, samenvatting in de run en een machine-leesbaar resultaatbestand.
- Een statisch dashboard op GitHub Pages met de nieuwste gescoorde vacatures; geen extern notificatiekanaal (Slack/Discord/e-mail) in deze versie.
- Bewust **niet** in scope: automatisch solliciteren, inloggen op jobplatformen of het versturen van berichten aan recruiters.

## Capabilities

### New Capabilities

- `vacature-ontdekking`: het zoeken van publiek geïndexeerde vacatures op configureerbare platforms, inclusief versheid, relevantie en duplicaatbehandeling.
- `profiel-matching`: het scoren van gevonden vacatures tegen een profiel, met uitleg en ontbrekende vaardigheden.
- `model-en-run-orchestratie`: de gescheduleerde uitvoering, slot-opvolging, modelontdekking en fallback zonder handmatige tussenkomst.
- `vacature-rapportage`: het opslaan en presenteren van gevonden en gescoorde vacatures voor later gebruik.

### Modified Capabilities

- Geen; dit is een greenfield-project zonder bestaande specs.

## Impact

- Nieuwe projectcode in deze eigen repo (`vacature-radar`), inclusief workflow, configuratie, profiel en state-bestanden.
- Nieuwe GitHub repository secret `GROQ_API_KEY`; geen verdere betaalde diensten in de eerste versie.
- Groq is een externe afhankelijkheid voor zoeken en scoring; de gratis tier stelt limieten aan tokens per dag.
- Inspiratie is overgenomen van `sandeep-miriyala/job-finder` (CC BY-NC 4.0): alleen architectuur en gedrag, geen overgenomen broncode.
- De repo is publiek; het dashboard en `jobs.json` zijn daardoor wereldwijd leesbaar, dus persoonsgegevens en API-sleutels horen daar niet in.
