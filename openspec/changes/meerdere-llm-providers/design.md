# Design

## Context

De huidige agent gebruikt één `GroqClient` (`agent/groq_client.py`) voor modelontdekking, fallback tussen Groq-modellen, herpogingen bij tijdelijke 429's en daglimietdetectie. Configuratie staat als twee top-level lijsten (`search_models`, `text_models`) in `config.json`. `discovery.py` en `scoring.py` roepen `client.chat_with_fallback(...)` aan; `main.py` maakt de client aan en geeft `GROQ_API_KEY` door aan de dashboard-sanering.

De gratis Groq-tier is de bottleneck gebleken. We willen een zoekfallback (Tavily) en een scoring-fallback (Google Gemini) toevoegen zonder de bestaande filtering, scoring, rapportage en dashboardweergave te raken. Een live test van Gemini liet zien dat de gratis tier geen `google_search`-grounding via de API ondersteunt voor Gemini 3-modellen en dat Gemini 2.5-modellen niet meer beschikbaar zijn voor nieuwe accounts; gewone tekstaanroepen werken wel. Tavily biedt 1.000 gratis zoekcredits per maand zonder creditcard.

## Goals / Non-Goals

**Goals:**

- Een geordende lijst providers in `config.json`, met fallback over modellen binnen een provider en daarna over providers, gescheiden voor zoeken en tekst/scoren.
- Groq als primaire provider voor zoeken en scoren, Tavily als zoekfallback (zonder LLM) en Google Gemini als scoring-fallback.
- Elke provider krijgt dezelfde bescherming: modellen (indien van toepassing) vooraf controleren, tijdelijke 429's begrensd opvangen, dag- en planlimieten direct overslaan.
- Geen enkele API-sleutel in logs, rapporten of publieke dashboardbestanden; ontbrekende sleutels schakelen alleen de betreffende provider uit.
- Bestaande tests en gedrag van ontdekking, filtering, scoring, rapportage en historie blijven werken.

**Non-Goals:**

- Geen extra providers (OpenRouter, Cerebras, Ollama, Brave) of een generiek plugin-systeem; de abstractie blijft klein en ondersteunt de drie bekende providernamen.
- Geen betaalde tiers of facturatieconfiguratie; de standaardconfiguratie gaat uit van gratis quota's. Gemini-grounding blijft wel configureerbaar voor wie later facturering inschakelt.
- Geen wijziging aan zoekprompts, queryopbouw, tijdvaklogica of dashboardindeling.
- Geen automatische scoring bij een latere run voor eerder gevonden vacatures; bestaande `data/jobs.json`-entries worden niet herschreven.

## Decisions

### 1. Providercontract en fallback-client

We splitsen de verantwoordelijkheden in drie lagen:

- `agent/providers/base.py`: een kleine abc `Provider` met `name`, `key_env`, `available_models()`, `models_for(kind)`, `chat(model, messages, *, web_search, max_tokens)` en `search(model, query, messages, *, domains, max_tokens)`, plus gedeelde foutklassen (`ProviderError`, `ModelExhausted`, `AllModelsUnavailable`). De standaard `search` roept `chat(..., web_search=True)` aan, zodat LLM-providers geen dubbele code nodig hebben.
- `agent/providers/groq.py`, `agent/providers/tavily.py` en `agent/providers/gemini.py`: provider-specifieke HTTP-aanroepen, modelnamen en foutclassificatie. `agent/groq_client.py` is verwijderd en de tests zijn bijgewerkt.
- `agent/client.py`: `FallbackClient` die de geordende providers uit de configuratie beheert, per run de modellen controleert en `search_with_fallback(...)` en `chat_with_fallback(...)` aanbiedt.

`FallbackClient` loopt voor een taak eerst door de bruikbare modellen van provider 1, dan provider 2, enzovoort. Een provider met een lege `search_models` of `text_models` wordt voor die taak overgeslagen zonder API-aanroep. Bij `ModelExhausted` of een andere `ProviderError` gaat hij verder naar het volgende model. Een provider waarvan alle modellen voor die taak uitgeput of onbekend zijn, wordt voor de rest van de run overgeslagen. De aanroep in `discovery.py` gebruikt `search_with_fallback` en geeft de zoektekst en het platformdomein mee; `scoring.py` blijft `chat_with_fallback(kind="text")` gebruiken.

