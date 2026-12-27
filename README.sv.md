# Min Ridskola (Home Assistant)

Följ ridlektioner som publiceras på https://minridskola.se.

English: [README.md](README.md)

## Innehåll
- Kalender `Lektioner` per barn, med en händelse "Tränsa häst" före varje ridlektion (30 min som standard; längden, eller 0 för av, ställs in under Alternativ > Inställningar)
- Knapp `Uppdatera data` (uppdatera nu)
- Sensorer: `Nästa lektion`, `Kommande lektioner`, `Senaste häst` (från närvarohistoriken)

## Uppdateringsschema
Varannan dag, samt 60 minuter före varje lektion (lektionsdetaljer och avbokningar läses) och 30 minuter efter att den slutat (närvarohistoriken läses). En rutinuppdatering som skulle hamna på en lektionsdag hoppas över. Varje uppdatering loggar in och ut. Knappen Uppdatera läser om allt direkt.

## Installation

Kräver Home Assistant 2026.9.0 eller senare.

Inställningar > Enheter och tjänster > Lägg till integration > Min Ridskola: välj skola, ange användarnamn och lösenord, välj barn.

Om skollistan inte kan läsas anger du skolan manuellt. Skolan identifieras då med ett **ID-nummer** (format `NNNN-NNNN-NNNN`) och inte med namn. Fråga din ridskola efter numret.

## Entitets-id
Entitets-id följer Home Assistants eget format (Inställningar > System > Format för entitets-id), byggt av enhetens namn (barnet) och entitetens namn. Befintliga entiteter behåller sina id.

## Felsökning
Lägg till i `configuration.yaml`:

```yaml
logger:
  logs:
    custom_components.minridskola: debug
```

Alternativ > Skapa debug-dump skriver maskerade råsvar till `<config>/minridskola_debug/`. Granska innan du delar. Slå på "Spara svar för debug-dump" i Alternativ > Inställningar för att även se sparade svar i diagnostiken.

## Noteringar
- Inloggning sker med barnets personnummer. En konfigurationspost per barn.
- Lektionssidan /XenoWebb/Lektioner/Lekt_Start.aspx listar återkommande veckolektioner (veckodag + tid, inga datum). De expanderas 8 veckor framåt och begränsas till lektionsperioden från detaljsidan. Ridlärarens meddelande visas som händelsebeskrivning.

## Exempel på automationer

### Påminnelse när nästa lektion är imorgon
```yaml
automation:
  - alias: "Påminnelse om morgondagens ridlektion"
    trigger:
      - platform: time
        at: "18:00:00"
    condition:
      - condition: template
        value_template: >
          {% set t = states('sensor.minridskola_next_lesson') %}
          {{ t != 'unavailable' and (as_datetime(t).date() - now().date()).days == 1 }}
    action:
      - action: notify.mobile_app_din_telefon
        data:
          title: "🐴 Ridlektion imorgon"
          message: >
            Ridlektion kl {{ as_datetime(states('sensor.minridskola_next_lesson')) | as_local | strftime('%H:%M') }}
            {% if state_attr('sensor.minridskola_next_lesson', 'location') %}
            i {{ state_attr('sensor.minridskola_next_lesson', 'location') }}
            {% endif %}
```

### Avisera när ridläraren lämnar ett nytt meddelande
```yaml
automation:
  - alias: "Meddelande från ridläraren"
    trigger:
      - platform: state
        entity_id: sensor.minridskola_next_lesson
        attribute: message
    condition:
      - condition: template
        value_template: "{{ trigger.to_state.attributes.message not in ('', none) }}"
    action:
      - action: notify.mobile_app_din_telefon
        data:
          title: "📢 Nytt meddelande från ridläraren"
          message: "{{ state_attr('sensor.minridskola_next_lesson', 'message') }}"
```

### Avisera när en ny häst dyker upp i historiken (byte av häst)
```yaml
automation:
  - alias: "Ny häst i historiken"
    trigger:
      - platform: state
        entity_id: sensor.minridskola_last_horse
    condition:
      - condition: template
        value_template: >
          {{ trigger.from_state.state not in ('unavailable','unknown','')
             and trigger.to_state.state != trigger.from_state.state }}
    action:
      - action: notify.mobile_app_din_telefon
        data:
          title: "🐎 Ny häst"
          message: "Barnet red {{ trigger.to_state.state }} (tidigare {{ trigger.from_state.state }})"
```

### Tvinga uppdatering (bra vid felsökning)
```yaml
script:
  refresh_minridskola:
    alias: "Uppdatera Min Ridskola nu"
    sequence:
      - action: button.press
        target:
          entity_id: button.minridskola_refresh
```
