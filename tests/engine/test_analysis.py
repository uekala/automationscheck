"""Tests für die Automations-Analyse mit kleinen, künstlichen Automationen."""

from __future__ import annotations

import pytest

from custom_components.automationscheck.engine import (
    CONFLICT,
    ERROR,
    IDLE_TRIGGER,
    LOOP,
    NOTE,
    SELF_TRIGGER,
    UNKNOWN_TRIGGER_ID,
    WARNING,
    analyse,
    build_unit,
    inline_scripts,
)
from custom_components.automationscheck.engine.model import as_list

MODES = {"input_select.haus_modus": frozenset({"Zuhause", "Abwesend", "Kino", "Urlaub"})}


def units(*configs, scripts=()):
    result = {}
    for index, config in enumerate(configs):
        entity_id = f"automation.a{index}"
        result[entity_id] = build_unit(
            entity_id, config.get("alias", entity_id), "automation", config
        )
    for name, config in scripts:
        result[f"script.{name}"] = build_unit(f"script.{name}", name, "script", config)
    inline_scripts(result)
    return list(result.values())


def kinds(findings):
    return [(f.severity, f.kind) for f in findings]


GUARDED_A = {
    "alias": "Alarm folgt Modus",
    "triggers": [{"trigger": "state", "entity_id": "input_select.haus_modus"}],
    "actions": [
        {
            "if": [
                {
                    "condition": "state",
                    "entity_id": "input_select.haus_modus",
                    "state": ["Abwesend", "Urlaub"],
                }
            ],
            "then": [
                {
                    "action": "alarm_control_panel.alarm_arm_away",
                    "target": {"entity_id": "alarm_control_panel.hub"},
                }
            ],
            "else": [
                {
                    "action": "alarm_control_panel.alarm_arm_home",
                    "target": {"entity_id": "alarm_control_panel.hub"},
                }
            ],
        }
    ],
}
GUARDED_B = {
    "alias": "Modus folgt Alarm",
    "triggers": [{"trigger": "state", "entity_id": "alarm_control_panel.hub"}],
    "actions": [
        {
            "choose": [
                {
                    "conditions": [
                        {
                            "condition": "state",
                            "entity_id": "alarm_control_panel.hub",
                            "state": "armed_home",
                        },
                        {
                            "condition": "not",
                            "conditions": [
                                {
                                    "condition": "state",
                                    "entity_id": "input_select.haus_modus",
                                    "state": ["Zuhause", "Kino"],
                                }
                            ],
                        },
                    ],
                    "sequence": [
                        {
                            "action": "input_select.select_option",
                            "data": {"option": "Zuhause"},
                            "target": {"entity_id": "input_select.haus_modus"},
                        }
                    ],
                }
            ]
        }
    ],
}


def test_guarded_sync_is_not_a_loop_when_options_are_known():
    assert kinds(analyse(units(GUARDED_A, GUARDED_B), MODES)) == []


def test_guarded_sync_is_only_a_note_without_options():
    assert kinds(analyse(units(GUARDED_A, GUARDED_B))) == [(NOTE, LOOP)]


def test_real_loop_is_a_warning():
    a = {
        "triggers": [{"trigger": "state", "entity_id": "input_boolean.x", "to": "on"}],
        "actions": [
            {"action": "input_boolean.turn_on", "target": {"entity_id": "input_boolean.y"}}
        ],
    }
    b = {
        "triggers": [{"trigger": "state", "entity_id": "input_boolean.y", "to": "on"}],
        "actions": [
            {"action": "input_boolean.turn_on", "target": {"entity_id": "input_boolean.x"}}
        ],
    }
    findings = analyse(units(a, b))
    assert kinds(findings) == [(WARNING, LOOP)]


