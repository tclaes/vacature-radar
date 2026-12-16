# Spec Delta

## ADDED Requirements

### Requirement: Providerconfiguratie

The system SHALL de providers uit een geordende lijst `providers` in `config.json` lezen, met per provider een `name`, `enabled`, `search_models` en `text_models`. De volgorde MUST de fallbackprioriteit bepalen en ongeldige configuratie MUST een duidelijke `ConfigError` geven voordat zoek- of scoreopdrachten worden verzonden.

#### Scenario: Meerdere providers in volgorde
- **WHEN** `providers` bevat eerst een ingeschakelde Groq-provider, daarna Tavily en daarna Gemini
- **THEN** de agent probeert voor zoeken Groq als eerste en Tavily daarna, en voor scoren Groq als eerste en Gemini daarna

#### Scenario: Uitgeschakelde provider
- **WHEN** een provider in `providers` de waarde `"enabled": false` heeft
- **THEN** de agent slaat die provider over en gebruikt geen modellen of API-sleutel ervan

#### Scenario: Ongeldige providerconfiguratie
- **WHEN** `providers` ontbreekt, een provider heeft een onbekende `name`, of een provider mist `search_models` of `text_models`
- **THEN** het laden van de configuratie stopt met een foutmelding die de betreffende provider of het ontbrekende veld noemt

### Requirement: Providermogelijkheden

The system SHALL per provider bepalen of deze kan zoeken (`search_models` gevuld) of scoren (`text_models` gevuld). Een lijst MAG leeg zijn, beiden leeg MUST een `ConfigError` geven, Tavily MUST alleen zoeken en ten minste één provider MUST `search_models` hebben.

#### Scenario: Provider zonder taakmodellen
- **WHEN** een ingeschakelde provider een lege `search_models` of lege `text_models` heeft
- **THEN** de agent slaat die provider voor die taak over zonder API-aanroep en gebruikt de provider wel voor de taak waarvoor modellen zijn geconfigureerd

#### Scenario: Tavily alleen zoeken
- **WHEN** de Tavily-provider niet-lege `text_models` heeft
- **THEN** het laden van de configuratie stopt met een `ConfigError` die `text_models` noemt

#### Scenario: Geen enkele zoekprovider
- **WHEN** geen enkele provider in `providers` niet-lege `search_models` heeft
- **THEN** het laden van de configuratie stopt met een `ConfigError` die `search_models` noemt

### Requirement: Tavily-zoekfallback

The system SHALL bij een zoekopdracht zonder bruikbaar Groq-zoekmodel Tavily Search (`POST https://api.tavily.com/search`) gebruiken met de sleutel in de `Authorization: Bearer`-header, het geconfigureerde zoekmodel als `search_depth`, maximaal 10 resultaten en de platformdomeinen als domeinfilter. De resultaten MUST als JSON-object met `jobs` (titel, URL en snippet als samenvatting) aan de bestaande vacaturenormalisatie worden aangeboden zonder vacaturepagina's op te halen.

#### Scenario: Groq-zoekmodel uitgeput
- **WHEN** alle Groq-zoekmodellen zijn uitgeput en Tavily heeft een ingestelde sleutel
- **THEN** de zoekopdracht wordt via Tavily uitgevoerd en de gevonden titels, URL's en snippets worden genormaliseerd tot vacatures

#### Scenario: Tavily-resultaat zonder titel of URL
- **WHEN** een Tavily-resultaat geen titel of geen URL bevat
- **THEN** dat resultaat wordt overgeslagen en de overige resultaten worden verwerkt

#### Scenario: Tavily-credietlimiet bereikt
- **WHEN** Tavily een `432` of `433` teruggeeft
- **THEN** markeert de agent die zoekdiepte als uitgeput en schakelt zonder wachttijd door naar de volgende provider of meldt dat geen zoekmodel beschikbaar is

## MODIFIED Requirements

### Requirement: Modelbeschikbaarheidscheck

The system SHALL bij elke run per ingeschakelde provider met een beschikbare API-sleutel de beschikbare modellen opvragen en geconfigureerde modellen die niet meer bestaan overslaan met een waarschuwing, voordat zoek- of scoreopdrachten worden verzonden. Een provider zonder modellenlijst MUST zonder fout de geconfigureerde waarden gebruiken. Een fout bij het opvragen van de modellijst van de ene provider MAG de beschikbaarheidscheck van andere providers niet verhinderen.

#### Scenario: Uitgefaseerd model
- **WHEN** een geconfigureerd model niet voorkomt in de lijst van beschikbare modellen van zijn provider
- **THEN** het model wordt overgeslagen, er verschijnt een waarschuwing en de run gebruikt een beschikbaar alternatief binnen dezelfde provider of een volgende provider

#### Scenario: Provider zonder modellenlijst
- **WHEN** Tavily is ingeschakeld met een sleutel en de modellenlijst wordt gecontroleerd
- **THEN** er vindt geen modellenlijstaanroep plaats en gebruikt Tavily de geconfigureerde zoekdiepte

#### Scenario: Modellijst niet opvraagbaar
- **WHEN** de modellijst van een provider niet kan worden opgehaald
- **THEN** de run waarschuwt voor die provider en probeert de geconfigureerde modellen van die provider direct, terwijl de overige providers hun eigen modellijst opvragen

#### Scenario: Provider zonder sleutel
- **WHEN** de API-sleutel van een ingeschakelde provider niet is ingesteld
- **THEN** de run slaat die provider over zonder de modellijst op te vragen en controleert de overige providers wel

### Requirement: Fallback tussen modellen

