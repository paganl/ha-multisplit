"""The configuration the integration runs on, and where it comes from.

The entry owns the configuration. Answers live in the config entry's
options, are edited through the config and options flows, and are included
in backups. Nothing here ever writes to the configuration directory: a file
a person wrote and commented is theirs, and an integration that rewrites it
destroys work it cannot see.

The entry rather than a separate store, because the entry already reloads
the integration when its options change, and a few dozen answers are not
what a store is for.

YAML still has two jobs, both read-only from the integration's side. It
*seeds* an entry -- a `multisplit.yaml` or `questionnaire.yaml` already in
the configuration directory is imported at first setup, so an existing
installation upgrades without answering anything. And it *records* one: the
export renders the live configuration back out in the same commented form,
to be committed somewhere and used to seed the next installation.

Only answers that differ from the shipped defaults are stored. A release
that improves a default then improves it for everyone who never overrode it.

See DESIGN-configuration.md.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import yaml

from .const import CONFIG_FILE, QUESTIONNAIRE_FILE
from .core.config import SystemConfig, load
from .generate import (
    answers_from_config,
    answers_from_questionnaire,
    generate,
    questionnaire_from,
    questions_of,
)

_LOGGER = logging.getLogger(__name__)

SPEC_FILE = Path(__file__).parent / "spec.yaml"


def load_spec() -> dict:
    """The questions as this release ships them."""
    with open(SPEC_FILE, encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def render(spec: dict, answers: dict) -> str:
    """The configuration as commented YAML -- the export, and what is parsed."""
    rendered, _assumed, missing = generate(questionnaire_from(spec, answers))
    if missing:
        raise MissingAnswers(missing)
    return rendered


def build(spec: dict, answers: dict) -> SystemConfig:
    """Answers to a validated configuration, through the same loader as a file."""
    return load(yaml.safe_load(render(spec, answers)))


def unanswered(spec: dict, answers: dict) -> list[str]:
    """Question ids that have neither an answer nor a default."""
    return [
        question["id"]
        for question in questions_of(spec).values()
        if question["id"] not in answers
        and "default" not in question
        and not question.get("optional")
    ]


class MissingAnswers(Exception):
    """Raised rather than rendering a configuration with holes in it."""

    def __init__(self, missing: list[str]) -> None:
        self.missing = missing
        super().__init__("; ".join(missing))


# --------------------------------------------------------------------------
# Seeding from a file
# --------------------------------------------------------------------------


def _read(path: Path) -> Any:
    with open(path, encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def import_from_disk(hass_config_dir: str, spec: dict) -> tuple[dict, str | None]:
    """Answers from whatever the configuration directory already holds.

    ``questionnaire.yaml`` first, because it holds the answers as they were
    given. Failing that ``multisplit.yaml``, read back through each
    question's ``target``. Returns the answers and which file they came
    from, or an empty dict and None.
    """
    root = Path(hass_config_dir)

    questionnaire = root / QUESTIONNAIRE_FILE
    if questionnaire.exists():
        try:
            raw = _read(questionnaire)
            if isinstance(raw, dict) and raw.get("sections"):
                authored = answers_from_questionnaire(raw)
                # Drop anything that merely restates a shipped default, so an
                # import does not freeze this release's defaults forever.
                questions = questions_of(spec)
                answers = {
                    key: value
                    for key, value in authored.items()
                    if key in questions and questions[key].get("default") != value
                }
                return answers, QUESTIONNAIRE_FILE
        except (OSError, yaml.YAMLError) as error:
            _LOGGER.warning("multisplit: could not read %s: %s", questionnaire, error)

    config = root / CONFIG_FILE
    if config.exists():
        try:
            raw = _read(config)
            if isinstance(raw, dict):
                return answers_from_config(spec, raw), CONFIG_FILE
        except (OSError, yaml.YAMLError) as error:
            _LOGGER.warning("multisplit: could not read %s: %s", config, error)

    return {}, None


# --------------------------------------------------------------------------
# Where the answers live
# --------------------------------------------------------------------------

#: The key the answers sit under, in the entry's options.
ANSWERS = "answers"


def answers_of(entry) -> dict:
    """The stored answers. Options first; data is where a v1 entry kept them."""
    for source in (entry.options, entry.data):
        stored = (source or {}).get(ANSWERS)
        if isinstance(stored, dict):
            return dict(stored)
    return {}