def test_loop_through_script_is_found():
    a = {
        "triggers": [{"trigger": "state", "entity_id": "input_boolean.x", "to": "on"}],
        "actions": [{"action": "script.kette"}],
    }
    script = {
        "sequence": [{"action": "input_boolean.toggle", "target": {"entity_id": "input_boolean.x"}}]
    }
    findings = analyse(units(a, scripts=[("kette", script)]))
    assert kinds(findings) == [(NOTE, SELF_TRIGGER)]
    assert "(kette)" in findings[0].lines[0]


def test_race_on_shared_time_trigger():
    open_cover = {
        "alias": "Auf",
        "triggers": [{"trigger": "time", "at": "07:00:00"}],
        "actions": [{"action": "cover.open_cover", "target": {"entity_id": "cover.wz"}}],
    }
    close_cover = {
        "alias": "Zu",
        "triggers": [{"trigger": "time", "at": "07:00:00"}],
        "actions": [{"action": "cover.close_cover", "target": {"entity_id": "cover.wz"}}],
    }
    assert kinds(analyse(units(open_cover, close_cover))) == [(WARNING, CONFLICT)]


def test_race_excluded_by_conditions_and_trigger_values():
    away = {
        "triggers": [{"trigger": "state", "entity_id": "input_select.haus_modus"}],
        "conditions": [
            {"condition": "state", "entity_id": "input_select.haus_modus", "state": "Abwesend"}
        ],
        "actions": [{"action": "light.turn_off", "target": {"entity_id": "light.flur"}}],
    }
    home = {
        "triggers": [{"trigger": "state", "entity_id": "input_select.haus_modus", "to": "Zuhause"}],
        "actions": [{"action": "light.turn_on", "target": {"entity_id": "light.flur"}}],
    }
    assert analyse(units(away, home), MODES) == []


def test_from_trigger_excludes_old_state():
    cinema = {
        "triggers": [{"trigger": "state", "entity_id": "input_select.haus_modus"}],
        "actions": [
            {
                "choose": [
                    {
                        "conditions": [
                            {
                                "condition": "state",
                                "entity_id": "input_select.haus_modus",
                                "state": "Kino",
                            }
                        ],
                        "sequence": [
                            {"action": "cover.close_cover", "target": {"entity_id": "cover.wz"}}
                        ],
                    }
                ]
            }
        ],
    }
    leave = {
        "triggers": [{"trigger": "state", "entity_id": "input_select.haus_modus", "from": "Kino"}],
        "actions": [{"action": "cover.open_cover", "target": {"entity_id": "cover.wz"}}],
    }
    assert analyse(units(cinema, leave), MODES) == []


def test_delayed_or_different_duration_is_not_simultaneous():
    on = {
        "triggers": [{"trigger": "state", "entity_id": "binary_sensor.p", "to": "on"}],
        "actions": [{"action": "light.turn_on", "target": {"entity_id": "light.bad"}}],
    }
    later = {
        "triggers": [
            {"trigger": "state", "entity_id": "binary_sensor.p", "to": "on", "for": {"minutes": 20}}
        ],
        "actions": [{"action": "light.turn_off", "target": {"entity_id": "light.bad"}}],
    }
    waiting = {
        "triggers": [{"trigger": "state", "entity_id": "binary_sensor.p", "to": "on"}],
        "actions": [
            {"delay": {"seconds": 30}},
            {"action": "light.turn_off", "target": {"entity_id": "light.bad"}},
        ],
    }
    assert analyse(units(on, later)) == []
    assert analyse(units(on, waiting)) == []


def _waiting(duration, action):
    return {
        "triggers": [
            {"trigger": "state", "entity_id": "binary_sensor.p", "to": "on", "for": duration}
        ],
        "actions": [{"action": action, "target": {"entity_id": "light.bad"}}],
    }


def test_templated_duration_does_not_abort_the_check():
    template = {"minutes": "{{ states('input_number.wartezeit') | int }}"}
    unit = units(_waiting(template, "light.turn_on"))[0]
    assert unit.triggers[0].for_key is not None
    assert (
        analyse(units(_waiting(template, "light.turn_on"), _waiting(None, "light.turn_off"))) == []
    )


