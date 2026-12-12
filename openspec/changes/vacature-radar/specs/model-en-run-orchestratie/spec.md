# Spec Delta

## Purpose

Houdt de automatische runs betrouwbaar door tijdvakken te volgen, modellen vooraf te controleren en bij uitputting of uitfasering zonder handmatige ingreep over te schakelen.

## ADDED Requirements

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

### Requirement: Geheimen en foutisolatie

The system SHALL de API-sleutel uitsluitend uit een beveiligde omgevingsvariabele lezen en MUST deze nooit in logs of rapporten schrijven. Een fout in één zoekopdracht MAG de rest van de run niet afbreken.

#### Scenario: Sleutel ontbreekt
- **WHEN** de API-sleutel niet is ingesteld
- **THEN** de run stopt met een foutmelding die de naam van de variabele noemt, zonder de sleutelwaarde te tonen

#### Scenario: Eén zoekopdracht faalt
- **WHEN** één van meerdere zoekopdrachten een fout oplevert
- **THEN** de overige zoekopdrachten worden uitgevoerd en de fout wordt gelogd
