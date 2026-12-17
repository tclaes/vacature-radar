# Proposal

## Why

De gratis Groq-tier is een single point of failure gebleken: op 14 en 15 december faalden 5 tot 10 van de 8–12 zoekopdrachten met `daglimiet bereikt`. Daardoor bleef VDAB ongetest, vielen scoringen terug op de trefwoordscore en leverde een run nauwelijks bruikbare resultaten op. Zodra één provider uitgeput raakt, moet de agent automatisch kunnen doorschakelen naar een tweede provider met een eigen gratis quotum.

Uit een live controle van Google Gemini bleek dat de gratis tier geen `google_search`-grounding via de API ondersteunt voor Gemini 3 en nieuwer (alleen testbaar in Google AI Studio), terwijl de Gemini 2.5-modellen niet meer beschikbaar zijn voor nieuwe accounts. Gewone tekst- en scoringaanroepen werken wel. Daarom gebruiken we Tavily Search als gratis zoekfallback (1.000 credits per maand, geen creditcard nodig) en Gemini als scoring-fallback.

## What Changes

- **BREAKING** `config.json` krijgt een lijst `providers` met per provider een `name`, `enabled`, `search_models` en `text_models`. De bestaande top-level velden `search_models` en `text_models` vervallen en de volgorde in de lijst bepaalt de fallbackprioriteit.
- `search_models` of `text_models` mag leeg zijn wanneer een provider die taak niet ondersteunt, zolang minstens één van beide lijsten gevuld is en ten minste één provider `search_models` heeft. Tavily ondersteunt alleen zoeken (`text_models` moet leeg zijn).
- Nieuwe provider voor Tavily Search (`POST https://api.tavily.com/search`): zoekfallback met de sleutel in de `Authorization: Bearer`-header, `search_depth` uit `search_models`, maximaal 10 resultaten en platformdomeinen als filter. Resultaten worden als vacature-JSON aan de bestaande normalisatie aangeboden.
- Nieuwe provider voor Google Gemini (Generative Language API): standaard scoring zonder tools; `search_models` is leeg in de standaardconfiguratie omdat gratis grounding niet beschikbaar is. De provider behoudt ondersteuning voor `google_search`-grounding wanneer iemand later facturering inschakelt en `search_models` vult.
- Een fallback-client probeert eerst alle bruikbare modellen van de eerste provider en daarna de volgende, gescheiden per taak (zoeken of tekst). Groq zoekt primair, Tavily valt in bij uitgeputte Groq-zoekmodellen en Gemini valt in bij uitgeputte Groq-tekstmodellen. Een provider zonder modellen voor die taak of met ontbrekende sleutel wordt overgeslagen.
- Elke provider controleert bij aanvang of de geconfigureerde modellen nog bestaan en slaat onbekende modellen over met een waarschuwing. Tavily heeft geen modellenlijst en gebruikt direct de geconfigureerde zoekdiepte.
- Nieuwe omgevingsvariabele `TAVILY_API_KEY` naast `GROQ_API_KEY` en `GEMINI_API_KEY`. Een ontbrekende sleutel slaat alleen die provider over; ontbreken alle sleutels, dan stopt de run met een foutmelding die de variabelenamen noemt. Zonder zoeksleutel stopt de run met een foutmelding die `GROQ_API_KEY` en `TAVILY_API_KEY` noemt.
- Tavily's `429` voor een tijdelijke limiet wacht binnen de bestaande grenzen (`max_retries`, `max_retry_wait_seconds`); `432`/`433` voor een plan- of creditlimiet schakelt direct door naar de volgende provider.
- De workflow geeft alle drie secrets door aan de agent, committ de vacaturehistorie vóór de Pages-deploy zodat een deployfout de historie niet verliest, en de dashboard-sanering verwijdert alle drie sleutelwaarden uit de publieke uitvoer.
- README beschrijft het aanmaken van de Tavily- en Gemini-sleutels en de providerconfiguratie.

## Capabilities

### New Capabilities

- Geen.

### Modified Capabilities

- `model-en-run-orchestratie`: modellen en zoekdieptes worden per provider gekozen en gecontroleerd, fallback loopt per taak over providers heen, Tavily levert zoekresultaten als vacature-JSON, en de geheimenregels gelden voor drie omgevingsvariabelen.

## Impact

- Code: `agent/config.py`, `agent/providers/base.py`, `agent/providers/groq.py`, nieuwe `agent/providers/tavily.py`, nieuwe `agent/providers/gemini.py`, `agent/client.py`, `agent/discovery.py`, `agent/main.py`, `agent/dashboard.py`, `agent/report.py`.
- Configuratie en omgeving: `config.json`, `.github/workflows/job-radar.yml`, README, nieuwe repository secrets `TAVILY_API_KEY` en `GEMINI_API_KEY`.
- Tests: bestaande client-, discovery-, integratie- en rapportagetests aangepast aan de nieuwe providerstructuur; nieuwe tests met gemockte HTTP-sessies voor Tavily, Gemini en de fallback-client.
- Geen wijziging aan profilering, scoringlogica, rapportindeling, historie of dashboardweergave. Bestaande vacatures en `data/jobs.json` blijven geldig.
