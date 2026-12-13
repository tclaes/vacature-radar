# vacature-ontdekking Specification

## Purpose

Maakt nieuwe, relevante vacatures zichtbaar vanuit publiek beschikbare zoekresultaten van configureerbare platforms, zonder inloggen of het direct scrapen van vacaturepagina's.

## Requirements

### Requirement: Configureerbare zoekbronnen

The system SHALL zoeken naar vacatures op de platformen die expliciet in de configuratie staan, via publieke webzoekresultaten. The system MUST NOT inloggen op een platform of rechtstreeks vacaturepagina's scrapen.

#### Scenario: Geconfigureerde platformen worden doorzocht
- **WHEN** een run start met `Indeed` en `LinkedIn` als geconfigureerde platformen
- **THEN** de run zoekt vacatures via webzoekopdrachten voor beide platformen

#### Scenario: Uitgeschakeld platform wordt overgeslagen
- **WHEN** een platform in de configuratie op `enabled: false` staat
- **THEN** de run zendt geen zoekopdracht voor dat platform uit

### Requirement: Alleen nieuwe vacatures

The system SHALL elke gevonden vacature vergelijken met de bewaarde historie en alleen vacatures die nog niet eerder zijn gezien als nieuw markeren.

#### Scenario: Eerste run
- **WHEN** de historie leeg is en een run vindt drie vacatures
- **THEN** alle drie worden als nieuw gemarkeerd en opgeslagen in de historie

#### Scenario: Herhaalde vacature
- **WHEN** een latere run een vacature terugvindt die al in de historie staat
- **THEN** die vacature wordt niet opnieuw als nieuw gerapporteerd

### Requirement: Versheidsfilter

The system SHALL vacatures waarvan de publicatiedatum ouder is dan de geconfigureerde maximumleeftijd uitsluiten. Vacatures zonder bekende datum behoren behouden te blijven.

#### Scenario: Oude vacature
- **WHEN** een vacature 20 dagen oud is en de maximumleeftijd 10 dagen bedraagt
- **THEN** de vacature wordt uitgesloten van verdere verwerking

#### Scenario: Vacature zonder datum
- **WHEN** een vacature geen herkenbare publicatiedatum heeft
- **THEN** de vacature wordt niet op leeftijd uitgesloten

### Requirement: Relevantiefilter op zoekprofiel

The system SHALL een vacature uitsluiten wanneer titel en samenvatting geen van de geconfigureerde kernvaardigheden of zoektermen bevatten, indien `require_skill_match` aan staat.

#### Scenario: Geen vaardigheidsmatch
- **WHEN** `require_skill_match` aan staat en een vacature geen van de kernvaardigheden noemt
- **THEN** de vacature wordt uitgesloten van scoring en rapportage

#### Scenario: Filter uitgeschakeld
- **WHEN** `require_skill_match` uit staat
- **THEN** alle nieuwe vacatures worden doorgestuurd naar scoring ongeacht vaardigheden
