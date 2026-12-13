# Vacature Radar

GitHub Action die meerdere keren per dag vacatures zoekt op configureerbare webplatformen en die scoort tegen een profiel. Resultaten verschijnen in de Actions-samenvatting, als artifact en op een statisch dashboard via GitHub Pages.

De agent zoekt via de webzoekfunctie van Groq. Hij logt niet in op jobplatformen en scrapet geen vacaturepagina's. Er wordt niet automatisch gesolliciteerd.

## Snel opzetten

1. Fork of kopieer deze repository naar je eigen GitHub-account.
2. Maak een gratis API-key aan op [console.groq.com](https://console.groq.com/keys).
3. Ga in je repo naar **Settings → Secrets and variables → Actions → New repository secret**.
   - Name: `GROQ_API_KEY`
   - Value: je Groq-sleutel (`gsk_...`)
4. Ga naar **Settings → Pages** en kies bij **Source** voor **GitHub Actions**.
5. Open **Actions → Vacature Radar → Run workflow** voor een eerste handmatige run.

De sleutel staat alleen in de repository secret, nooit in een bestand. Controleer na de eerste run het artifact en de gepubliceerde Pagina.

## Instellen

- `config.json`: platformen, tijdvakken, drempel, maximumleeftijd, zoek- en tekstmodellen.
  - `max_retries`: aantal herpogingen op hetzelfde model bij een tijdelijke Groq-limiet (standaard 2).
  - `max_retry_wait_seconds`: bovengrens voor de wachttijd bij zo'n herpoging (standaard 30).
  - `delay_between_queries_seconds`: pauze tussen opeenvolgende zoekopdrachten (standaard 2; `0` schakelt de pauze uit).
- `profile.json`: rollen, vaardigheden, locatie, salarisverwachting en zoektermen. De repo is publiek: zet hier geen e-mailadres, telefoonnummer of andere persoonsgegevens in.

De standaardplatformen zijn Indeed, LinkedIn, Naukri en Glassdoor; de agent draait in vier tijdvakken per dag. De workflow controleert elk uur tussen 08:11 en 23:11 UTC welk tijdvak nog niet is verwerkt en haalt een gemist tijdvak in.

Een tijdelijke `429` van Groq (geen daglimiet) wordt opgevangen: de agent wacht op basis van de `Retry-After`-header of de melding in het antwoord en probeert hetzelfde model opnieuw, binnen de grenzen hierboven. Bij een daglimiet schakelt hij meteen door naar het volgende model.

## Lokaal testen en draaien

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pytest -q
python -m agent.main --dry-run --date 2026-12-12 --slot 0
GROQ_API_KEY=gsk_... python -m agent.main --force --slot 0
```

De laatste stap schrijft `data/jobs.json` (historie), `reports/` (rapport per tijdvak) en `site/` (dashboard). Met `--date` en `--hour` kun je een run simuleren; `--dry-run` toont alleen de zoekopdrachten en heeft geen API-key nodig.

## Resultaten bekijken

- **Actions-samenvatting:** open een run in het tabblad Actions; bovenaan staat het aantal nieuwe en relevante vacatures.
- **Artifact:** download `vacature-rapport` onderaan de run voor het volledige rapport.
- **Dashboard:** na de eerste succesvolle run staat de pagina op `https://tclaes.github.io/vacature-radar/`.

## Een tijdvak opnieuw draaien

De workflow draait elk uur, maar verwerkt elk tijdvak maar één keer. Wil je het huidige tijdvak opnieuw uitvoeren — bijvoorbeeld na het aanpassen van `profile.json` of om een verbetering te verifiëren — start dan **Actions → Vacature Radar → Run workflow** met **force** aangevinkt. Lokaal gebruik je daarvoor `python -m agent.main --force`.

## Status

De implementatie volgt de planningsartifacts in [`openspec/changes/vacature-radar/`](openspec/changes/vacature-radar/):

- [`proposal.md`](openspec/changes/vacature-radar/proposal.md) — waarom en wat
- [`design.md`](openspec/changes/vacature-radar/design.md) — technische keuzes
- [`specs/`](openspec/changes/vacature-radar/specs/) — gedragsspecificaties
- [`tasks.md`](openspec/changes/vacature-radar/tasks.md) — implementatietaken

## Inspiratie

Gebaseerd op het gedrag van [`sandeep-miriyala/job-finder`](https://github.com/sandeep-miriyala/job-finder) (CC BY-NC 4.0). Er is geen broncode van dat project overgenomen.
