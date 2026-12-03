"""Questionnaire → configuration YAML.

Shared by the command line tool and the integration's options flow, so the
file a person edits by hand and the form they fill in through the Home
Assistant UI go through exactly the same validation and produce exactly the
same output.

Imports yaml and the standard library only -- no Home Assistant, and no
relative imports, so it can be imported as ``generate`` from the tools or as
``custom_components.multisplit.generate`` inside Home Assistant.

Nothing here invents a value. An unanswered question either has an `assume`,
in which case the output is marked UNMEASURED, or it is reported as missing.
"""

from __future__ import annotations

import textwrap
from typing import Any

import yaml

HEADER = """\
# Multi-split climate control — generated configuration.
#
# DO NOT EDIT. Nothing reads this file. It is a rendering of the answers the
# integration holds, kept for version control, for review, or to seed another
# installation.
#
# To change a running installation: Settings → Devices & services →
# Multi-split climate → Configure. To seed one from this file, put it in the
# configuration directory before adding the integration, or call the
# multisplit.import_config service.
#
# No threshold, curve, entity id or room name lives in the Python. Lines
# marked UNMEASURED are assumptions standing in for a question nobody has
# answered yet — they are the ones worth revisiting first.
"""


class AnswerError(Exception):
    pass


class Flow(list):
    """A list to render inline, so curves read as [outdoor, value] pairs."""


yaml.SafeDumper.add_representer(
    Flow,
    lambda dumper, data: dumper.represent_sequence(
        "tag:yaml.org,2002:seq", data, flow_style=True
    ),
)


# --------------------------------------------------------------------------
# Answer validation
# --------------------------------------------------------------------------


