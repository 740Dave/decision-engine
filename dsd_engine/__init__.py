"""dsd_engine: a decision-support-document (DSD) engine.

An agent files a DSD (decisions, options, a recommendation); a person answers it; the answer is recorded as
plain-text ``.lts`` files that are readable and diffable with no engine installed. lts-engine (``factlattice``)
is an OPTIONAL dependency: it adds a typed answer writer and queries over the files.

The contract every client calls is :class:`dsd_engine.api.DsdEngine` (create, list, read, answer).
"""

from .api import API_VERSION, DsdEngine, DsdRefused
from .model import (
    NEITHER_NONE_LABEL,
    DecisionAnswer,
    DsdDecision,
    DsdDocument,
    DsdOption,
    DsdValidation,
    load_dsd,
    parse_dsd,
    validate_dsd,
    validate_dsd_file,
)
from .model import answer_is_complete, enforce_single_select
from .persist import DsdNode, FakeDecisionWriter, LtsFileDecisionWriter, mint_dsd_nodes, root_node_id
from .settings import DEFAULT_SETTINGS, DsdSettings, DsdSettingsError, load_settings
from .writer import PlainLtsDecisionWriter, TypedLtsDecisionWriter, factlattice_available, make_decision_writer

__version__ = "0.1.0"

__all__ = [
    "API_VERSION", "DsdEngine", "DsdRefused", "NEITHER_NONE_LABEL", "DecisionAnswer", "DsdDecision", "DsdDocument", "DsdOption",
    "DsdValidation", "load_dsd", "parse_dsd", "validate_dsd", "validate_dsd_file", "DsdNode", "mint_dsd_nodes",
    "root_node_id", "DEFAULT_SETTINGS", "DsdSettings", "DsdSettingsError", "load_settings", "PlainLtsDecisionWriter",
    "TypedLtsDecisionWriter", "factlattice_available", "make_decision_writer", "__version__",
]
