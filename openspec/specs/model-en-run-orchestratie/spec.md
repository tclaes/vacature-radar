# model-en-run-orchestratie Specification

## Purpose

Houdt de automatische runs betrouwbaar door tijdvakken te volgen, modellen vooraf te controleren en bij uitputting of uitfasering zonder handmatige ingreep over te schakelen.

## Requirements

### Requirement: Geschedulede tijdvakken

The system SHALL vier tijdvakken per dag uitvoeren, waarbij elk tijdvak hoogstens één keer per dag wordt verwerkt. Een overgeslagen trigger moet door een latere trigger in hetzelfde tijdvak worden ingehaald.

#### Scenario: Tweede trigger in hetzelfde tijdvak
- **WHEN** een tijdvak die dag al is verwerkt en een nieuwe trigger binnenkomt
- **THEN** de run beëindigt zich zonder opnieuw te zoeken of te scoren

#### Scenario: Gemiste trigger wordt ingehaald
- **WHEN** een tijdvak nog niet is verwerkt en een latere trigger binnenkomt
- **THEN** de run verwerkt dat tijdvak alsnog

### Requirement: Modelbeschikbaarheidscheck

The system SHALL bij elke run de beschikbare modellen opvragen en geconfigureerde modellen die niet meer bestaan overslaan met een waarschuwing, voordat zoek- of scoreopdrachten worden verzonden.

#### Scenario: Uitgefaseerd model
- **WHEN** een geconfigureerd model niet voorkomt in de lijst van beschikbare modellen
- **THEN** het model wordt overgeslagen, er verschijnt een waarschuwing en de run gebruikt een beschikbaar alternatief

#### Scenario: Modellijst niet opvraagbaar
- **WHEN** de modellijst niet kan worden opgehaald
- **THEN** de run waarschuwt en probeert de geconfigureerde modellen direct

### Requirement: Fallback tussen modellen

The system SHALL beschikken over een geordende lijst van zoekmodellen en een geordende lijst van tekstmodellen, en bij een uitgeput quotum of een fout automatisch het volgende model gebruiken.

#### Scenario: Daglimiet bereikt
- **WHEN** een zoekmodel zijn dagmaximum heeft bereikt
- **THEN** de run schakelt over naar het volgende zoekmodel in de lijst

#### Scenario: Alle modellen uitgeput
- **WHEN** alle modellen in een lijst onbeschikbaar zijn
- **THEN** de run rapporteert dat geen model beschikbaar is en past de trefwoord fallback uit de profiel-matching spec toe

### Requirement: Tijdelijke rate limits worden opgewacht

The system SHALL bij een tijdelijke 429 van Groq maximaal het geconfigureerde aantal herpogingen uitvoeren. De wachttijd MOET komen uit de `Retry-After`-header of het foutbericht en MAG niet hoger zijn dan het geconfigureerde maximum. Een 429 voor een daglimiet MAG niet worden herprobeerd en MUST direct leiden tot het volgende model.

#### Scenario: Tijdelijke limiet met Retry-After
- **WHEN** een zoekopdracht een 429 terugkrijgt met `Retry-After: 2`
- **THEN** de agent wacht hoogstens twee seconden en herhaalt dezelfde opdracht

#### Scenario: Tijdelijke limiet met melding in het antwoord
- **WHEN** een 429 geen header heeft maar het bericht "try again in 5s" bevat
- **THEN** de agent wacht hoogstens vijf seconden en herhaalt de opdracht

#### Scenario: Daglimiet
- **WHEN** een model een 429 terugkrijgt met een melding over de daglimiet
- **THEN** de agent markeert dat model als uitgeput en schakelt over zonder extra wachttijd

#### Scenario: Pogingen uitgeput
- **WHEN** alle herpogingen een tijdelijke 429 opleveren
- **THEN** de agent rapporteert de fout en gaat door naar het volgende model of de trefwoord fallback

### Requirement: Pauze tussen zoekopdrachten

The system SHALL tussen opeenvolgende zoekopdrachten binnen één run een configureerbare pauze inlassen.

#### Scenario: Meerdere zoekopdrachten
- **WHEN** een run vier zoekopdrachten uitvoert en de pauze twee seconden is
- **THEN** er zitten drie pauzes van twee seconden tussen de zoekopdrachten

### Requirement: Geheimen en foutisolatie

The system SHALL de API-sleutel uitsluitend uit een beveiligde omgevingsvariabele lezen en MUST deze nooit in logs of rapporten schrijven. Een fout in één zoekopdracht MAG de rest van de run niet afbreken.

#### Scenario: Sleutel ontbreekt
- **WHEN** de API-sleutel niet is ingesteld
- **THEN** de run stopt met een foutmelding die de naam van de variabele noemt, zonder de sleutelwaarde te tonen

#### Scenario: Eén zoekopdracht faalt
- **WHEN** één van meerdere zoekopdrachten een fout oplevert
- **THEN** de overige zoekopdrachten worden uitgevoerd en de fout wordt gelogd
