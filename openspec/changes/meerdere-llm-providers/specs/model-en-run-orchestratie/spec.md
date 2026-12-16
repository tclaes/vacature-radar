# Spec Delta

## ADDED Requirements

### Requirement: Providerconfiguratie

The system SHALL de LLM-providers uit een geordende lijst `providers` in `config.json` lezen, waarbij elke provider een `name`, `enabled`, `search_models` en `text_models` bevat. De volgorde in de lijst MUST de fallbackprioriteit bepalen en de configuratie MUST bij een onbekende providernaam of een ontbrekend of ongeldig veld een duidelijke `ConfigError` geven voordat zoek- of scoreopdrachten worden verzonden.

#### Scenario: Meerdere providers in volgorde
- **WHEN** `providers` bevat eerst een ingeschakelde Groq-provider en daarna een ingeschakelde Gemini-provider
- **THEN** de agent probeert Groq als eerste en Gemini pas nadat Groq geen bruikbaar model meer heeft

#### Scenario: Uitgeschakelde provider
- **WHEN** een provider in `providers` de waarde `"enabled": false` heeft
- **THEN** de agent slaat die provider over en gebruikt geen modellen of API-sleutel ervan

#### Scenario: Ongeldige providerconfiguratie
- **WHEN** `providers` ontbreekt of een provider heeft een onbekende `name` of mist `search_models`
- **THEN** het laden van de configuratie stopt met een foutmelding die de betreffende provider of het ontbrekende veld noemt

## MODIFIED Requirements

### Requirement: Modelbeschikbaarheidscheck

The system SHALL bij elke run per ingeschakelde provider met een beschikbare API-sleutel de beschikbare modellen opvragen en geconfigureerde modellen die niet meer bestaan overslaan met een waarschuwing, voordat zoek- of scoreopdrachten worden verzonden. Een fout bij het opvragen van de modellijst van de ene provider MAG de beschikbaarheidscheck van andere providers niet verhinderen.

#### Scenario: Uitgefaseerd model
- **WHEN** een geconfigureerd model niet voorkomt in de lijst van beschikbare modellen van zijn provider
- **THEN** het model wordt overgeslagen, er verschijnt een waarschuwing en de run gebruikt een beschikbaar alternatief binnen dezelfde provider of een volgende provider

#### Scenario: Modellijst niet opvraagbaar
- **WHEN** de modellijst van een provider niet kan worden opgehaald
- **THEN** de run waarschuwt voor die provider en probeert de geconfigureerde modellen van die provider direct, terwijl de overige providers hun eigen modellijst opvragen

#### Scenario: Provider zonder sleutel
- **WHEN** de API-sleutel van een ingeschakelde provider niet is ingesteld
- **THEN** de run slaat die provider over zonder de modellijst op te vragen en controleert de overige providers wel

### Requirement: Fallback tussen modellen

The system SHALL per provider een geordende lijst van zoekmodellen en een geordende lijst van tekstmodellen gebruiken en bij een uitgeput quotum of een fout automatisch eerst het volgende model binnen dezelfde provider en daarna de volgende ingeschakelde provider proberen. Een provider met uitgeput dagquotum of ontbrekende sleutel MUST voor de rest van de run worden overgeslagen zodra geen bruikbaar model meer over is.

#### Scenario: Daglimiet bereikt
- **WHEN** een zoekmodel bij de eerste provider zijn dagmaximum heeft bereikt en die provider heeft nog een ander zoekmodel
- **THEN** de run probeert eerst het volgende zoekmodel van dezelfde provider en pas daarna de volgende provider

#### Scenario: Alle modellen uitgeput
- **WHEN** alle geconfigureerde zoekmodellen van de eerste provider onbeschikbaar zijn en de tweede provider heeft een bruikbaar model
- **THEN** de run schakelt over naar het zoekmodel van de tweede provider

#### Scenario: Alle providers uitgeput
- **WHEN** geen enkel zoekmodel of tekstmodel bij enige ingeschakelde provider beschikbaar is
- **THEN** de run rapporteert per soort dat geen model beschikbaar is en past bij scoring de trefwoord fallback uit de profiel-matching spec toe

### Requirement: Tijdelijke rate limits worden opgewacht

The system SHALL bij een tijdelijke 429 van een willekeurige provider maximaal het geconfigureerde aantal herpogingen uitvoeren. De wachttijd MOET komen uit de `Retry-After`-header, de `RetryInfo`-detail of een melding over een korte wachttijd in het antwoord, en MAG niet hoger zijn dan het geconfigureerde maximum. Een 429 voor een daglimiet MOET worden herkend aan de foutmelding of quotumdetails en MAG niet worden herprobeerd; die MUST direct leiden tot het volgende model of de volgende provider.

#### Scenario: Tijdelijke limiet met Retry-After
- **WHEN** een zoekopdracht bij Groq of Gemini een 429 terugkrijgt met `Retry-After: 2`
- **THEN** de agent wacht hoogstens twee seconden en herhaalt dezelfde opdracht

#### Scenario: Tijdelijke limiet met melding in het antwoord
- **WHEN** een 429 geen header heeft maar de melding "try again in 5s" of een `RetryInfo`-vertraging van 5 seconden bevat
- **THEN** de agent wacht hoogstens vijf seconden en herhaalt de opdracht

#### Scenario: Daglimiet
- **WHEN** een model een 429 terugkrijgt met een melding over de daglimiet of een dagquotum in de foutdetails
- **THEN** de agent markeert dat model als uitgeput en schakelt over zonder extra wachttijd

#### Scenario: Pogingen uitgeput
- **WHEN** alle herpogingen een tijdelijke 429 opleveren
- **THEN** de agent rapporteert de fout en gaat door naar het volgende model, de volgende provider of de trefwoord fallback

### Requirement: Geheimen en foutisolatie

The system SHALL de API-sleutels uitsluitend uit de beveiligde omgevingsvariabelen `GROQ_API_KEY` en `GEMINI_API_KEY` lezen en MUST deze nooit in logs, rapporten of publieke dashboardbestanden schrijven. Een ontbrekende sleutel van één provider MAG alleen die provider uitschakelen; als geen enkele ingeschakelde provider een sleutel heeft, MUST de run stoppen met een foutmelding die de namen van de betreffende omgevingsvariabelen noemt. Een fout in één zoekopdracht MAG de rest van de run niet afbreken.

#### Scenario: Sleutel ontbreekt
- **WHEN** geen van de ingeschakelde providers een API-sleutel in de omgeving heeft
- **THEN** de run stopt met een foutmelding die `GROQ_API_KEY` en `GEMINI_API_KEY` noemt, zonder sleutelwaarden te tonen

#### Scenario: Eén sleutel ontbreekt
- **WHEN** `GROQ_API_KEY` ontbreekt maar `GEMINI_API_KEY` is ingesteld en de Gemini-provider is ingeschakeld
- **THEN** de run slaat de Groq-provider over en voert de opdrachten uit met Gemini

#### Scenario: Sleutel in publieke uitvoer
- **WHEN** de waarde van een ingestelde providersleutel voorkomt in tekst die naar het dashboard of rapport gaat
- **THEN** de waarde wordt verwijderd voordat het bestand wordt geschreven

#### Scenario: Eén zoekopdracht faalt
- **WHEN** één van meerdere zoekopdrachten na alle fallbacks een fout oplevert
- **THEN** de overige zoekopdrachten worden uitgevoerd en de fout wordt gelogd zonder sleutelwaarden
