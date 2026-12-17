# Tasks

## 1. Configuratie en providercontract

- [x] 1.1 Breid `agent/config.py` uit met een `ProviderConfig` en validatie van de verplichte `providers`-lijst (`name` groq/tavily/gemini, unieke namen, `enabled`, modellijsten waarvan er één leeg mag zijn, Tavily alleen zoeken, minstens één zoekprovider), verwijder de top-level `search_models` en `text_models` en werk `config.json` bij met Groq eerst, Tavily als zoekfallback en Gemini als scoring-fallback.
- [x] 1.2 Maak een gedeeld providercontract met foutklassen (`ProviderError`, `ModelExhausted`, `AllModelsUnavailable`) en `chat`/`search`-methoden en verplaats de bestaande Groq-logica naar een `GroqProvider` die dit contract volgt, met behoud van Retry-After/melding-parsing en daglimietdetectie.
- [x] 1.3 Implementeer `GeminiProvider` met modellenlijst (paginering, `models/`-prefix strippen), `generateContent` met `x-goog-api-key`, de `google_search`-tool bij zoeken en foutclassificatie van 429 naar daglimiet versus tijdelijke limiet met begrensde wachttijd en herpogingen; zet in `config.json` `search_models` leeg vanwege de gratis-tierbeperking.
- [x] 1.4 Implementeer `TavilyProvider` met `POST https://api.tavily.com/search`, Bearer-authenticatie, `search_depth` uit de configuratie, platformdomeinen als filter, omzetting naar vacature-JSON, 429-herpogingen en directe uitputting bij 432/433.
- [x] 1.5 Implementeer `FallbackClient` in `agent/client.py` die providers in configuratievolgorde opbouwt, ontbrekende sleutels per provider overslaat, bij ontbreken van alle sleutels een fout met alle variabelenamen geeft, zonder zoeksleutel een duidelijke fout geeft en `search_with_fallback`/`chat_with_fallback` per taak over modellen en providers laat lopen.

## 2. Integratie en geheimbeheer

- [x] 2.1 Pas `agent/main.py` aan om `FallbackClient` te gebruiken en de sleutelwaarden van alle providers door te geven aan de rapport- en dashboard-sanering.
- [x] 2.2 Pas `sanitize` in `agent/report.py` en de dashboardfuncties in `agent/dashboard.py` aan zodat meerdere geheime waarden worden verwijderd en lege waarden worden genegeerd.
- [x] 2.3 Pas `agent/discovery.py` aan om `search_with_fallback` met zoektekst en platformdomein te gebruiken.
- [x] 2.4 Geef `TAVILY_API_KEY` en `GEMINI_API_KEY` door in `.github/workflows/job-radar.yml`, zet `Commit job history` vóór de Pages-deploy en werk de README bij met de sleutels, secrets en het nieuwe `providers`-schema.

## 3. Tests

- [x] 3.1 Werk bestaande tests bij voor de nieuwe configuratiestructuur en het providercontract, inclusief validatiefouten voor ontbrekende, lege of ongeldige providers.
- [x] 3.2 Voeg tests toe voor `GeminiProvider` met gemockte sessie: grounding-tool bij zoeken, geen tool bij scoring, sleutel in header, antwoordparsing, modellenlijst en daglimiet versus tijdelijke 429 met RetryInfo/Retry-After.
- [x] 3.3 Voeg tests toe voor `TavilyProvider` met gemockte sessie: Bearer-header, zoekdiepte, domeinfilter, omzetting naar vacature-JSON, planlimiet 432/433, tijdelijke 429 met Retry-After en foutmeldingen zonder sleutel.
- [x] 3.4 Voeg tests toe voor `FallbackClient`: Groq-zoekuitputting schakelt door naar Tavily, Groq-tekstuitputting slaat Tavily over en schakelt door naar Gemini, ontbrekende sleutel slaat alleen die provider over, alleen een scoring-sleutel zonder zoekprovider geeft een fout met de zoeksleutelnamen, en een falende modellenlijst bij één provider blokkeert de ander niet.
- [x] 3.5 Voeg tests toe die controleren dat de waarden van `GROQ_API_KEY`, `TAVILY_API_KEY` en `GEMINI_API_KEY` uit rapporten en dashboardbestanden worden verwijderd en niet in foutmeldingen verschijnen.

## 4. Verificatie

- [x] 4.1 Draai de volledige testsuite en een `--dry-run` met de nieuwe configuratie.
- [x] 4.2 Controleer `config.json` en README op consistentie en draai `openspec validate` voor de change.
