"""Engine settings: the identity a minted answer corpus carries (corpus id, domain, product name).

A plain value object passed to the writers (no deployment lookup). Neutral defaults; a caller may load them from a JSON file with :func:`load_settings`,
which FAILS CLOSED (:class:`DsdSettingsError`, naming the file) when the file is present but unusable, so a
bad file can never silently mint answers under the wrong ids. An absent file is the neutral default.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass

NEUTRAL_CORPUS_ID = "dsd-answers"
NEUTRAL_DOMAIN = "DSD"
NEUTRAL_PRODUCT = "DSD Engine"
NEUTRAL_ROOT_PREFIX = "SPEC:DSD-ANSWERS-"
NEUTRAL_SCOPE = "Minted DSD-answer nodes. One root per answered DSD + one child per answered decision. Machine-written; do not hand-edit."

_CORPUS_ID_RE = re.compile(r"\A[a-z0-9][a-z0-9._-]{0,63}\Z")
_DOMAIN_RE = re.compile(r"\A[A-Z0-9][A-Z0-9._-]{0,63}\Z")
_PRODUCT_RE = re.compile(r"\A[A-Za-z0-9][A-Za-z0-9 ._-]{0,63}\Z")
_SCOPE_RE = re.compile(r"\A[^\n\r\"]{1,400}\Z")
_ROOT_PREFIX_RE = re.compile(r"\A[A-Z][A-Z0-9]*:[A-Z0-9][A-Z0-9-]{0,62}-\Z")


class DsdSettingsError(RuntimeError):
    """A settings file is PRESENT but unusable, or a value has the wrong shape."""


@dataclass(frozen=True)
class DsdSettings:
    corpus_id: str = NEUTRAL_CORPUS_ID
    domain: str = NEUTRAL_DOMAIN
    product: str = NEUTRAL_PRODUCT
    #: the id prefix of each answer shard's root heading; the shard's own DSD id (upper-cased) follows it.
    #: A host that must stay compatible with an older corpus passes its own (e.g. ``SPEC:XX-ANSWERS-``).
    root_prefix: str = NEUTRAL_ROOT_PREFIX
    #: the ``scope:`` line of the answer-file front matter (one line, no double quote)
    scope: str = NEUTRAL_SCOPE

    def __post_init__(self) -> None:
        for key, rx in (("corpus_id", _CORPUS_ID_RE), ("domain", _DOMAIN_RE), ("product", _PRODUCT_RE), ("root_prefix", _ROOT_PREFIX_RE), ("scope", _SCOPE_RE)):
            v = getattr(self, key)
            if not (isinstance(v, str) and rx.match(v)):
                raise DsdSettingsError(f"field {key!r} must be a string matching {rx.pattern}, got {v!r}")

    @property
    def domain_suffix(self) -> str:
        """The domain suffix a minted node carries: the domain, lower-cased."""
        return self.domain.lower()


DEFAULT_SETTINGS = DsdSettings()


def load_settings(path: str) -> DsdSettings:
    """Settings from a JSON object file (keys ``corpus_id``, ``domain``, ``product``, ``root_prefix``, ``scope``; any may be omitted).
    An ABSENT file gives the neutral defaults; a present-but-unusable one raises :class:`DsdSettingsError`."""
    path = os.path.abspath(os.path.expanduser(path))
    try:
        with open(path, "r", encoding="utf-8") as fh:
            table = json.load(fh)
    except FileNotFoundError:
        return DEFAULT_SETTINGS
    except (OSError, ValueError) as exc:
        raise DsdSettingsError(f"{path}: {type(exc).__name__}: {exc}") from None
    if not isinstance(table, dict):
        raise DsdSettingsError(f"{path}: must hold a JSON object")
    unknown = sorted(set(table) - {"corpus_id", "domain", "product", "root_prefix", "scope"})
    if unknown:
        raise DsdSettingsError(f"{path}: unknown key(s) {unknown}")
    try:
        return DsdSettings(**table)
    except DsdSettingsError as exc:
        raise DsdSettingsError(f"{path}: {exc}") from None
