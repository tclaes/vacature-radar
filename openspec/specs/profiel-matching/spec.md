# profiel-matching Specification

## Purpose

Geeft elke nieuwe vacature een consistente score met uitleg op basis van het opgeslagen profiel, zodat de gebruiker snel kan beslissen waar aandacht naartoe gaat.

## Requirements

### Requirement: Profiel als bron van criteria

The system SHALL alle matchcriteria laden uit één profielbestand met rollen, vaardigheden, locatie, salarisverwachting en uitsluitcriteria. The system MUST duidelijk falen wanneer het profielbestand ontbreekt of ongeldig is, zonder een run met een leeg profiel voort te zetten.

#### Scenario: Geldig profiel
- **WHEN** het profielbestand bestaat en valide is
- **THEN** de run gebruikt uitsluitend de criteria uit dat bestand voor scoring

#### Scenario: Ontbrekend profiel
- **WHEN** het profielbestand ontbreekt
- **THEN** de run stopt met een foutmelding die het ontbrekende bestand benoemt

### Requirement: Score met uitleg

The system SHALL voor elke gescoorde vacature een numerieke score, een korte reden en een lijst met ontbrekende vaardigheden vastleggen.

#### Scenario: Vacature wordt gescoord
- **WHEN** een nieuwe vacature door de relevantiefilter komt
- **THEN** het rapport bevat een score, een reden en eventuele ontbrekende vaardigheden

#### Scenario: Geen ontbrekende vaardigheden
- **WHEN** een vacature volledig aansluit op het profiel
- **THEN** het rapport bevat een lege lijst met ontbrekende vaardigheden

### Requirement: Drempelwaarde

The system SHALL vacatures met een score gelijk aan of hoger dan de geconfigureerde drempel als relevant markeren en lagere scores als niet-relevant, waarbij beide in de historie worden bewaard.

#### Scenario: Score boven drempel
- **WHEN** een vacature 72 scoort en de drempel 60 is
- **THEN** de vacature wordt als relevant gemarkeerd

#### Scenario: Score onder drempel
- **WHEN** een vacature 55 scoort en de drempel 60 is
- **THEN** de vacature wordt als niet-relevant gemarkeerd en niet opnieuw gescoord in latere runs

### Requirement: Scoring zonder model

The system SHALL een trefwoordgebaseerde score toepassen wanneer geen geschikt taalmodel beschikbaar is, en in het rapport aangeven dat de score alleen op trefwoorden berust.

#### Scenario: Geen model beschikbaar
- **WHEN** alle geconfigureerde modellen onbeschikbaar zijn
- **THEN** de run maakt een trefwoordscore en markeert die als `keyword-only`
