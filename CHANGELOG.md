## 0.4.5
- Inloggning: följer nu sajtens nya start (startsida, Default2, Default3 och därefter inloggningsformuläret). Tidigare anrop till Default3 utan dessa steg gav en sida utan formulärets ViewState.
- scripts/live_check.py: kontrollerar startsidan för inloggning (formfält) i stället för ViewState på Default3, som inte längre finns i början av inloggningen.

## 0.4.4
- Före en lektion: misslyckas uppdateringen 60 min före start läser även nästa försök (15 min senare) lektionsuppgifter och avbokningar, så en avbokning samma dag inte missas.
- Avbokningar: när sajten redan skickat vidare till fliken Avbokningar används den sidan i stället för att hämta den igen (ett anrop mindre).
- Avbokningar: årtalet blev fel när perioden var okänd och dagens datum användes som referens (t.ex. i januari för en period som började i november). Nu väljs året som ligger inom ett halvår från referensen.
- En hämtning i taget: schemalagd uppdatering, knappen Uppdatera och debug-dump delar inloggning och cookies och väntar nu på varandra.
- Config flow: inloggningen avslutas även vid fel, och flödets HTTP-session släpps direkt efteråt i stället för vid avstängning av Home Assistant.
- devices.py: rättad versionsuppgift i docstring.

## 0.4.3
- README: märken för Home Assistant-version, release, HACS, tester, installationer och om minridskola.se svarar, samt knappen Lägg till i HACS under Installation.
- pyproject.toml: requires-python >=3.14.2, samma krav som Home Assistant 2026.9.0. Med >=3.14 kunde uv inte lösa beroendena.

## 0.4.2
- CI: testerna körs mot både lägsta stödda Home Assistant (2026.9.0, från hacs.json) och senaste versionen. pyproject.toml kräver homeassistant>=2026.9.0 i testgruppen.
- Lektionsdetaljer: sidan för en lektion skickar vidare till den flik kontot senast visade (t.ex. Avbokningar). Då läses fliken Lektionsuppgifter (Lekt_VisaLektion1) direkt, så att period och meddelande hittas. Utan period visades lektioner efter periodens slut, och avbokningar och stängda dagar (t.ex. 28 dec) saknades.
- Avbokningar läses även om lektionsuppgifterna inte går att tolka; uppgifterna försöker då läsas igen vid nästa hämtning.

## 0.4.1
- CI: release.yml sätter release notes från avsnittet för versionen i CHANGELOG.md (`gh release edit --notes-file`). Saknas avsnittet blir det en varning och texten lämnas orörd.
- Tester: tillfällig shim i tests/conftest.py för `habluetooth.util.recover_adapter`. Nyare habluetooth saknar funktionen, men pytest-homeassistant-custom-component mockar den fortfarande, så alla tester föll redan vid setup.

## 0.4.0
- Kalendern: en händelse "Tränsa häst" före varje ridlektion, 30 min som standard. Längden ställs in under integrationens alternativ (0-60 min, 0 = av). Inte före teori eller avbokade lektioner.
- Den överordnade enheten "Min Ridskola" är borttagen igen: en enhet per barn, som före 0.3.3. Den överordnade enheten (och underenheten) tas bort vid start när entiteterna har flyttat tillbaka; befintliga entitets-id behålls.
- Enhetsuppslag använder de nya API:erna i Home Assistant (async_get_device_id_by_identifier).

