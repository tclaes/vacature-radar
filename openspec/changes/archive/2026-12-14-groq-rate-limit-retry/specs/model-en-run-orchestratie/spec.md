# Spec Delta

## ADDED Requirements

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
