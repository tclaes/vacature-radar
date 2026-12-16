# Tasks

## 1. Configuratie en providercontract

- [x] 1.1 Breid `agent/config.py` uit met een `ProviderConfig` en validatie van de verplichte `providers`-lijst (`name` groq/gemini, unieke namen, `enabled`, beide modellijsten), verwijder de top-level `search_models` en `text_models` en werk `config.json` bij met Groq eerst en Gemini tweede.
- [x] 1.2 Maak een gedeeld providercontract met foutklassen (`ProviderError`, `ModelExhausted`, `AllModelsUnavailable`) en verplaats de bestaande Groq-logica naar een `GroqProvider` die dit contract volgt, met behoud van Retry-After/melding-parsing en daglimietdetectie.
- [x] 1.3 Implementeer `GeminiProvider` met modellenlijst (paginering, `models/`-prefix strippen), `generateContent` met `x-goog-api-key`, de `google_search`-tool bij zoeken en foutclassificatie van 429 naar daglimiet versus tijdelijke limiet met begrensde wachttijd en herpogingen.
- [x] 1.4 Implementeer `FallbackClient` in `agent/client.py` die providers in configuratievolgorde opbouwt, ontbrekende sleutels per provider overslaat, bij ontbreken van alle sleutels een fout met beide variabelenamen geeft en `chat_with_fallback` over modellen en providers laat lopen.

## 2. Integratie en geheimbeheer

- [x] 2.1 Pas `agent/main.py` aan om `FallbackClient` te gebruiken en de sleutelwaarden van alle providers door te geven aan de rapport- en dashboard-sanering.
- [x] 2.2 Pas `sanitize` in `agent/report.py` en de dashboardfuncties in `agent/dashboard.py` aan zodat meerdere geheime waarden worden verwijderd en lege waarden worden genegeerd.
- [x] 2.3 Geef `GEMINI_API_KEY` door in `.github/workflows/job-radar.yml` en werk de README bij met de Gemini-sleutel, secrets en het nieuwe `providers`-schema.

## 3. Tests

- [x] 3.1 Werk bestaande tests bij voor de nieuwe configuratiestructuur en het providercontract, inclusief validatiefouten voor ontbrekende of ongeldige providers.
- [x] 3.2 Voeg tests toe voor `GeminiProvider` met gemockte sessie: grounding-tool bij zoeken, geen tool bij scoring, sleutel in header, antwoordparsing, modellenlijst en daglimiet versus tijdelijke 429 met RetryInfo/Retry-After.
- [x] 3.3 Voeg tests toe voor `FallbackClient`: Groq uitgeput schakelt door naar Gemini, ontbrekende sleutel slaat alleen die provider over, beide sleutels ontbreken geeft fout met beide namen, en een falende modellenlijst bij één provider blokkeert de ander niet.
- [x] 3.4 Voeg tests toe die controleren dat zowel `GROQ_API_KEY`- als `GEMINI_API_KEY`-waarden uit rapporten en dashboardbestanden worden verwijderd en niet in foutmeldingen verschijnen.

## 4. Verificatie

- [x] 4.1 Draai de volledige testsuite en een `--dry-run` met de nieuwe configuratie.
- [x] 4.2 Controleer `config.json` en README op consistentie en draai `openspec validate` voor de change.