## 0.3.3
- Entitets-id: barnets enhet ligger nu under en överordnad enhet "Min Ridskola" (per ridskola). Home Assistants standardformat för entitets-id tar med den överordnade enheten, så nya entiteter får id som sensor.min_ridskola_<barn>_nasta_lektion. suggested_object_id (som Home Assistant ignorerade) är borttagen. Befintliga entiteter behåller sina id.
- CI: testerna (tests.yml) körs även en gång i månaden mot senaste Home Assistant och kan köras manuellt.
- CI: hassfest (validate.yml) körs även en gång i månaden och kan köras manuellt, för att upptäcka ändringar i nya Home Assistant-versioner.
- CI: nattliga körningar borttagna i tests.yml och validate.yml; de körs vid push och pull request. Bara live-check.yml är schemalagd.
- Ny workflow live-check.yml med scripts/live_check.py: en gång i månaden (och manuellt) kontrolleras att skollistan, en skolas inloggningsformulär och spärren för lektionssidan utan session ser ut som integrationen förväntar sig. Ingen inloggning och inga hemligheter.
- CI: HACS-valideringen ligger i en egen workflow (hacs.yml); validate.yml kör bara hassfest.
- hacs.json: hide_default_branch, så HACS bara erbjuder releaser (huvudgrenen har ingen zip att installera).
- hacs.json: country SE, så HACS visar integrationen för användare i Sverige.

## 0.3.2
- Ridlärarens meddelande visas på nästa lektion som inte är slut, samt på lektioner i veckor som meddelandet nämner (även skrivet "v.52"). Tidigare visades ett meddelande utan veckonummer på alla lektioner och "v.52" kändes inte igen.
- Historiken läses om vid nästa uppdatering om veckan för en avslutad lektion ännu inte finns i den (sajten registrerar närvaro i efterhand), i upp till 7 dagar.
- Kalendern använder CalendarEntityDescription. Med en vanlig EntityDescription gick kalendern inte att skapa i nyare Home Assistant (saknat fält initial_color); hittat av HA-testerna.
- Config flow importerar probatio i stället för voluptuous (Home Assistants valideringsmotor sedan 2026.9). hacs.json kräver nu Home Assistant 2026.9.0 eller senare.
- CI och pyproject: Python 3.14, som Home Assistant numera kräver. Med 3.13 valde uv en flera år gammal pytest-homeassistant-custom-component (och Home Assistant 2021.5), vilket gjorde att installationen föll. Testpaketet har nu en lägsta version så att det inte kan hända igen.

## 0.3.1
- Färre anrop: rutinuppdatering varannan dag (tidigare varje dygn) och bara två uppdateringar per lektion, 60 min före (detaljer) och 30 min efter (historik), i stället för var 15:e minut. En rutinuppdatering som skulle hamna på en lektionsdag hoppas över. Sessionen hålls inte längre öppen. Cirka 25-30 anrop i veckan med en lektion, tidigare cirka 54.

## 0.3.0
- CI: testerna körs bara i tests.yml (med täckningsrapport). validate.yml kör bara hassfest och HACS; lint och typkontroll ligger i quality.yml.
- Ny workflow delete-tag.yml: när en release tas bort på GitHub tas även dess tagg bort.
- Workflows: samma actionversioner överallt (actions/checkout@v6, actions/setup-python@v6, astral-sh/setup-uv@v7).
- CodeQL-workflow (codeql.yml) som skannar Python-koden och workflowfilerna vid push och pull request mot main.
- Debug-loggen visar integrationens version vid start: `[setup] Min Ridskola <version> starting (entry <id>)`.
- info.md borttagen. HACS visar README.md (render_readme i hacs.json).