def test_zero_duration_counts_as_simultaneous():
    zero = _waiting("00:00:00", "light.turn_on")
    assert kinds(analyse(units(zero, _waiting(None, "light.turn_off")))) == [(WARNING, CONFLICT)]


def test_two_part_duration_means_hours_and_minutes():
    five_minutes = _waiting("00:05", "light.turn_on")
    assert kinds(analyse(units(five_minutes, _waiting("00:05:00", "light.turn_off")))) == [
        (WARNING, CONFLICT)
    ]
    assert kinds(analyse(units(five_minutes, _waiting({"minutes": 5}, "light.turn_off")))) == [
        (WARNING, CONFLICT)
    ]
    assert analyse(units(five_minutes, _waiting("00:00:05", "light.turn_off"))) == []


def _purpose(trigger, action, **options):
    """Zweckgebundener Auslöser (z. B. light.turned_on) mit Ziel und Optionen."""
    config = {"trigger": trigger, "target": {"entity_id": "light.flur"}}
    if options:
        config["options"] = options
    return {
        "triggers": [config],
        "actions": [{"action": action, "target": {"entity_id": "fan.bad"}}],
    }


def test_opposite_purpose_triggers_are_not_simultaneous():
    on = _purpose("light.turned_on", "fan.turn_on", behavior="each")
    off = _purpose("light.turned_off", "fan.turn_off", behavior="each")
    assert analyse(units(on, off)) == []


def test_purpose_trigger_duration_in_options_is_not_simultaneous():
    on = _purpose("light.turned_on", "fan.turn_on")
    later = _purpose("light.turned_on", "fan.turn_off", **{"for": {"minutes": 5}})
    assert analyse(units(on, later)) == []


def test_same_purpose_trigger_still_races():
    on = _purpose("light.turned_on", "fan.turn_on", behavior="each")
    off = _purpose("light.turned_on", "fan.turn_off", behavior="each")
    findings = analyse(units(on, off))
    assert kinds(findings) == [(WARNING, CONFLICT)]
    assert "light.turned_on" in findings[0].placeholders["trigger"]


def test_purpose_trigger_still_races_with_plain_state_trigger():
    on = _purpose("light.turned_on", "fan.turn_on")
    any_change = {
        "triggers": [{"trigger": "state", "entity_id": "light.flur"}],
        "actions": [{"action": "fan.turn_off", "target": {"entity_id": "fan.bad"}}],
    }
    assert kinds(analyse(units(on, any_change))) == [(WARNING, CONFLICT)]


def test_purpose_trigger_with_zero_duration_still_races():
    # Die Oberfläche speichert bei zweckgebundenen Auslösern `for: 00:00:00`
    zero = _purpose("light.turned_on", "fan.turn_on", **{"for": {"hours": 0, "seconds": 0}})
    plain = _purpose("light.turned_on", "fan.turn_off")
    assert kinds(analyse(units(zero, plain))) == [(WARNING, CONFLICT)]


def _pressed(action, **options):
    """Tastendruck auf eine Event-Entität (ab Home Assistant 2026.12 mit press_count)."""
    config = {"trigger": "button.pressed", "target": {"entity_id": "event.taster_flur"}}
    if options:
        config["options"] = options
    return {
        "triggers": [config],
        "actions": [{"action": action, "target": {"entity_id": "light.flur"}}],
    }


def test_single_and_double_press_are_not_simultaneous():
    single = _pressed("light.turn_on")
    double = _pressed("light.turn_off", press_count="2")
    assert analyse(units(single, double)) == []
    explicit = _pressed("light.turn_on", press_count=1)
    assert analyse(units(explicit, _pressed("light.turn_off", press_count=3))) == []


def test_same_press_count_still_races():
    findings = analyse(
        units(_pressed("light.turn_on", press_count="2"), _pressed("light.turn_off", press_count=2))
    )
    assert kinds(findings) == [(WARNING, CONFLICT)]
    # Ohne Angabe gilt wie in Home Assistant ein einfacher Druck
    assert kinds(
        analyse(units(_pressed("light.turn_on"), _pressed("light.turn_off", press_count="1")))
    ) == [(WARNING, CONFLICT)]


