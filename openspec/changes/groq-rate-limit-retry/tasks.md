# Tasks

## 1. Configuratie

- [x] 1.1 Voeg `max_retries`, `max_retry_wait_seconds` en `delay_between_queries_seconds` toe aan `settings` in `config.json` en `Settings` in `agent/config.py`, en verifieer met een test dat een negatieve waarde een duidelijke ConfigError oplevert.

## 2. Herpoging bij tijdelijke 429

- [x] 2.1 Implementeer in `agent/groq_client.py` het parsed van `Retry-After` en `try again in ...s`, begrensd tot `max_retry_wait_seconds`, met een korte standaardwacht bij een onbekend formaat, en verifieer met tests dat beide formaten worden herkend.
- [x] 2.2 Implementeer maximaal `max_retries` herpogingen op hetzelfde model bij een tijdelijke 429 en verifieer met een gemockte sessie dat een tweede antwoord wordt gebruikt en de slaapfunctie precies één keer is aangeroepen.
- [x] 2.3 Behoud de daglimiet-fallback en verifieer met een test dat een 429 met "daily limit" direct het volgende model gebruikt zonder slaapfunctie.
- [x] 2.4 Verifieer met een test dat na uitgeputte herpogingen de fout wordt gerapporteerd en fallback naar het volgende model of de trefwoordscore plaatsvindt.

## 3. Pacing en workflow

- [x] 3.1 Implementeer de configureerbare pauze tussen zoekopdrachten in `collect_jobs` en verifieer met een test dat vier zoekopdrachten tot drie pauzes leiden.
- [x] 3.2 Voeg een optionele boolean `force` toe aan `workflow_dispatch` en laat de workflow bij `true` `--force` meegeven, en verifieer de workflowsyntax met een YAML-parser.
- [x] 3.3 Documenteer de nieuwe instellingen en de `force`-optie in `README.md` en verifieer dat de beschreven stappen kloppen.

## 4. Integratie en live verificatie

- [x] 4.1 Draai de volledige testset en verifieer dat alle bestaande en nieuwe tests slagen.
- [ ] 4.2 Trigger een handmatige run met `force=true` en verifieer dat het rapport, de historie en het dashboard zijn bijgewerkt en dat het aantal tijdelijke 429-waarschuwingen niet hoger is dan bij de eerste run.

## Workflow follow-up

- Archiveer deze change na review van de live run en markeer de eerste change eventueel mee als gearchiveerd.