## 0.2.6
- Home Assistant-tester (tests/test_init.py) med pytest-homeassistant-custom-component: setup och urladdning, sensorernas och kalenderns värden, att sessionen hålls öppen kring lektionen och loggas ut efteråt, reauth vid nekad inloggning, nytt försök vid anslutningsfel, reparationsärende vid läsfel och att diagnostiken är maskerad. Körs i tests.yml och validate.yml.
- Debug-loggen har taggar för att hitta händelser: [session] (in-/utloggning med orsak, sparad session), [schedule] (varför en uppdatering körs, nästa tidpunkt och syfte: daily, first before lesson, keep-alive, last after lesson), [cache] (detaljer och historik från cache), [fetch] och [parse] (vad som lästes och resultat, t.ex. stängda och teoridagar). Inga personuppgifter loggas.
- Nytt uppdateringsschema: en gång per dygn, och var 15:e minut från 60 min före lektionen till 30 min efter slut. Sessionen hålls öppen i det fönstret (sajten stänger inaktiva sessioner efter cirka 20 min) och loggas ut vid sista uppdateringen, vid fel och när integrationen laddas ur. Detaljer och avbokningar läses vid första uppdateringen, historiken vid den sista.
- Avbokningssidan: datumen hittas nu oavsett ordning på attributen i sidan (sajten svarade Home Assistant med en sida som den gamla tolkningen inte hittade några datum i). Faller tillbaka på listan för liten skärm. Ett första datum i en tidigare månad än periodstarten räknas till nästa år. Debug-loggen visar mer när inga datum hittas.
- Tester: API-testerna är async och körs av pytest-asyncio i CI. Tidigare stängde asyncio.run eventloopen, vilket fick Home Assistants testfixturer att fela.
- Tester: repots rot läggs på sökvägen (pytest pythonpath) och custom_components/__init__.py finns, så config flow-testerna kan importera integrationen i CI.
- mypy: sensorattribut sätts till en tom dict i stället för None när det saknas data (Home Assistants typ för extra_state_attributes).

## 0.2.5
- Sessionen loggas ut när det aktiva fönstret kring en lektion tar slut och vid fel, i stället för att lämnas öppen tills servern stänger den. Om en sparad session ändå har gått ut och sajten visar inloggningssidan loggar klienten in igen en gång i stället för att ge ett läsfel.
- Mindre belastning: en vanlig uppdatering läser bara lektionssidan. Lektionsdetaljer och avbokningar återanvänds i 6 h (30 min nära en lektion) och närvarohistorik i 6 h, även mellan inloggningar. Knappen Uppdatera och debug-dumpen läser om allt.
- Tester för config flow (val av skola, manuell skola, fel och återhämtning, flera barn, redan konfigurerad, reauth, alternativ). Körs med pytest-homeassistant-custom-component i CI och hoppas över utan det.
- Python 3.13 i pyproject och alla workflows. hacs.json kräver Home Assistant 2025.2.0 eller senare.

## 0.2.4
- Granskning mot projektreglerna:
  - Ny inloggning (reauth) när ridskolan nekar sparade uppgifter, i stället för ett fel utan åtgärd.
  - Reparationsärende (Repairs) när en sida inte går att läsa; tas bort vid nästa lyckade hämtning.
  - Sensorvärden och kalenderhändelse räknas ut vid ny data och varje minut, inte i properties. Sensorer använder entity_description.
  - Kalenderrubriker och enheten för "Kommande lektioner" är översatta. Attributet `title` på "Nästa lektion" är ersatt av `kind`.
  - Fel till användaren (uppdatering, knapp, inloggning) har översatta meddelanden.
  - Manuellt skol-id valideras (NNNN-NNNN-NNNN).
  - Lektionsdetaljer är en dataclass, dagstatus en StrEnum, konstanter Final, loggning per modul, PARALLEL_UPDATES satt.
  - __init__.py är tunnare; klienten skapas i coordinatorn.
  - Testerna är riktiga pytest-tester (27 st), inklusive API-klienten med mockade svar.
- Avbokningssidan (Lekt_VisaLektion2.aspx) läses nu: stängda dagar (t.ex. jul) hoppas över i kalendern, teori markeras på rätt datum (ersätter veckogissningen när sidan finns) och avbokade datum visas som avbokade och räknas inte som kommande. Avbokat läses som ikryssad ruta, vilket inte setts på en riktig sida ännu. Detaljer och avbokningar cachas nu i 30 min (tidigare 6 h).
- Skollistan: hämtas med ett anrop till Init_RidskolorTS.aspx?LicNr=0000-0000-0000 (platshållare, ingen riktig skola behövs). Servern sätter sessionscookie och redirectar till listan. Verifierat i webbläsare utan cookies; ej i Home Assistant.
- README översatt till svenska (README.sv.md) och förklarar att skolan anges med ID-nummer vid manuell inmatning; samma text i dialogen. Exempel använder minridskola_-entiteter i stället för barnets namn.
- Nytt workflow tag.yml: skapar tagg och GitHub-release från version i manifest.json vid push till main (pre-release om versionen har -suffix), och bygger zippen via release.yml. release.yml kan nu även anropas från andra workflows.