def _selecting(trigger, entity, action, **options):
    config = {"trigger": trigger, "target": {"entity_id": entity}}
    if options:
        config["options"] = options
    return {
        "triggers": [config],
        "actions": [{"action": action, "target": {"entity_id": "light.flur"}}],
    }


@pytest.mark.parametrize(
    ("trigger", "entity", "option", "first", "second"),
    [
        ("event.received", "event.taster_flur", "event_type", ["single_press"], ["double_press"]),
        ("climate.hvac_mode_changed", "climate.bad", "hvac_mode", "heat", "cool"),
        ("humidifier.mode_changed", "humidifier.keller", "mode", "eco", "boost"),
        (
            "water_heater.operation_mode_changed",
            "water_heater.boiler",
            "operation_mode",
            "eco",
            "electric",
        ),
    ],
)
def test_selecting_options_must_overlap_to_race(trigger, entity, option, first, second):
    a = _selecting(trigger, entity, "light.turn_on", **{option: first})
    b = _selecting(trigger, entity, "light.turn_off", **{option: second})
    assert analyse(units(a, b)) == []
    both = [*as_list(first), *as_list(second)]
    c = _selecting(trigger, entity, "light.turn_off", **{option: both})
    assert kinds(analyse(units(a, c))) == [(WARNING, CONFLICT)]
    # Fehlt die Option, bleibt der Auslöser offen und der Konflikt wird gemeldet
    d = _selecting(trigger, entity, "light.turn_off")
    assert kinds(analyse(units(a, d))) == [(WARNING, CONFLICT)]


def _is(condition, entity, **options):
    """Zweckgebundene Bedingung, z. B. switch.is_on, mit Ziel und Optionen."""
    config = {"condition": condition, "target": {"entity_id": entity}}
    if options:
        config["options"] = options
    return config


def _guarded(condition, action):
    return {
        "triggers": [{"trigger": "state", "entity_id": "binary_sensor.p", "to": "on"}],
        "conditions": [condition],
        "actions": [{"action": action, "target": {"entity_id": "cover.wz"}}],
    }


def test_opposite_purpose_conditions_exclude_each_other():
    guests = _guarded(_is("switch.is_on", "input_boolean.gaeste"), "cover.close_cover")
    alone = _guarded(
        _is("switch.is_off", "input_boolean.gaeste", behavior="any", **{"for": "00:00:00"}),
        "cover.open_cover",
    )
    assert analyse(units(guests, alone)) == []
    away = _is("select.is_option_selected", "input_select.haus_modus", option=["Abwesend"])
    home = _is("select.is_option_selected", "input_select.haus_modus", option="Zuhause")
    assert (
        analyse(units(_guarded(away, "cover.close_cover"), _guarded(home, "cover.open_cover")))
        == []
    )


def test_purpose_condition_is_negated_in_else_branch():
    branches = {
        "triggers": [{"trigger": "state", "entity_id": "binary_sensor.p", "to": "on"}],
        "actions": [
            {
                "if": [_is("lock.is_locked", "lock.haustuer")],
                "then": [{"action": "light.turn_off", "target": {"entity_id": "light.flur"}}],
                "else": [{"action": "light.turn_on", "target": {"entity_id": "light.flur"}}],
            }
        ],
    }
    locked = {
        "triggers": [{"trigger": "state", "entity_id": "binary_sensor.p", "to": "on"}],
        "conditions": [_is("lock.is_locked", "lock.haustuer")],
        "actions": [{"action": "light.turn_off", "target": {"entity_id": "light.flur"}}],
    }
    assert analyse(units(branches, locked)) == []