def _number(value: Any, where: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise AnswerError(f"{where}: expected a number, got {value!r}")
    return float(value)


def validate(question: dict, value: Any) -> Any:
    kind = question.get("type", "number")
    where = question["id"]

    if kind == "entity":
        domain = question["domain"]
        if value is None and question.get("optional"):
            return None
        if not isinstance(value, str) or not value.startswith(f"{domain}."):
            raise AnswerError(f"{where}: expected a {domain}.* entity id, got {value!r}")
        return value

    if kind == "number":
        return _number(value, where)

    if kind == "text":
        if not isinstance(value, str) or not value.strip():
            raise AnswerError(f"{where}: expected a non-empty string, got {value!r}")
        return value.strip()

    if kind == "boolean":
        if not isinstance(value, bool):
            raise AnswerError(f"{where}: expected true or false, got {value!r}")
        return value

    if kind == "number_or_null":
        return None if value is None else _number(value, where)

    if kind == "choice":
        if value not in question["options"]:
            raise AnswerError(f"{where}: expected one of {question['options']}, got {value!r}")
        return value

    if kind == "pair":
        if not isinstance(value, list) or len(value) != 2:
            raise AnswerError(f"{where}: expected two values, got {value!r}")
        return Flow(_number(v, where) for v in value)

    if kind == "curve":
        if not isinstance(value, list) or not value:
            raise AnswerError(f"{where}: expected a non-empty list of [outdoor, value] pairs")
        points = []
        for point in value:
            if not isinstance(point, list) or len(point) != 2:
                raise AnswerError(f"{where}: expected [outdoor, value], got {point!r}")
            points.append(Flow([_number(point[0], where), _number(point[1], where)]))
        if [p[0] for p in points] != sorted(p[0] for p in points):
            raise AnswerError(f"{where}: curve points must be in ascending outdoor order")
        return points

    if kind == "records":
        return _records(question, value, where)

    raise AnswerError(f"{where}: unknown question type {kind!r}")


def _records(question: dict, value: Any, where: str) -> list[dict]:
    """A list of entries, each carrying a key field.

    Returns the answer in the form it is *authored* in, not the form the
    configuration wants. Those were the same function once, and the result was
    that reconfiguring through the UI wrote the configuration's shape back
    into the questionnaire as the answer -- which is not a valid answer, so
    the next edit of that section failed and the field showed the wrong thing.
    Checking an answer and transforming it are different jobs; `to_config`
    does the second.

    A mapping is accepted as well as a list, and normalised, so a
    questionnaire already damaged by that bug repairs itself on the next read.
    """
    field = question["key_field"]

    if isinstance(value, dict):
        value = [{field: key, **(body or {})} for key, body in value.items()]

    if not isinstance(value, list) or not value:
        raise AnswerError(f"{where}: expected a non-empty list of entries")

    seen: set[str] = set()
    records: list[dict] = []
    for record in value:
        if not isinstance(record, dict) or field not in record:
            raise AnswerError(f"{where}: every entry needs a '{field}', got {record!r}")
        key = record[field]
        if key in seen:
            raise AnswerError(f"{where}: duplicate {field} {key!r}")
        seen.add(key)
        records.append(dict(record))
    return records


def to_config(question: dict, answer: Any) -> Any:
    """The answer in the shape the generated configuration wants.

    Only `records` differs: the questionnaire lists entries so each one reads
    as a unit, while the configuration keys them so the loader can look one
    up. Everything else is already in its final form.
    """
    if question.get("type") != "records":
        return answer

    field = question["key_field"]
    return {
        record[field]: {
            key: (Flow(value) if isinstance(value, list) else value)
            for key, value in record.items()
            if key != field
        }
        for record in answer
    }


# --------------------------------------------------------------------------
# Building the tree
# --------------------------------------------------------------------------


class Node:
    """An ordered tree that remembers which question produced each key."""

    def __init__(self) -> None:
        self.children: dict[str, Node] = {}
        self.value: Any = None
        self.leaf = False
        self.comment: list[str] = []

    def at(self, path: list[str]) -> Node:
        node = self
        for part in path:
            node = node.children.setdefault(part, Node())
        return node


def build(questionnaire: dict) -> tuple[Node, list[str], list[str]]:
    root = Node()
    assumed: list[str] = []
    missing: list[str] = []

    for section in questionnaire["sections"]:
        first = True
        for question in section["questions"]:
            answer = question.get("answer")

            if answer is None:
                if question.get("optional"):
                    # Left blank on purpose. Emit nothing and let the loader
                    # apply its own meaning for absent -- for a sensor, that
                    # the feature it drives is simply off.
                    continue
                if "assume" not in question:
                    missing.append(f"{question['id']}: {question['ask']}")
                    continue
                answer = question["assume"]
                assumed.append(question["id"])
                marked = True
            else:
                marked = False

            value = to_config(question, validate(question, answer))

            node = root.at(question["target"].split("."))
            node.leaf = True
            node.value = value

            comment: list[str] = []
            if first:
                comment.append("")
                comment.append(f"=== {section['title']} ===")
                if section.get("note"):
                    comment.append("")
                    comment.extend(wrap(section["note"]))
                comment.append("")
                first = False
            comment.append(question["ask"])
            if question.get("why"):
                comment.extend(wrap(question["why"]))
            if question.get("unit"):
                comment.append(f"Units: {question['unit']}.")
            if marked:
                comment.append("UNMEASURED — assumed; the question was left blank.")
            node.comment = comment

    return root, assumed, missing


def wrap(text: str, width: int = 72) -> list[str]:
    return textwrap.wrap(" ".join(text.split()), width=width)


# --------------------------------------------------------------------------
# Rendering
# --------------------------------------------------------------------------


def render(node: Node, indent: int = 0) -> list[str]:
    lines: list[str] = []
    pad = " " * indent

    for key, child in node.children.items():
        for line in child.comment:
            lines.append(f"{pad}# {line}".rstrip())

        if child.leaf:
            dumped = yaml.safe_dump(
                {key: child.value},
                default_flow_style=False,
                sort_keys=False,
                allow_unicode=True,
            ).rstrip()
            lines.extend(f"{pad}{line}" for line in dumped.splitlines())
        else:
            lines.append(f"{pad}{key}:")
            lines.extend(render(child, indent + 2))

    return lines


def generate(questionnaire: dict) -> tuple[str, list[str], list[str]]:
    """Render the configuration, and say what was assumed and what is missing."""
    root, assumed, missing = build(questionnaire)
    body = "\n".join(render(root))
    return f"{HEADER}\n{body}\n", assumed, missing


# --------------------------------------------------------------------------
# Translations
# --------------------------------------------------------------------------


ESSENTIALS = ("outdoor_sensor", "surplus_sensor")


def _field_text(question: dict) -> tuple[dict, dict]:
    """Labels and help for the fields of one record question."""
    labels = {
        field["name"]: field.get("label", field["name"])
        for field in question.get("fields", [])
    }
    help_text = {
        field["name"]: " ".join(field.get("help", "").split())
        for field in question.get("fields", [])
        if field.get("help")
    }
    return labels, help_text


def render_translations(questionnaire: dict) -> dict:
    """Build the integration's translations from the questionnaire.

    Every label and every piece of helper text in the UI is the question and
    its explanation, out of the same file the configuration is built from, so
    the form cannot drift from the questions. Generated at build time and
    shipped: the integration never writes these at runtime, because an update
    would overwrite them and the installed files would stop matching the
    release.
    """
    labels: dict[str, str] = {}
    descriptions: dict[str, str] = {}
    by_id: dict[str, dict] = {}

    for section in questionnaire["sections"]:
        for question in section["questions"]:
            by_id[question["id"]] = question
            label = question["ask"]
            if question.get("unit"):
                label = f"{label} ({question['unit']})"
            labels[question["id"]] = label
            why = " ".join(question.get("why", "").split())
            if "assume" in question and question.get("answer") is None:
                why = f"{why} Currently an assumption, not a measurement."
            descriptions[question["id"]] = why.strip()

    essentials = {key: labels[key] for key in ESSENTIALS if key in labels}
    essential_help = {key: descriptions[key] for key in ESSENTIALS if key in descriptions}

    group_labels, group_help = _field_text(by_id.get("groups", {}))
    room_labels, room_help = _field_text(by_id.get("rooms", {}))

    another = "Add another when this one is saved"
    group_form = {
        "title": "Outdoor unit",
        "description": (
            "One entry per outdoor unit. Rooms on the same outdoor unit cannot "
            "heat and cool at the same time, which is the constraint this "
            "integration exists to manage."
        ),
        "data": {**group_labels, "add_another": another, "remove": "Remove this one"},
        "data_description": group_help,
    }
    room_form = {
        "title": "Room",
        "description": (
            "One entry per room. Everything not asked here has a default that "
            "can be changed later under Advanced."
        ),
        "data": {**room_labels, "add_another": another, "remove": "Remove this one"},
        "data_description": room_help,
    }
    essentials_form = {
        "title": "Sensors",
        "description": (
            "The two entities that have no sensible default. Everything else "
            "ships with one."
        ),
        "data": essentials,
        "data_description": essential_help,
    }

    return {
        "config": {
            "step": {
                "found": {
                    "title": "Start from the file you already have",
                    "description": (
                        "Found {file} in the configuration directory, with "
                        "{summary}. It can be used as a starting point. It is "
                        "read once and never written: from then on the "
                        "configuration lives in Home Assistant, and "
                        "multisplit.export_config writes it back out."
                    ),
                    "data": {"import": "Use it"},
                    "data_description": {
                        "import": (
                            "On: start from the answers in that file. Off: "
                            "answer the questions here and leave the file alone."
                        )
                    },
                },
                "essentials": essentials_form,
                "group": group_form,
                "room": room_form,
            },
            "abort": {
                "single_instance_allowed": "Multi-split climate control is already set up.",
            },
            "error": {
                "invalid_config": "{problems}",
                "invalid_answer": "{problems}",
                "required": "This one has no default, so it has to be answered.",
            },
        },
        "options": {
            "step": {
                "init": {
                    "title": "Multi-split climate control",
                    "menu_options": {
                        "essentials": "Sensors",
                        "rooms": "Rooms",
                        "groups": "Outdoor units",
                        "advanced": "Advanced",
                    },
                },
                "essentials": essentials_form,
                "rooms": {
                    "title": "Rooms",
                    "menu_options": {"edit_room": "Change a room", "add_room": "Add a room"},
                },
                "groups": {
                    "title": "Outdoor units",
                    "menu_options": {
                        "edit_group": "Change an outdoor unit",
                        "add_group": "Add an outdoor unit",
                    },
                },
                "edit_room": {"title": "Which room?", "data": {"which": "Room"}},
                "edit_group": {"title": "Which outdoor unit?", "data": {"which": "Outdoor unit"}},
                "add_room": room_form,
                "add_group": group_form,
                "advanced": {
                    "title": "Advanced",
                    "description": (
                        "Every one of these ships with a default. Clearing a "
                        "field puts it back to the default, so a later release "
                        "that improves it reaches this installation."
                    ),
                    "data": {"section": "Section"},
                },
                "tune": {
                    "title": "{section}",
                    "description": (
                        "Clear a field to go back to the shipped default. "
                        "Curves and pairs are still edited as YAML."
                    ),
                    "data": labels,
                    "data_description": descriptions,
                },
            },
            "error": {
                "invalid_answer": "{problems}",
                "invalid_config": "{problems}",
            },
        },
        "services": {
            "export_config": {
                "name": "Export configuration",
                "description": (
                    "Return the live configuration as commented YAML, to keep "
                    "in version control or to set up another installation."
                ),
            },
            "import_config": {
                "name": "Import configuration",
                "description": (
                    "Replace the configuration with multisplit.yaml or "
                    "questionnaire.yaml from the configuration directory."
                ),
            },
        },
    }


# --------------------------------------------------------------------------
# Spec and answers
# --------------------------------------------------------------------------
#
# The authored `questionnaire.yaml` carries both the questions and one
# installation's answers. What ships inside the integration is a *spec*: the
# same questions with the answers folded into defaults, and no site's values
# in it.
#
# At runtime the entry stores only the answers that differ from those
# defaults. Two things follow. A release that improves a default improves it
# for everyone who never overrode it. And a value nobody has ever measured
# stays visibly unmeasured, instead of being frozen into every installation
# the first time someone opens the form.

#: Answers that are meaningless anywhere but the installation they came from.
#: These never become defaults, however they were answered.
SITE_SPECIFIC = ("entity", "records")

#: Keys the spec drops: the authored answer, and the authoring-time fallback
#: that `default` now carries.
_NOT_IN_SPEC = ("answer", "assume")


def spec_from(questionnaire: dict) -> dict:
    """The shipped spec: the questions, with answers folded into defaults.

    `measured` records where a default came from. An answer is a number
    somebody took off a real installation; an `assume` is a guess that has
    merely not caused trouble yet. The generated configuration says which is
    which, and it should go on saying it.
    """
    sections = []
    for section in questionnaire["sections"]:
        questions = []
        for question in section["questions"]:
            out = {k: v for k, v in question.items() if k not in _NOT_IN_SPEC}
            answer = question.get("answer")
            if question.get("type") in SITE_SPECIFIC:
                pass  # no default: it has to be answered here
            elif answer is not None:
                out["default"] = answer
                out["measured"] = True
            elif "assume" in question:
                out["default"] = question["assume"]
                out["measured"] = False
            questions.append(out)
        sections.append({**section, "questions": questions})
    return {"version": questionnaire.get("version", 1), "sections": sections}


def questions_of(spec: dict) -> dict[str, dict]:
    """Every question in the spec, by id."""
    return {
        question["id"]: question
        for section in spec["sections"]
        for question in section["questions"]
    }


def questionnaire_from(spec: dict, answers: dict) -> dict:
    """Spec plus stored answers, in the shape `build` and `generate` expect.

    A stored answer wins. Failing that a measured default is used as though
    it had been answered, because it was -- just not here. An unmeasured
    default becomes an `assume`, so the generated file goes on marking it
    UNMEASURED until somebody measures it.
    """
    sections = []
    for section in spec["sections"]:
        questions = []
        for question in section["questions"]:
            out = {k: v for k, v in question.items() if k not in ("default", "measured")}
            if question["id"] in answers:
                out["answer"] = answers[question["id"]]
            elif question.get("measured"):
                out["answer"] = question["default"]
            elif "default" in question:
                out["assume"] = question["default"]
            questions.append(out)
        sections.append({**section, "questions": questions})
    return {"version": spec.get("version", 1), "sections": sections}


def answers_from_questionnaire(raw: dict) -> dict:
    """The answers out of an authored questionnaire file."""
    return {
        question["id"]: question["answer"]
        for section in raw["sections"]
        for question in section["questions"]
        if question.get("answer") is not None
    }


def from_config(question: dict, value: Any) -> Any:
    """The inverse of `to_config`: a configuration value as an answer."""
    if question.get("type") != "records":
        return value
    field = question["key_field"]
    return [{field: key, **record} for key, record in value.items()]


_MISSING = object()


def _at(config: dict, path: str) -> Any:
    node: Any = config
    for part in path.split("."):
        if not isinstance(node, dict) or part not in node:
            return _MISSING
        node = node[part]
    return node


def answers_from_config(spec: dict, config: dict) -> dict:
    """Read answers back out of a generated configuration file.

    This is the import path. A value that already equals the shipped default
    is left out, so importing a file written against these defaults stores
    nothing and keeps following them.
    """
    answers: dict = {}
    for question in questions_of(spec).values():
        value = _at(config, question["target"])
        if value is _MISSING:
            continue
        answer = from_config(question, value)
        if question.get("default") == answer:
            continue
        answers[question["id"]] = answer
    return answers