Alternatief was om Tavily in de chatinterface te persen door een query uit de prompt te parseren; dat is fragiel en verbergt dat Tavily geen LLM is. Een aparte `search`-methode houdt het contract eerlijk en houdt de fallbacklogica op één plek.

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
    "name": "tavily",
    "enabled": true,
    "search_models": ["basic"],
    "text_models": []
  },
  {
    "name": "gemini",
    "enabled": true,
    "search_models": [],
    "text_models": ["gemini-3.5-flash-lite", "gemini-3.8-flash"]
  }
]
```

- De top-level velden `search_models` en `text_models` vervallen; een configuratie zonder geldige `providers` is een `ConfigError`.
- `config.py` valideert per provider: bekende `name` (`groq`, `tavily` of `gemini`), unieke namen, `enabled` als boolean en de aanwezigheid van beide modellijsten met niet-lege strings. Een lege lijst is toegestaan als de andere lijst gevuld is; beide leeg is een `ConfigError`. Voor `tavily` moet `text_models` leeg zijn. Ten minste één provider moet `search_models` hebben.
- De mapping van providernaam naar sleutelvariabele (`groq` → `GROQ_API_KEY`, `tavily` → `TAVILY_API_KEY`, `gemini` → `GEMINI_API_KEY`) staat in code, niet in `config.json`, zodat een configuratiebestand geen willekeurige omgevingsvariabele kan aanwijzen.
- De volgorde in `providers` is de prioriteit.

### 3. Tavily-aanroepen

`TavilyProvider` gebruikt `POST https://api.tavily.com/search`:

- **Authenticatie:** sleutel in de header `Authorization: Bearer <sleutel>`, nooit in de URL of foutmelding.
- **Verzoek:** `query` is de bestaande zoektekst (inclusief `site:`), `search_depth` is het geconfigureerde model (`basic` is standaard en kost 1 credit; `advanced` kost 2), `max_results` is 10, `topic` is `general` en `include_answer` staat uit. Het platformdomein wordt als `include_domains` meegegeven (het hostdeel vóór een eventueel pad).
- **Antwoord:** resultaten met titel, URL en snippet worden omgezet naar hetzelfde JSON-object `{"jobs": [...]}` als bij Groq, met de snippet als samenvatting. Titels of URL's die ontbreken worden overgeslagen. Er worden geen vacaturepagina's opgehaald.
- **Modelbeschikbaarheid:** Tavily heeft geen modellenlijst; `available_models()` geeft `None` zonder HTTP-aanroep en `models_for()` gebruikt de geconfigureerde zoekdiepte.
- **Foutclassificatie:** `432`/`433` (plan- of creditlimiet) markeert de zoekdiepte als uitgeput (`ModelExhausted`) zonder wachttijd. `429` is een tijdelijke limiet: wachttijd uit `Retry-After` of de foutmelding, begrensd door `max_retry_wait_seconds`, met herpogingen tot `max_retries`. Andere niet-2xx-statussen worden `ProviderError` met alleen statuscode en modelnaam.

### 4. Gemini-aanroepen

`GeminiProvider` gebruikt de Generative Language API (`https://generativelanguage.googleapis.com/v1beta`):

- **Authenticatie:** sleutel in de header `x-goog-api-key`, nooit als queryparameter, zodat de sleutel niet in URL's of foutmeldingen belandt.
- **Modellenlijst:** `GET /models` (met paginering via `pageToken`), namen zonder `models/`-prefix, en filteren op modellen die `generateContent` ondersteunen. Bij falen dezelfde waarschuwing en terugval op de geconfigureerde modellen als bij Groq.
- **Genereren:** `POST /models/{model}:generateContent` met `contents` opgebouwd uit de bestaande `messages` (`system`/`user`/`assistant`), en `generationConfig.maxOutputTokens = max_tokens`.
- **Webzoeken:** bij `web_search=True` de tool `{"google_search": {}}` meesturen; bij scoring geen tools. De prompt vraagt al om een JSON-object, dus `extract_json_object` in de aanroepers blijft werken. Tekst wordt verzameld uit alle tekst-parts van het eerste kandidaatantwoord.
- **Foutclassificatie:** een 429 met `RESOURCE_EXHAUSTED` wordt gecontroleerd op dagquotum (bijvoorbeeld een `QuotaFailure`-detail met `PerDay` in de `quotaId` of een daglimietmelding). Zo ja: `ModelExhausted` zonder wachttijd. Zo nee: tijdelijke limiet, wachttijd uit `RetryInfo.retryDelay` (bijvoorbeeld `"5s"`) of `Retry-After`, begrensd door `max_retry_wait_seconds`, en herpogingen tot `max_retries`. Andere niet-2xx-statussen worden `ProviderError` met alleen statuscode en modelnaam.