def test_purpose_conditions_that_may_overlap_still_race():
    close = _guarded(_is("switch.is_on", "input_boolean.gaeste"), "cover.close_cover")
    # Optionen mit gemeinsamem Wert
    modes = [
        _is("select.is_option_selected", "input_select.haus_modus", option=options)
        for options in (["Abwesend", "Kino"], ["Kino"])
    ]
    pair = units(_guarded(modes[0], "cover.close_cover"), _guarded(modes[1], "cover.open_cover"))
    assert kinds(analyse(pair, MODES)) == [(WARNING, CONFLICT)]
    # Irgendeine von mehreren Entitäten genügt
    either = _is("switch.is_off", ["input_boolean.gaeste", "input_boolean.kinder"])
    assert kinds(analyse(units(close, _guarded(either, "cover.open_cover")))) == [
        (WARNING, CONFLICT)
    ]
    # Ziel über einen Bereich: weitere Entitäten können zutreffen
    area = {
        "condition": "switch.is_off",
        "target": {"entity_id": "input_boolean.gaeste", "area_id": "wohnzimmer"},
    }
    assert kinds(analyse(units(close, _guarded(area, "cover.open_cover")))) == [(WARNING, CONFLICT)]
    # Andere Domäne als die Bedingung: zählt in Home Assistant nicht
    assert kinds(
        analyse(
            units(close, _guarded(_is("light.is_off", "input_boolean.gaeste"), "cover.open_cover"))
        )
    ) == [(WARNING, CONFLICT)]


def test_purpose_condition_with_duration_is_not_negated():
    # Ist die Lampe erst seit kurzem an, läuft der Sonst-Zweig – zugleich mit `on`
    branches = {
        "triggers": [{"trigger": "state", "entity_id": "binary_sensor.p", "to": "on"}],
        "actions": [
            {
                "if": [_is("light.is_on", "light.flur", **{"for": {"minutes": 10}})],
                "then": [{"action": "cover.close_cover", "target": {"entity_id": "cover.wz"}}],
                "else": [{"action": "cover.open_cover", "target": {"entity_id": "cover.wz"}}],
            }
        ],
    }
    on = _guarded(_is("light.is_on", "light.flur"), "cover.close_cover")
    assert kinds(analyse(units(branches, on))) == [(WARNING, CONFLICT)]


def test_unknown_trigger_id_is_an_error():
    config = {
        "triggers": [{"trigger": "state", "entity_id": "binary_sensor.p", "to": "on", "id": "an"}],
        "actions": [
            {
                "choose": [
                    {
                        "conditions": [{"condition": "trigger", "id": "aus"}],
                        "sequence": [
                            {"action": "light.turn_off", "target": {"entity_id": "light.a"}}
                        ],
                    }
                ]
            }
        ],
    }
    findings = analyse(units(config))
    assert (ERROR, UNKNOWN_TRIGGER_ID) in kinds(findings)
    assert (NOTE, IDLE_TRIGGER) in kinds(findings)  # Auslöser „an“ bewirkt nichts


def test_trigger_entity_template_is_resolved():
    config = {
        "triggers": [{"trigger": "state", "entity_id": ["light.a", "light.b"]}],
        "actions": [{"action": "light.toggle", "target": {"entity_id": "{{ trigger.entity_id }}"}}],
    }
    unit = units(config)[0]
    assert {w.entity for w in unit.writes} == {"light.a", "light.b"}
    assert kinds(analyse([unit])) == [(NOTE, SELF_TRIGGER)]


def test_reconnect_trigger_is_not_hit_by_writes():
    config = {
        "triggers": [{"trigger": "state", "entity_id": "cover.sz", "from": "unavailable"}],
        "actions": [{"action": "cover.close_cover", "target": {"entity_id": "cover.sz"}}],
    }
    assert analyse(units(config)) == []


def test_blueprints_are_skipped():
    unit = build_unit("automation.bp", "BP", "automation", {"use_blueprint": {"path": "x.yaml"}})
    assert unit.uses_blueprint == "x.yaml"
    assert analyse([unit]) == []
