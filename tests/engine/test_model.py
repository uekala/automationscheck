"""Tests für das Einlesen: Auslöser und Aktionen in ihren Schreibweisen.

Alle Beispiele sind erfunden. Jede Schreibweise hat zwei Seiten: Der Gegenspieler
wird gefunden, und wo es keinen gibt, wird auch keiner gemeldet.
"""

from __future__ import annotations

import pytest

from custom_components.automationscheck.engine import CONFLICT, WARNING, analyse, build_unit
from custom_components.automationscheck.engine.model import parse_triggers

ZEIT = {"trigger": "time", "at": "06:00:00"}
FOUND = [(WARNING, CONFLICT)]
ON = {"action": "light.turn_on", "target": {"entity_id": "light.flur"}}
OFF = {"action": "light.turn_off", "target": {"entity_id": "light.flur"}}


def act(service, entity, **data):
    action = {"action": service, "target": {"entity_id": entity}}
    return {**action, "data": data} if data else action


def unit(index, action, trigger=ZEIT):
    config = {"triggers": [trigger], "actions": action if isinstance(action, list) else [action]}
    return build_unit(f"automation.a{index}", f"A{index}", "automation", config)


def race(first, second, trigger=ZEIT, other_trigger=None):
    findings = analyse([unit(0, first, trigger), unit(1, second, other_trigger or trigger)])
    return [(f.severity, f.kind) for f in findings]


@pytest.mark.parametrize(
    ("first", "second"),
    [
        (
            act("cover.set_cover_position", "cover.wz", position=30),
            act("cover.open_cover", "cover.wz"),
        ),
        (act("lock.lock", "lock.tuer"), act("lock.unlock", "lock.tuer")),
        (
            act("alarm_control_panel.alarm_arm_away", "alarm_control_panel.hub"),
            act("alarm_control_panel.alarm_disarm", "alarm_control_panel.hub"),
        ),
        (
            act("climate.set_hvac_mode", "climate.bad", hvac_mode="heat"),
            act("climate.set_hvac_mode", "climate.bad", hvac_mode="off"),
        ),
        (
            act("climate.set_temperature", "climate.bad", temperature=20),
            act("climate.set_temperature", "climate.bad", temperature=22),
        ),
        (
            act("climate.set_temperature", "climate.bad", temperature=20, hvac_mode="heat"),
            act("climate.set_hvac_mode", "climate.bad", hvac_mode="off"),
        ),
        (
            act("input_select.select_option", "input_select.modus", option="A"),
            act("input_select.select_option", "input_select.modus", option="B"),
        ),
        (
            act("input_number.set_value", "input_number.soll", value=1),
            act("input_number.set_value", "input_number.soll", value=2),
        ),
        (act("timer.start", "timer.ofen"), act("timer.cancel", "timer.ofen")),
        (act("valve.open_valve", "valve.garten"), act("valve.close_valve", "valve.garten")),
        (act("homeassistant.turn_on", "light.flur"), act("light.turn_off", "light.flur")),
    ],
)
def test_opposite_service_calls_are_a_conflict(first, second):
    assert race(first, second) == FOUND


@pytest.mark.parametrize(
    ("first", "second"),
    [
        # gleicher Wert, nur anders geschrieben
        (
            act("cover.close_cover", "cover.wz"),
            act("cover.set_cover_position", "cover.wz", position=0),
        ),
        # anderes Merkmal derselben Entität
        (
            act("climate.set_temperature", "climate.bad", temperature=20),
            act("climate.set_preset_mode", "climate.bad", preset_mode="eco"),
        ),
        # andere Entität
        (act("light.turn_on", "light.a"), act("light.turn_off", "light.b")),
        # Wert steht erst zur Laufzeit fest
        (
            act("cover.set_cover_position", "cover.wz", position="{{ p }}"),
            act("cover.close_cover", "cover.wz"),
        ),
        # ausgeschalteter Schritt
        (ON, {**OFF, "enabled": False}),
        # Bereiche werden nicht aufgelöst
        (ON, {"action": "light.turn_off", "target": {"area_id": "flur"}}),
    ],
)
def test_calls_that_cannot_clash_are_not_reported(first, second):
    assert race(first, second) == []