De gekozen modelnamen (`gemini-3.5-flash-lite` en `gemini-3.8-flash`) zijn de actuele modellen die voor nieuwe API-sleutels beschikbaar zijn; de modellenlijstcheck vangt toekomstige uitfasering op en de lijst kan zonder codewijziging in `config.json` worden aangepast. Let op: de gratis Gemini-tier ondersteunt `google_search`-grounding niet via de API voor Gemini 3 en nieuwer (alleen in Google AI Studio); Gemini 2.5-modellen zijn niet meer beschikbaar voor nieuwe accounts. Daarom staat `search_models` in de standaardconfiguratie leeg en dient Gemini alleen als scoring-fallback. Wie later facturering inschakelt, kan search-modellen invullen en de groundingcode blijft beschikbaar.

### 5. Opstarten en ontbrekende sleutels

`FallbackClient.from_environment(config)` bouwt alleen providers voor ingeschakelde configuratie-items met een niet-lege sleutel in de omgeving. Ontbreekt één sleutel, dan volgt een waarschuwing met de variabelenaam en draait de rest door. Heeft geen enkele ingeschakelde provider een sleutel, dan volgt direct een `ProviderError` die de namen van de verwachte variabelen (`GROQ_API_KEY`, `TAVILY_API_KEY`, `GEMINI_API_KEY`) noemt. Zijn er wel sleutels, maar is geen enkele actieve provider geconfigureerd voor zoeken, dan stopt de run eveneens met een `ProviderError` die de zoeksleutelvariabelen noemt. Daarna roept `main.py` net als nu één keer de beschikbaarheidscheck aan, die elke actieve provider afzonderlijk afhandelt.

### 6. Geheimbeheer in rapport en dashboard

`report.sanitize` en `dashboard.public_jobs`/`write_dashboard` accepteren naast één string ook een lijst of tuple met alle geladen sleutelwaarden. `main.py` verzamelt de waarden van alle provider-sleutelvariabelen uit de omgeving en geeft die door aan zowel de rapport- als dashboardopbouw, zodat ook een per ongeluk in een modelantwoord of foutmelding belande sleutel wordt verwijderd. Lege waarden worden genegeerd. Er komen geen sleutelwaarden in uitzonderingsteksten; HTTP-fouten noemen alleen provider, model en statuscode.

### 7. Workflow en documentatie

`.github/workflows/job-radar.yml` geeft `TAVILY_API_KEY: ${{ secrets.TAVILY_API_KEY }}` en `GEMINI_API_KEY: ${{ secrets.GEMINI_API_KEY }}` door naast de bestaande `GROQ_API_KEY`. De stap `Commit job history` staat vóór het uploaden en deployen van het dashboard, zodat een Pages-deployfout de bijgewerkte `data/jobs.json` niet meer laat verdwijnen. De README beschrijft het aanmaken van de Tavily- en Gemini-sleutel, het instellen van de secrets en het nieuwe `providers`-schema. `config.json` wordt omgezet naar de nieuwe structuur met Groq eerst, Tavily als zoekfallback en Gemini als scoring-fallback.

## Risks / Trade-offs

- **Gratis quota's:** Groq en Tavily hebben elk een eigen limiet (Tavily 1.000 zoekcredits per maand, 1 credit per `basic`-zoekopdracht). Beide zoekproviders kunnen op een drukke dag of aan het einde van de maand tegelijk uitgeput raken; dan blijft de bestaande trefwoord-fallback voor scoring over en levert zoeken tijdelijk geen nieuwe resultaten op.
- **Kwaliteit van Tavily-resultaten:** Tavily levert titel, URL en snippet, geen gestructureerde bedrijfs-, locatie- of datumvelden. Vacatures uit de Tavily-fallback hebben daardoor minder metadata dan die uit Groq; filtering en scoring werken wel op titel en samenvatting. `advanced`-zoekdiepte kan rijkere snippets geven tegen 2 credits per opdracht.
- **Gemini zonder gratis grounding:** standaard kan Gemini niet zoeken, alleen scoren. De zoekfallback hangt dus af van Tavily; zonder `TAVILY_API_KEY` valt de agent terug op Groq voor zoeken en kan een uitgeputte Groq-limiet niet worden opgevangen.
- **Uitgefaseerde modelnamen:** modelnamen veranderen regelmatig. De modellenlijstcheck voorkomt stille fouten, maar vereist wel onderhoud van `config.json`; Tavily gebruikt de modelnaam als zoekdiepte en heeft geen modellenlijst.
- **Breaking configuratiewijziging:** oude configuraties met top-level `search_models`/`text_models` werken niet meer. Dit wordt in dezelfde PR bijgewerkt in `config.json`, tests en README; er is geen achterwaartse compatibiliteit nodig omdat de enige configuratie in deze repo staat.
- **Extra latentie:** de modellenlijst van elke LLM-provider wordt bij elke run opgevraagd en mislukte pogingen lopen sequentieel. Dit is beperkt tot hooguit enkele extra HTTP-verzoeken per run; Tavily doet geen modellenlijstaanroep.
