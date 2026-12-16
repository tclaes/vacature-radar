# Proposal

## Why

De gratis Groq-tier is een single point of failure gebleken: op 14 en 15 december faalden 5 tot 10 van de 8–12 zoekopdrachten met `daglimiet bereikt`. Daardoor bleef VDAB ongetest, vielen scoringen terug op de trefwoordscore en leverde een run nauwelijks bruikbare resultaten op. Zodra één provider uitgeput raakt, moet de agent automatisch kunnen doorschakelen naar een tweede provider met een eigen gratis quotum.

## What Changes

- **BREAKING** `config.json` krijgt een lijst `providers` met per provider een `name`, `enabled`, `search_models` en `text_models`. De bestaande top-level velden `search_models` en `text_models` vervallen en de volgorde in de lijst bepaalt de fallbackprioriteit.
- Nieuwe provider voor Google Gemini (Generative Language API): webzoeken via de `google_search`-groundingtool en JSON-scoring zonder tools.
- Een fallback-client probeert eerst alle modellen van de eerste provider en daarna de volgende; een provider met uitgeput dagquotum of ontbrekende sleutel wordt voor de rest van de run overgeslagen.
- Elke provider controleert bij aanvang of de geconfigureerde modellen nog bestaan en slaat onbekende modellen over met een waarschuwing.
- Nieuwe omgevingsvariabele `GEMINI_API_KEY` naast `GROQ_API_KEY`. Een ontbrekende sleutel slaat alleen die provider over; ontbreken beide sleutels, dan stopt de run met een foutmelding die beide variabelenamen noemt.
- Gemini's `429 RESOURCE_EXHAUSTED` voor een dagquotum schakelt direct door naar de volgende provider; een tijdelijke limiet wacht binnen de bestaande grenzen (`max_retries`, `max_retry_wait_seconds`).
- De workflow geeft beide secrets door aan de agent en de dashboard-sanering verwijdert beide sleutelwaarden uit de publieke uitvoer.
- README beschrijft het aanmaken van de Gemini-sleutel en de providerconfiguratie.

## Capabilities

### New Capabilities

- Geen.

### Modified Capabilities

- `model-en-run-orchestratie`: modellen worden per provider gekozen en gecontroleerd, fallback loopt over providers heen, en de geheimenregels gelden voor meerdere omgevingsvariabelen.

## Impact

- Code: `agent/config.py`, `agent/groq_client.py`, nieuwe `agent/gemini_client.py` en `agent/client.py`, `agent/main.py`, `agent/dashboard.py`.
- Configuratie en omgeving: `config.json`, `.github/workflows/job-radar.yml`, README, nieuwe repository secret `GEMINI_API_KEY`.
- Tests: bestaande client- en integratietests worden aangepast aan de nieuwe client; nieuwe tests met gemockte HTTP-sessies voor Gemini en de fallback-client.
- Geen wijziging aan vacature-ontdekking, profilering, scoringsof filtering, rapportindeling, historie of dashboardweergave. Bestaande vacatures en `data/jobs.json` blijven geldig.