## 0.2.3
- Testdata: barnets namn i test ersatt med påhittat.
- Senaste häst: när alla lektionsdetaljer var cachade hämtades historiken utan att en lektionssida öppnats i sessionen, vilket gav felsida. Nu öppnas första lektionens detaljsida först.
- Kalender: lektionstyp (t.ex. TEORI) visas bara för innevarande vecka, och ridlärarens meddelande som nämner veckonummer (v 49) bara för den veckan. Tidigare kopierades båda till alla veckor.

## 0.2.2
- Release-workflow: ogiltigt jobbnamn (steps-kontext) och trasiga Python-skript (\" i f-strängar) åtgärdade; skripten körs nu som heredoc. Oanvänt steg borttaget.
- hacs.json: zip_release med filename minridskola.zip.

## 0.2.1
- Skollistan: hämtar Default.aspx först (sessionscookie) och skickar Referer vid Init_Ridskolor.aspx. Ej verifierat mot live-sajten.
- Ruff: datetime.now() ersatt med dt_util.now() i debug-dumpen (DTZ005).
- Testdata: riktiga skol-id och skolnamn i test/kommentar ersatta med påhittade.

## 0.2.0
- Första release-kandidat: skolval, inloggning, kalender, sensorer, knapp, ikoner och entity-id-prefix samlade.

## 0.1.4
- Entity id börjar nu med minridskola_ (t.ex. sensor.minridskola_next_lesson) via suggested_object_id, i stället för barnets namn. Gäller endast nya entiteter; befintliga byter inte automatiskt.

## 0.1.3
- Ikoner: mdi:horse för next_lesson/last_horse/kalendern, mdi:calendar-multiple för upcoming_count, mdi:refresh för knappen (icons.json).

## 0.1.2
- Snabbare hämtning: lektionsdetaljer cachas i 6 h, historik hämtas en gång per session (i stället för per lektion).
- Ingen extra request för barnnamn (tas från inloggningssidan).
- HTTP-timeout höjd till 45 s för serverspikar.

## 0.1.1
- Skolistan hämtas från www.minridskola.se (ww2 redirectar till Default.aspx).
- Tydligare felmeddelande vid nekad inloggning, plus debug-logg av slut-URL.
- Ruff-stil: re.S/re.I ersatta med re.DOTALL/re.IGNORECASE.

# Changelog

## 0.1.0
- Skeleton: config flow (school, credentials, child), coordinator, calendar and sensors.
- Debug: DEBUG logging of requests, response capture, redacted debug dump from options.
- Parsers are stubs until real page samples are available.
- Login flow for ASP.NET site (ViewState, auto-submit hops), start page parser, one account per child.
- Lesson parser for 'Mina bokade lektioner' (weekly recurring lessons, expanded 8 weeks ahead).
- Lesson detail page: lesson period limits the expanded dates; instructor message shown in calendar description and sensor attribute.
- Attendance history page parsed; new sensor 'Last horse' with recent history as attribute.
- Sign out (/Exit_Utloggning.aspx) after every fetch and after config flow validation.
- Button 'Refresh data' to update immediately.
- Dynamic update schedule: idle 24 h, active every 15 min from 1 h before lesson until it ends.
- Cleanup: removed unused constants (PATH_SCHOOLS_TS, PATH_CHILDREN stub).
- Config flow: clarify that personal number or username is accepted.
- Session kept alive during active lesson window to reduce login overhead.
- README: automation examples added.
- parse_schools implementerat utifrån riktig HTML från Init_Ridskolor.aspx; config flow visar nu dropdown med alla anslutna ridskolor.
