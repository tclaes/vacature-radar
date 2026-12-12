# Tasks

## 1. Setup en configuratie

- [x] 1.1 Maak in de projectroot `config.json`, `profile.example.json`, `requirements.txt` en `.gitignore` en verifieer dat alle bestanden aanwezig zijn.
- [x] 1.2 Definieer en valideer het configuratieschema (platformen, zoekregels, drempel, maximumleeftijd, tijdvakken en modellijsten) en verifieer dat een ongeldige configuratie stopt met een duidelijke foutmelding.
- [x] 1.3 Documenteer in `README.md` hoe `GROQ_API_KEY` als repository secret wordt ingesteld en verifieer dat de beschreven stappen overeenkomen met de GitHub Actions-ui.

## 2. Vacature-ontdekking

- [x] 2.1 Implementeer het opbouwen van webzoekopdrachten per ingeschakeld platform en verifieer met een `--dry-run` dat alleen geconfigureerde platformen een query opleveren.
- [x] 2.2 Implementeer het omzetten van zoekresultaten naar genormaliseerde vacatures (titel, bedrijf, link, bron, datum, samenvatting) en verifieer met unit-tests op een vast voorbeeldresultaat.
- [x] 2.3 Implementeer deduplicatie, maximumleeftijd en het vaardigheidsfilter en verifieer met tests dat oude, dubbele en irrelevante vacatures worden uitgesloten terwijl vacatures zonder datum behouden blijven.

## 3. Profiel-matching

- [x] 3.1 Implementeer het laden en valideren van `profile.json` en verifieer dat een ontbrekend of ongeldig profiel de run stopt met een foutmelding die het bestand benoemt.
- [x] 3.2 Implementeer scoren met numerieke score, reden en ontbrekende vaardigheden en verifieer dat een voorbeeldvacature alle drie de velden oplevert.
- [x] 3.3 Implementeer de drempel en de trefwoord fallback en verifieer met tests dat scores onder de drempel als niet-relevant gelden en een trefwoordscore als `keyword-only` wordt gemarkeerd.

## 4. Model- en run-orchestratie

- [x] 4.1 Implementeer modelontdekking via `GET /v1/models` en het filteren van uitgefaseerde modellen en verifieer met een gemockte respons dat een verdwenen model wordt overgeslagen met een waarschuwing.
- [x] 4.2 Implementeer gescheiden fallbacklijsten voor zoek- en tekstmodellen inclusief markering van uitgeputte modellen en verifieer met een gesimuleerde 429 dat automatisch het volgende model wordt gebruikt.
- [x] 4.3 Implementeer tijdvak-tracking in de statusfile en verifieer dat een tweede trigger binnen hetzelfde tijdvak niets doet en een gemist tijdvak alsnog wordt verwerkt.
- [x] 4.4 Implementeer het laden van de API-sleutel uit de omgevingsvariabele en foutisolatie per zoekopdracht en verifieer dat een ontbrekende sleutel faalt zonder waarde te loggen en dat één falende query de rest van de run niet afbreekt.

## 5. Rapportage en workflow

- [x] 5.1 Implementeer het rapport per tijdvak en de machine-leesbare historie en verifieer dat een run zonder resultaten een expliciete "geen nieuwe vacatures"-melding bevat en dat de historie tussen runs behouden blijft.
- [x] 5.2 Voeg `.github/workflows/job-radar.yml` toe met uurlijkse cron binnen de vier vensters, handmatige dispatch, het terugpushen van de statusfile en het deployen van `site/` naar GitHub Pages, en verifieer de workflowsyntax met een YAML-parser.
- [x] 5.3 Implementeer de dashboardgenerator die `site/index.html` en `site/jobs.json` schrijft met score, reden, bron en link, en verifieer met een test dat de uitvoer geen e-mailadres of API-sleutel bevat.
- [x] 5.4 Werk `README.md` af met lokale test-, handmatige run-, artifact- en Pages-instructies en verifieer dat elke beschreven commando in deze repo uitvoerbaar is.

## 6. Integratie en acceptatie

- [x] 6.1 Voer een end-to-end dry-run uit met gemockte Groq-antwoorden en verifieer dat zoeken, scoren, deduplicatie en rapport in één run samenwerken.
- [ ] 6.2 Draai de workflow eenmalig handmatig met een echte `GROQ_API_KEY` en verifieer dat het artifact de gescoorde vacatures bevat en de historie is bijgewerkt.
- [x] 6.3 Verifieer na één dag (of door de klok te simuleren) dat alle vier tijdvakken zijn geregistreerd en dat een tweede trigger in hetzelfde tijdvak wordt overgeslagen.
- [ ] 6.4 Controleer na de eerste geslaagde run dat de GitHub Pages-URL de nieuwste vacatures toont en dat de pagina geen profiel- of sleutelgegevens bevat.

## Workflow follow-up

- Archiveer deze change na review en bevestiging van de open beslissingen in `design.md`.