The system SHALL per provider een geordende lijst van zoekmodellen en een geordende lijst van tekstmodellen gebruiken en bij een uitgeput quotum of een fout automatisch eerst het volgende model binnen dezelfde provider en daarna de volgende ingeschakelde provider voor die taak proberen. Een provider zonder bruikbaar model voor de taak, met uitgeput dagquotum of ontbrekende sleutel MUST voor de rest van de run voor die taak worden overgeslagen.

#### Scenario: Daglimiet bereikt
- **WHEN** een zoekmodel bij Groq zijn dagmaximum heeft bereikt en Groq heeft nog een ander zoekmodel
- **THEN** de run probeert eerst het volgende Groq-zoekmodel en pas daarna Tavily

#### Scenario: Alle Groq-zoekmodellen uitgeput
- **WHEN** alle geconfigureerde zoekmodellen van Groq onbeschikbaar zijn en Tavily heeft een ingestelde sleutel
- **THEN** de run schakelt voor zoeken over op Tavily

#### Scenario: Scoring valt terug op Gemini
- **WHEN** alle Groq-tekstmodellen uitgeput zijn en Gemini heeft een bruikbaar tekstmodel
- **THEN** de run slaat Tavily voor tekst over en schakelt voor scoren over op Gemini

#### Scenario: Alle modellen uitgeput
- **WHEN** geen enkel zoekmodel of tekstmodel bij enige ingeschakelde provider beschikbaar is
- **THEN** de run rapporteert per soort dat geen model beschikbaar is en past bij scoring de trefwoord fallback uit de profiel-matching spec toe

### Requirement: Tijdelijke rate limits worden opgewacht

The system SHALL bij een tijdelijke 429 van Groq, Tavily of Gemini maximaal het geconfigureerde aantal herpogingen uitvoeren. De wachttijd MOET komen uit de `Retry-After`-header, de `RetryInfo`-detail of een melding over een korte wachttijd in het antwoord, en MAG niet hoger zijn dan het geconfigureerde maximum. Een 429 voor een daglimiet of een Tavily `432`/`433` voor een plan- of creditlimiet MOET worden herkend en MAG niet worden herprobeerd; die MUST direct leiden tot het volgende model of de volgende provider.

#### Scenario: Tijdelijke limiet met Retry-After
- **WHEN** een zoek- of scoreopdracht bij Groq, Tavily of Gemini een 429 terugkrijgt met `Retry-After: 2`
- **THEN** de agent wacht hoogstens twee seconden en herhaalt dezelfde opdracht

#### Scenario: Tijdelijke limiet met melding in het antwoord
- **WHEN** een 429 geen header heeft maar de melding "try again in 5s" of een `RetryInfo`-vertraging van 5 seconden bevat
- **THEN** de agent wacht hoogstens vijf seconden en herhaalt de opdracht

#### Scenario: Daglimiet
- **WHEN** een model een 429 terugkrijgt met een melding over de daglimiet of een dagquotum in de foutdetails, of Tavily een `432`/`433` teruggeeft
- **THEN** de agent markeert dat model als uitgeput en schakelt over zonder extra wachttijd

#### Scenario: Pogingen uitgeput
- **WHEN** alle herpogingen een tijdelijke 429 opleveren
- **THEN** de agent rapporteert de fout en gaat door naar het volgende model, de volgende provider of de trefwoord fallback

### Requirement: Geheimen en foutisolatie

The system SHALL de API-sleutels uitsluitend uit de beveiligde omgevingsvariabelen `GROQ_API_KEY`, `TAVILY_API_KEY` en `GEMINI_API_KEY` lezen en MUST deze nooit in logs, rapporten of publieke dashboardbestanden schrijven. Een ontbrekende sleutel van één provider MAG alleen die provider uitschakelen; als geen enkele ingeschakelde provider een sleutel heeft, MUST de run stoppen met een foutmelding die de namen van de betreffende omgevingsvariabelen noemt. Als wel een sleutel aanwezig is maar geen enkele actieve provider kan zoeken, MUST de run stoppen met een foutmelding die de zoeksleutelvariabelen noemt. Een fout in één zoekopdracht MAG de rest van de run niet afbreken.

#### Scenario: Sleutel ontbreekt
- **WHEN** geen van de ingeschakelde providers een API-sleutel in de omgeving heeft
- **THEN** de run stopt met een foutmelding die `GROQ_API_KEY`, `TAVILY_API_KEY` en `GEMINI_API_KEY` noemt, zonder sleutelwaarden te tonen

#### Scenario: Eén sleutel ontbreekt
- **WHEN** `TAVILY_API_KEY` ontbreekt maar `GROQ_API_KEY` is ingesteld en de Groq-provider is ingeschakeld
- **THEN** de run slaat de Tavily-provider over en voert zoek- en scoreopdrachten uit met de overige providers

#### Scenario: Alleen een scoring-sleutel ingesteld
- **WHEN** alleen `GEMINI_API_KEY` is ingesteld terwijl de Gemini-provider geen `search_models` heeft en er geen sleutel voor een zoekprovider aanwezig is
- **THEN** de run stopt met een foutmelding die `GROQ_API_KEY` en `TAVILY_API_KEY` noemt, zonder sleutelwaarden te tonen

#### Scenario: Sleutel in publieke uitvoer
- **WHEN** de waarde van een ingestelde providersleutel voorkomt in tekst die naar het dashboard of rapport gaat
- **THEN** de waarde wordt verwijderd voordat het bestand wordt geschreven

#### Scenario: Eén zoekopdracht faalt
- **WHEN** één van meerdere zoekopdrachten na alle fallbacks een fout oplevert
- **THEN** de overige zoekopdrachten worden uitgevoerd en de fout wordt gelogd zonder sleutelwaarden
