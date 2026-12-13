# vacature-rapportage Specification

## Purpose

Bewaart gevonden vacatures, scores en rungegevens in een stabiel en leesbaar formaat, zodat de gebruiker per tijdvak kan terugvinden wat de agent heeft gedaan.

## Requirements

### Requirement: Rapport per run

The system SHALL per verwerkt tijdvak een rapport produceren met datum, tijdvak, aantal gevonden vacatures en de gescoorde vacatures inclusief bron en link.

#### Scenario: Run met resultaten
- **WHEN** een run drie nieuwe vacatures vindt
- **THEN** bevat het rapport die drie vacatures met score, bron en link, plus datum en tijdvak

#### Scenario: Run zonder resultaten
- **WHEN** een run geen nieuwe vacatures vindt
- **THEN** bevat het rapport een expliciete vermelding dat er geen nieuwe vacatures zijn

### Requirement: Machine-leesbare historie

The system SHALL de verwerkte vacatures en hun status opslaan in een bestand dat tussen runs behouden blijft en gebruikt wordt voor deduplicatie.

#### Scenario: Historie behouden tussen runs
- **WHEN** een tweede run start
- **THEN** de historie van de eerste run wordt geladen en gebruikt om duplicaten te herkennen

#### Scenario: Beschadigde historie
- **WHEN** het historiebestand ongeldig is
- **THEN** de run maakt een nieuw leeg historiebestand aan en rapporteert dat de vorige historie niet kon worden gelezen

### Requirement: Toegankelijkheid van resultaten

The system SHALL het rapport als GitHub Actions-artifact en in de run-samenvatting beschikbaar stellen en SHALL de nieuwste gescoorde vacatures publiceren naar een statisch dashboard op GitHub Pages.

#### Scenario: Artifact beschikbaar
- **WHEN** een run is afgerond
- **THEN** het rapport is downloadbaar als artifact van die run en de samenvatting bevat het aantal gevonden vacatures

#### Scenario: Dashboard bijgewerkt
- **WHEN** een run nieuwe gescoorde vacatures oplevert
- **THEN** toont het dashboard die vacatures met score, reden, bron en link

### Requirement: Geen persoonsgegevens in publieke uitvoer

The system MUST NOT contactgegevens uit het profiel of API-sleutels opnemen in het dashboard, de artifacten of de machine-leesbare historie.

#### Scenario: Profiel bevat e-mailadres
- **WHEN** het profiel een e-mailadres bevat
- **THEN** komt dat adres niet voor in het dashboard, de artifacten of de historie

#### Scenario: Sleutel in omgeving
- **WHEN** `GROQ_API_KEY` is ingesteld
- **THEN** de waarde verschijnt nergens in de publieke uitvoer van de run
