# Design

## Context

De huidige agent gebruikt één `GroqClient` (`agent/groq_client.py`) voor modelontdekking, fallback tussen Groq-modellen, herpogingen bij tijdelijke 429's en daglimietdetectie. Configuratie staat als twee top-level lijsten (`search_models`, `text_models`) in `config.json`. `discovery.py` en `scoring.py` roepen `client.chat_with_fallback(...)` aan; `main.py` maakt de client aan en geeft `GROQ_API_KEY` door aan de dashboard-sanering.

De gratis Groq-tier is de bottleneck gebleken. We willen een tweede provider (Google Gemini via de Generative Language API) toevoegen zonder de aanroepers in `discovery.py` en `scoring.py` te wijzigen en zonder bestaande historie of dashboardweergave te raken.

## Goals / Non-Goals

**Goals:**

- Een geordende lijst providers in `config.json`, met fallback over modellen binnen een provider en daarna over providers.
- Google Gemini als tweede provider voor zowel webzoeken (via de `google_search`-groundingtool) als JSON-scoring.
- Elke provider krijgt dezelfde bescherming: modellen vooraf controleren, tijdelijke 429's begrensd opvangen, daglimieten direct overslaan.
- Geen enkele API-sleutel in logs, rapporten of publieke dashboardbestanden; ontbrekende sleutels schakelen alleen de betreffende provider uit.
- Bestaande tests en gedrag van ontdekking, filtering, scoring, rapportage en historie blijven werken.

**Non-Goals:**

- Geen automatische scoring bij een latere run voor eerder gevonden vacatures; bestaande `data/jobs.json`-entries worden niet herschreven.
- Geen extra providers (OpenRouter, Cerebras, Ollama) of een generiek plugin-systeem; de abstractie blijft klein en ondersteunt de twee bekende providernamen.
- Geen wijziging aan zoekprompts, queryopbouw, tijdvaklogica of dashboardindeling.
- Geen betaalde tiers of facturatieconfiguratie; de fallback gaat uit van gratis quota's.

## Decisions

### 1. Providercontract en fallback-client

We splitsen de verantwoordelijkheden in drie lagen:

- `agent/providers/base.py`: een klein protocol/abc `Provider` met `name`, `key_env`, `available_models()`, `models_for(kind)` en `chat(model, messages, *, web_search, max_tokens)`, plus gedeelde foutklassen (`ProviderError`, `ModelExhausted`, `AllModelsUnavailable`).
- `agent/providers/groq.py` en `agent/providers/gemini.py`: provider-specifieke HTTP-aanroepen, modelnamen en foutclassificatie. De bestaande `GroqClient`-logica verhuist hierheen; `agent/groq_client.py` blijft desgewenst als dunne compatibiliteitsimport of verdwijnt en de tests worden bijgewerkt.
- `agent/client.py`: `FallbackClient` die de geordende providers uit de configuratie beheert, per run de modellen controleert en `chat_with_fallback(...)` aanbiedt met dezelfde signatuur als nu.

`FallbackClient.chat_with_fallback` loopt eerst door de bruikbare modellen van provider 1, dan provider 2. Bij `ModelExhausted` of een andere `ProviderError` gaat hij verder naar het volgende model. Een provider waarvan alle modellen voor die soort uitgeput of onbekend zijn, wordt voor de rest van de run overgeslagen. De aanroepen in `discovery.py` en `scoring.py` blijven ongewijzigd.

Alternatief was om in elke aanroeper een lijst clients af te lopen; dat dupliceert fallbacklogica en maakt foutisolatie lastiger te testen. Een generiek plugin-register is overkill voor twee providers met vaste namen en sleutelvariabelen.

### 2. Configuratieschema

`config.json` krijgt:

```json
"providers": [
  {
    "name": "groq",
    "enabled": true,
    "search_models": ["openai/gpt-oss-120b", "openai/gpt-oss-20b"],
    "text_models": ["qwen/qwen3-32b", "openai/gpt-oss-20b", "openai/gpt-oss-120b"]
  },
  {
    "name": "gemini",
    "enabled": true,
    "search_models": ["gemini-3.5-flash-lite", "gemini-3.8-flash"],
    "text_models": ["gemini-3.5-flash-lite", "gemini-3.8-flash"]
  }
]
```

- De top-level velden `search_models` en `text_models` vervallen; een configuratie zonder geldige `providers` is een `ConfigError`.
- `config.py` valideert per provider: bekende `name` (`groq` of `gemini`), unieke namen, `enabled` als boolean en beide modellijsten als niet-lege lijst niet-lege strings. De mapping van providernaam naar sleutelvariabele (`groq` → `GROQ_API_KEY`, `gemini` → `GEMINI_API_KEY`) staat in code, niet in `config.json`, zodat een configuratiebestand geen willekeurige omgevingsvariabele kan aanwijzen.
- De volgorde in `providers` is de prioriteit.

### 3. Gemini-aanroepen

`GeminiProvider` gebruikt de Generative Language API (`https://generativelanguage.googleapis.com/v1beta`):