@pytest.mark.parametrize(
    ("trigger", "other", "expected"),
    [
        (ZEIT, {"trigger": "time", "at": "06:00:00"}, FOUND),
        (ZEIT, {"trigger": "time", "at": "06:30:00"}, []),
        ({"trigger": "sun", "event": "sunset"}, {"trigger": "sun", "event": "sunset"}, FOUND),
        (
            {"trigger": "sun", "event": "sunset"},
            {"trigger": "sun", "event": "sunset", "offset": "-00:30:00"},
            [],
        ),
        (
            {"trigger": "event", "event_type": "tuer_auf"},
            {"trigger": "event", "event_type": "tuer_auf"},
            FOUND,
        ),
        (
            {"trigger": "event", "event_type": "tuer_auf"},
            {"trigger": "event", "event_type": "tuer_zu"},
            [],
        ),
        (
            {"trigger": "homeassistant", "event": "start"},
            {"trigger": "homeassistant", "event": "start"},
            FOUND,
        ),
        (ZEIT, {"trigger": "event", "event_type": "06:00:00"}, []),
    ],
    ids=[
        "gleiche-zeit",
        "andere-zeit",
        "gleicher-sonnenuntergang",
        "sonnenuntergang-mit-versatz",
        "gleiches-ereignis",
        "anderes-ereignis",
        "beide-beim-start",
        "zeit-gegen-ereignis",
    ],
)
def test_fixed_triggers_only_race_when_they_match(trigger, other, expected):
    assert race(ON, OFF, trigger, other) == expected


@pytest.mark.parametrize(
    "off",
    [
        {"action": "light.turn_off", "target": {"entity_id": ["light.flur"]}},
        {"action": "light.turn_off", "data": {"entity_id": "light.flur"}},
        {"service": "light.turn_off", "entity_id": "light.flur"},
        {"action": "light.turn_off", "target": {"entity_id": "light.kueche, light.flur"}},
    ],
    ids=["liste", "in-data", "alt-mit-service", "kommagetrennt"],
)
def test_every_spelling_of_the_target_is_read(off):
    assert race(ON, off) == FOUND


def test_legacy_spelling_of_a_whole_automation_is_read():
    legacy = {
        "alias": "Alt",
        "trigger": [{"platform": "time", "at": "06:00:00"}],
        "condition": [],
        "action": [{"service": "light.turn_on", "entity_id": "light.flur"}],
    }
    current = {"triggers": [ZEIT], "actions": [OFF]}
    findings = analyse(
        [
            build_unit("automation.alt", "Alt", "automation", legacy),
            build_unit("automation.neu", "Neu", "automation", current),
        ]
    )
    assert [(f.severity, f.kind) for f in findings] == FOUND


@pytest.mark.parametrize(
    "wrap",
    [
        lambda a: {"sequence": [a]},
        lambda a: {"parallel": [a]},
        lambda a: {"choose": [], "default": [a]},
        lambda a: {
            "if": [{"condition": "state", "entity_id": "input_boolean.gast", "state": "on"}],
            "then": [a],
        },
    ],
    ids=["sequence", "parallel", "default", "if"],
)
def test_actions_inside_blocks_are_found(wrap):
    assert race(wrap(ON), OFF) == FOUND


def test_unknown_purpose_condition_neither_aborts_nor_restricts():
    # Unbekannte Bedingung: schränkt wie jede andere unbekannte nichts ein (README, „Grenzen“)
    guarded = {
        "if": [{"condition": "button.is_being_held", "target": {"entity_id": "button.wand"}}]
    }
    assert race({**guarded, "then": [ON]}, OFF) == FOUND


def test_template_trigger_reads_every_way_to_name_an_entity():
    raw = {
        "trigger": "template",
        "value_template": "{{ is_state('light.a', 'on') and states('sensor.b') | int > 3"
        " or states.switch.c.state == 'on' }}",
    }
    found = {(t.kind, t.entity) for t in parse_triggers([raw])}
    assert found == {("template", "light.a"), ("template", "sensor.b"), ("template", "switch.c")}


def test_held_triggers_keep_their_kind_and_entity():
    held = parse_triggers([{"trigger": "button.held", "target": {"entity_id": "button.wand"}}])
    ended = parse_triggers(
        [{"trigger": "button.hold_ended", "target": {"entity_id": "button.wand"}}]
    )
    assert [(t.kind, t.entity, t.key) for t in held] == [("state", "button.wand", "button.held")]
    assert [(t.kind, t.entity, t.key) for t in ended] == [
        ("state", "button.wand", "button.hold_ended")
    ]


def test_held_trigger_on_an_area_is_not_read_as_an_entity():
    (trigger,) = parse_triggers([{"trigger": "button.held", "target": {"area_id": "flur"}}])
    assert (trigger.kind, trigger.entity, trigger.key) == ("other", None, None)


def test_held_and_pressed_on_one_button_race_only_with_themselves():
    held = {"trigger": "button.held", "target": {"entity_id": "button.wand"}}
    pressed = {"trigger": "button.pressed", "target": {"entity_id": "button.wand"}}
    assert race(ON, OFF, held, pressed) == []
    assert race(ON, OFF, held, held) == FOUND
