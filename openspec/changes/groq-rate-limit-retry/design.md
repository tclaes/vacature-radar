# Design

## Context

Zie `proposal.md` voor de motivatie. De eerste live run toonde dat de huidige client elke tijdelijke 429 direct als modelprobleem behandelt. De bestaande modelontdekking en daglimiet-fallback blijven intact; deze change voegt alleen herpoging en pacing toe.

## Goals / Non-Goals

**Goals:**

- Tijdelijke 429's met een bekende wachttijd overleven zonder verlies van zoekdekking.
- De run bounded houden: nooit onbepaald wachten.
- De bestaande deduplicatie, scoring en rapportage ongewijzigd laten.

**Non-Goals:**

- Geen nieuwe provider of extra API-key.
- Geen wijziging aan de daglimiet-fallbackmodelen of de trefwoord fallback.
- Geen wijziging aan de dashboard- of rapportindeling.

## Decisions

**Herpoging met wachttijd uit de response.** De client leest `Retry-After` (header) of parsed `try again in ...s` uit het foutbericht en wacht maximaal `max_retry_wait_seconds` (standaard 30). Daarna probeert hij hetzelfde model opnieuw, maximaal `max_retries` keer (standaard 2). Alternatief: direct fallback — dat veroorzaakte de gemiste zoekopdrachten in de eerste run. Een vaste wachttijd zou onnodig lang wachten bij korte limieten.

**Daglimiet blijft directe fallback.** Een 429 met een daglimiet wordt niet herprobeerd; het model gaat in de uitgeputte-lijst en de bestaande fallback pakt het over. Zo blijft het gedrag van de originele change behouden en wordt er geen tijd verspild aan een limiet die niet verdwijnt.

**Pauze tussen zoekopdrachten.** `delay_between_queries_seconds` (standaard 2) wordt na elke zoekopdracht toegepast, ook na een fout. Alternatief: alleen pauzeren bij 429 — dat voorkomt geen bursts bij de eerste paar verzoeken. De waarde is configureerbaar en kan op 0 worden gezet.

**Handmatige `force`-ingang.** De workflow krijgt een optionele boolean `force` zodat een tijdvak opnieuw kan worden verwerkt om een verbeterde run te verifiëren zonder op de volgende dag te wachten.

## Risks / Trade-offs

- **Langere run door wachten** → herpogingen en wachttijd zijn begrensd; pauze is configureerbaar.
- **Onverwachte wachttijdnotatie** → bij een onbekend formaat wordt een korte standaardwacht gebruikt en gaat de fallback door.
- **Wachten in tests** → tests vervangen de slaapfunctie zodat de suite snel blijft.
- **Extra API-aanroepen door herpogingen** → beperkt tot twee extra pogingen per verzoek en alleen bij tijdelijke limieten.

## Migration Plan

1. Voeg de drie configuratievelden toe met standaardwaarden.
2. Implementeer herpoging en pacing, inclusief tests met gemockte 429-antwoorden.
3. Voeg de `force`-ingang toe aan de workflow.
4. Draai een handmatige run met `force=true` en vergelijk het aantal 429-waarschuwingen met de eerste run.
5. Rollback: zet `max_retries` op 0 en `delay_between_queries_seconds` op 0; het gedrag is dan weer het oude.