- **Authenticatie:** sleutel in de header `x-goog-api-key`, nooit als queryparameter, zodat de sleutel niet in URL's of foutmeldingen belandt.
- **Modellenlijst:** `GET /models` (met paginering via `pageToken`), namen zonder `models/`-prefix, en filteren op modellen die `generateContent` ondersteunen. Bij falen dezelfde waarschuwing en terugval op de geconfigureerde modellen als bij Groq.
- **Genereren:** `POST /models/{model}:generateContent` met `contents` opgebouwd uit de bestaande `messages` (`system`/`user`/`assistant`), en `generationConfig.maxOutputTokens = max_tokens`.
- **Webzoeken:** bij `web_search=True` de tool `{"google_search": {}}` meesturen; bij scoring geen tools. De prompt vraagt al om een JSON-object, dus `extract_json_object` in de aanroepers blijft werken. Tekst wordt verzameld uit alle tekst-parts van het eerste kandidaatantwoord.
- **Foutclassificatie:** een 429 met `RESOURCE_EXHAUSTED` wordt gecontroleerd op dagquotum (bijvoorbeeld een `QuotaFailure`-detail met `PerDay` in de `quotaId` of een daglimietmelding). Zo ja: `ModelExhausted` zonder wachttijd. Zo nee: tijdelijke limiet, wachttijd uit `RetryInfo.retryDelay` (bijvoorbeeld `"5s"`) of `Retry-After`, begrensd door `max_retry_wait_seconds`, en herpogingen tot `max_retries`. Andere niet-2xx-statussen worden `ProviderError` met alleen statuscode en modelnaam.

De gekozen modelnamen (`gemini-3.5-flash-lite` en `gemini-3.8-flash`) zijn de actuele modellen die voor nieuwe API-sleutels beschikbaar zijn; de modellenlijstcheck vangt toekomstige uitfasering op en de lijst kan zonder codewijziging in `config.json` worden aangepast. Let op: de gratis Gemini-tier ondersteunt `google_search`-grounding niet via de API voor Gemini 3 en nieuwer (alleen in Google AI Studio); Gemini 2.5-modellen zijn niet meer beschikbaar voor nieuwe accounts. In de gratis tier werkt Gemini daardoor alleen als scoring-fallback; voor zoekfallback is een project met facturering nodig.

### 4. Opstarten en ontbrekende sleutels

`FallbackClient.from_environment(config)` bouwt alleen providers voor ingeschakelde configuratie-items met een niet-lege sleutel in de omgeving. Ontbreekt één sleutel, dan volgt een waarschuwing met de variabelenaam en draait de rest door. Heeft geen enkele ingeschakelde provider een sleutel, dan volgt direct een `ProviderError` die de namen van de verwachte variabelen (`GROQ_API_KEY`, `GEMINI_API_KEY`) noemt. Daarna roept `main.py` net als nu één keer de beschikbaarheidscheck aan, die elke actieve provider afzonderlijk afhandelt.

### 5. Geheimbeheer in rapport en dashboard

`report.sanitize` en `dashboard.public_jobs`/`write_dashboard` accepteren naast één string ook een lijst of tuple met alle geladen sleutelwaarden. `main.py` verzamelt de waarden van alle provider-sleutelvariabelen uit de omgeving en geeft die door aan zowel de rapport- als dashboardopbouw, zodat ook een per ongeluk in een modelantwoord of foutmelding belande sleutel wordt verwijderd. Lege waarden worden genegeerd. Er komen geen sleutelwaarden in uitzonderingsteksten; HTTP-fouten noemen alleen provider, model en statuscode.

### 6. Workflow en documentatie

`.github/workflows/job-radar.yml` geeft `GEMINI_API_KEY: ${{ secrets.GEMINI_API_KEY }}` door naast de bestaande `GROQ_API_KEY`. De README beschrijft het aanmaken van de Gemini-sleutel, het instellen van beide secrets en het nieuwe `providers`-schema. `config.json` wordt omgezet naar de nieuwe structuur met Groq eerst en Gemini als tweede.

## Risks / Trade-offs

- **Gemini-quotum en regio's:** de gratis tier heeft eigen dag- en minutelimieten en ondersteunt geen `google_search`-grounding via de API; de foutclassificatie en fallback vangen dit op, maar beide providers kunnen op een drukke dag tegelijk uitgeput raken. Dan blijft de bestaande trefwoord-fallback over.
- **Kwaliteit van grounding-URL's:** Gemini's `google_search`-grounding kan bronlinks als redirect-URL's of met citaten teruggeven, waardoor de gevraagde directe vacature-URL niet altijd eenvoudig te extraheren is. De eerste live run moet hierop gecontroleerd worden; de bestaande prompt vraagt expliciet om directe URL's en `normalize_job` accepteert elke URL.
- **Uitgefaseerde modelnamen:** modelnamen veranderen regelmatig. De modellenlijstcheck voorkomt stille fouten, maar vereist wel onderhoud van `config.json`.
- **Breaking configuratiewijziging:** oude configuraties met top-level `search_models`/`text_models` werken niet meer. Dit wordt in dezelfde PR bijgewerkt in `config.json`, tests en README; er is geen achterwaartse compatibiliteit nodig omdat de enige configuratie in deze repo staat.
- **Extra latentie:** de modellenlijst van elke provider wordt bij elke run opgevraagd en mislukte pogingen lopen sequentieel. Dit is beperkt tot hooguit enkele extra HTTP-verzoeken per run.
