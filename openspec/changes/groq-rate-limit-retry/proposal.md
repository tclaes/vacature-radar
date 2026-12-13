# Proposal

## Why

De eerste echte run op 2026-12-12 slaagde, maar vrijwel alle zoekopdrachten voor LinkedIn, Naukri en Glassdoor faalden door tijdelijke Groq 429-antwoorden. De fallback voorkwam dat de run crashte, maar de dekking was minder dan bedoeld. Tijdelijke limieten moeten worden opgewacht en opnieuw geprobeerd in plaats van direct als modelfout behandeld te worden.

## What Changes

- Nieuwe configuratievelden: maximaal aantal herpogingen, maximale wachttijd en pauze tussen zoekopdrachten.
- Bij een tijdelijke 429: wacht op basis van de `Retry-After`-header of de melding in het antwoord en probeer opnieuw, begrensd tot de configureerbare maximumduur.
- Bij een 429 voor een daglimiet: gedrag blijft ongewijzigd — model markeren als uitgeput en direct doorschakelen.
- Een korte pauze tussen opeenvolgende zoekopdrachten binnen één run.
- Een optionele `force`-ingang bij handmatige workflow-start, zodat een tijdvak opnieuw kan worden verwerkt voor verificatie.

## Capabilities

### New Capabilities

- Geen; dit breidt bestaand gedrag uit.

### Modified Capabilities

- `model-en-run-orchestratie`: nieuwe eisen voor het opvangen van tijdelijke rate limits en het pace van zoekopdrachten.

## Impact

- `agent/groq_client.py`, `agent/discovery.py`, `agent/config.py`, `config.json` en `.github/workflows/job-radar.yml`.
- Bestaande gescoorde vacatures en historie blijven ongewijzigd; gedrag wordt alleen robuuster.
- De uitvoering kan enkele seconden langer duren door wachttijden en pauzes.
