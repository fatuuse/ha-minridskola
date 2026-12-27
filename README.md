# Min Ridskola (Home Assistant)

Follow riding lessons published on https://minridskola.se.

Svenska: [README.sv.md](README.sv.md)

## Provides
- Calendar `Lessons` per child, with a "Tack up horse" event before each riding lesson (30 minutes by default; set the length, or 0 to turn it off, in Options > Settings)
- Button `Refresh data` (update now)
- Sensors: `Next lesson`, `Upcoming lessons`, `Last horse` (from attendance history)

## Update schedule
Every 2 days, plus 60 minutes before each lesson (lesson details and cancellations are read) and 30 minutes after it ends (attendance history is read). A routine refresh that would fall on a lesson day is skipped. Each refresh signs in and out. The Refresh button reads everything at once.

## Setup

Requires Home Assistant 2026.9.0 or later.

Settings > Devices & services > Add integration > Min Ridskola: choose school, enter username and password, choose child.

If the school list cannot be read, the school is entered manually. The school is then identified by an **ID number** (format `NNNN-NNNN-NNNN`), not by name. Ask your riding school for it.

## Entity IDs
Entity IDs follow Home Assistant's own format (Settings > System > Entity ID format), built from the device name (the child) and the entity name. Existing entities keep their IDs.

## Debug
Add to `configuration.yaml`:

```yaml
logger:
  logs:
    custom_components.minridskola: debug
```

Options > Create debug dump writes redacted raw responses to `<config>/minridskola_debug/`. Review before sharing. Turn on "Capture responses" in Options > Settings to also see captures in diagnostics.

## Notes
- Login uses the child's personal number; one config entry per child.
- Lessons page /XenoWebb/Lektioner/Lekt_Start.aspx lists weekly recurring lessons (weekday + time, no dates). They are expanded 8 weeks ahead, limited to the lesson period from the detail page. The instructor's message is shown as event description.

## Automation examples

### Notify when the next lesson is tomorrow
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
      - action: notify.mobile_app_your_phone
        data:
          title: "🐴 Ridlektion imorgon"
          message: >
            Ridlektion kl {{ as_datetime(states('sensor.minridskola_next_lesson')) | as_local | strftime('%H:%M') }}
            {% if state_attr('sensor.minridskola_next_lesson', 'location') %}
            i {{ state_attr('sensor.minridskola_next_lesson', 'location') }}
            {% endif %}
```

### Notify when the instructor leaves a new message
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
      - action: notify.mobile_app_your_phone
        data:
          title: "📢 Nytt meddelande från ridläraren"
          message: "{{ state_attr('sensor.minridskola_next_lesson', 'message') }}"
```

### Notify when a new horse shows up in the history (horse changed)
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
      - action: notify.mobile_app_your_phone
        data:
          title: "🐎 Ny häst"
          message: "Barnet red {{ trigger.to_state.state }} (tidigare {{ trigger.from_state.state }})"
```

### Force refresh and log result (useful for debugging)
```yaml
script:
  refresh_minridskola:
    alias: "Uppdatera Min Ridskola nu"
    sequence:
      - action: button.press
        target:
          entity_id: button.minridskola_refresh
```
