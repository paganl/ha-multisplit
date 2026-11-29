"""The shipped spec, and the answers laid over it.

`questionnaire.yaml` is authored with one installation's answers in it. What
ships is a spec: the same questions, the answers folded into defaults, and
nothing site-specific. The entry then stores only what differs.

These are the properties that have to hold for that to be safe.
"""

from pathlib import Path

import pytest
import yaml

import generate

ROOT = Path(__file__).resolve().parent.parent
QUESTIONNAIRE = yaml.safe_load((ROOT / "questionnaire.yaml").read_text(encoding="utf-8"))
SHIPPED = yaml.safe_load(
    (ROOT / "custom_components" / "multisplit" / "spec.yaml").read_text(encoding="utf-8")
)


@pytest.fixture
def spec() -> dict:
    return generate.spec_from(QUESTIONNAIRE)


def test_the_shipped_spec_matches_the_questionnaire(spec):
    """CI regenerates it; this says so in the suite as well, because a stale
    spec means the UI asks last release's questions."""
    assert SHIPPED == spec


def test_the_spec_carries_no_answers(spec):
    for question in generate.questions_of(spec).values():
        assert "answer" not in question
        assert "assume" not in question


def test_site_specific_questions_get_no_default(spec):
    """An entity id or a room list from somewhere else is not a starting
    point, it is a wrong answer that looks like a right one."""
    for question in generate.questions_of(spec).values():
        if question.get("type") in generate.SITE_SPECIFIC:
            assert "default" not in question, question["id"]


def test_only_four_questions_have_to_be_answered(spec):
    """The whole argument for a guided setup: everything else has a default
    that has run a real installation."""
    assert generate.questions_of(spec).keys() >= {"outdoor_sensor", "groups", "rooms"}
    must_answer = [
        q["id"] for q in generate.questions_of(spec).values() if "default" not in q
    ]
    assert sorted(must_answer) == ["groups", "outdoor_sensor", "rooms", "surplus_sensor"]


def test_a_measured_default_is_not_marked_unmeasured(spec):
    """A number taken off a real installation is measured, even though it was
    not measured *here*. Only a guess should carry the warning."""
    questionnaire = generate.questionnaire_from(spec, {})
    questions = {
        q["id"]: q for s in questionnaire["sections"] for q in s["questions"]
    }
    measured = [q["id"] for q in generate.questions_of(spec).values() if q.get("measured")]
    assert measured, "the reference installation answered something"
    for key in measured:
        assert questions[key].get("answer") is not None
        assert "assume" not in questions[key]


def test_an_unmeasured_default_still_warns(spec):
    questionnaire = generate.questionnaire_from(spec, {})
    questions = {q["id"]: q for s in questionnaire["sections"] for q in s["questions"]}
    guessed = [
        q["id"] for q in generate.questions_of(spec).values() if q.get("measured") is False
    ]
    assert guessed
    for key in guessed:
        assert questions[key].get("answer") is None
        assert "assume" in questions[key]


def test_the_round_trip_is_byte_identical(spec):
    """Spec plus the authored answers must render exactly the file the
    authored questionnaire renders. Anything else is a silent config change
    on upgrade."""
    authored, _, _ = generate.generate(QUESTIONNAIRE)
    answers = generate.answers_from_questionnaire(QUESTIONNAIRE)
    through_spec, _, _ = generate.generate(generate.questionnaire_from(spec, answers))
    assert through_spec == authored


def test_importing_a_config_stores_only_what_differs(spec):
    """Importing a file written against these defaults must not freeze them:
    the point of a default is that a later release can improve it."""
    rendered, _, _ = generate.generate(QUESTIONNAIRE)
    imported = generate.answers_from_config(spec, yaml.safe_load(rendered))

    assert set(imported) == {"outdoor_sensor", "surplus_sensor", "groups", "rooms"}
    again, _, _ = generate.generate(generate.questionnaire_from(spec, imported))
    assert again == rendered


def test_import_keeps_an_answer_that_overrides_a_default(spec):
    rendered, _, _ = generate.generate(QUESTIONNAIRE)
    config = yaml.safe_load(rendered)
    question = next(
        q for q in generate.questions_of(spec).values()
        if q.get("type") == "number" and "default" in q
    )
    node = config
    *path, leaf = question["target"].split(".")
    for part in path:
        node = node[part]
    node[leaf] = question["default"] + 1

    imported = generate.answers_from_config(spec, config)
    assert imported[question["id"]] == question["default"] + 1


def test_records_survive_a_round_trip_through_the_config_shape(spec):
    rooms = generate.questions_of(spec)["rooms"]
    authored = generate.answers_from_questionnaire(QUESTIONNAIRE)["rooms"]
    assert generate.from_config(rooms, generate.to_config(rooms, authored)) == authored


def test_an_unknown_key_in_the_file_is_ignored_not_imported(spec):
    """A configuration from a newer release must not poison an older one."""
    rendered, _, _ = generate.generate(QUESTIONNAIRE)
    config = yaml.safe_load(rendered)
    config["something_from_the_future"] = {"nested": 1}
    imported = generate.answers_from_config(spec, config)
    assert "something_from_the_future" not in imported
