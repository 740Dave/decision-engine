"""The DSD engine API: the ONE contract every client calls (the command line, or any program that imports it).

Four calls, all returning plain JSON-safe dicts so any client (in-process, CLI, a web handler) sees the same
shapes:

* :meth:`DsdEngine.create` -- file a DSD (markdown) from a sender; the context guard refuses an unusable one.
* :meth:`DsdEngine.list`   -- the stored DSDs, newest first, optionally by status.
* :meth:`DsdEngine.read`   -- one DSD: its decisions and, once answered, the recorded answers.
* :meth:`DsdEngine.answer` -- record the human's answer; mints plain-text ``.lts`` answer files.

A selection is not speech: every answer is ``{"selected": [<option label>, ...], "comment": "<text>"}`` and the
two stay separate fields in every input and output. The form gates (single-select v1) require one selection
per answered decision; the comment is optional, except that the "Neither / None" escape hatch requires one. The
comment is returned exactly as submitted (``comment``) next to the single-line form the answer file stores
(``comment_stored``).

Failures raise :class:`DsdRefused` with a message safe to show a person; nothing is written when it is raised.
"""

from __future__ import annotations

import os
import time
from datetime import date, datetime, timezone, tzinfo
from typing import Union
from typing import Any, Callable, Dict, List, Optional

from . import inbox as _inbox
from .answers_reader import AnswersReadError, read_answers, read_root
from .ids import validate_instance_id
from .model import DecisionAnswer, parse_dsd, validate_dsd
from .model import fold_comment
from .persist import RECORDED_VIA_VALUES, DsdMintRefused, corpus_lock, corpus_lock_path, root_node_id
from .roundtrip import CompleteResult, DsdRoundTrip, form_failures
from .settings import DEFAULT_SETTINGS, DsdSettings
from .store import DSDStore, StoreError
from .writer import make_decision_writer, stored_mismatch

#: the answer-file placeholders the writer uses for "no selection" / "no comment"
_RECOVERED_MESSAGE = "recovered: your earlier answer was already saved"
_COMMENT_ONLY = "(comment only)"
_NO_COMMENT = "(none)"


#: The version of the engine's CONTRACT, as far as ``tests/test_api_version.py`` pins it, and no further: the signatures of the
#: ``DsdEngine`` constructor and of ``create``, ``list``, ``read`` and ``answer`` (parameter names, kinds, optional or not), the
#: ``CHANNELS`` values, the ``recorded-via`` values (``RECORDED_VIA_VALUES``), and the result keys of ``answer()`` and ``read()``.
#: A string, to be bumped (``"1"`` -> ``"2"`` ...) when any of those changes; the test fails until it is. NOT covered, so not promised
#: by this number: the result keys of ``create()`` and ``list()``, the DSD markdown grammar, the answer-file layout, and the command line.
API_VERSION = "1"

#: the entry points an answer can come through; with the gate outcome they name the ``recorded-via`` value
WEB_CHANNEL = "web"
CHANNELS = ("cli", "library", WEB_CHANNEL)
WEB_PRESENCE_CHECK = "web-presence-check"


class DsdRefused(Exception):
    """The engine refused a call; ``message`` says why and nothing was written."""

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


class DsdEngine:
    """A DSD engine rooted at one directory.

    Layout under ``root``: ``<instance_id>/dsd/<dsd_id>.json`` (the filed DSDs); the answer files
    (``<dsd_id>.lts``, one plain-text file per answered DSD) go in ``answers_dir`` (default ``<root>/answers``). ``is_registered`` optionally restricts senders;
    ``doc_roots`` allow-lists directories whose documents may be attached; ``on_answered`` is called once
    after each persisted answer (a host's notification hook); ``prefer_typed`` uses lts-engine's typed writer
    when it is importable (the files are the same plain text either way).

    Time is injectable: ``clock`` returns epoch seconds; ``tz`` is the zone in which the ``decided-in-session``
    calendar date is taken: a ``tzinfo``, an IANA name (``"Europe/Paris"``), or ``"local"`` for the machine's
    own zone (exactly what a host that stamps the local date gets). The default is UTC.

    ``source_path``: the text written as ``source-path`` on the root node. ``None`` (the default) keeps the engine's own
    value, ``<sender>/dsd/<dsd_id>.json``; a host that records no source file passes ``"(in-memory)"``. ``answer()`` takes
    the same argument per call, and the per-call value wins.

    ``channel`` (``"library"`` by default; the CLI uses ``"cli"``) names the entry point. Every answer the engine
    writes carries the root-node property ``recorded-via`` saying how it got in; see :meth:`answer`.
    """

    def __init__(self, root: str, *, settings: Optional[DsdSettings] = None,
                 clock: Callable[[], float] = time.time,
                 is_registered: Optional[Callable[[str], bool]] = None,
                 doc_roots: Optional[List[str]] = None,
                 on_answered: Optional[Callable[..., None]] = None,
                 prefer_typed: bool = False, answer_fields: bool = True,
                 tz: Union[str, tzinfo] = timezone.utc, answers_dir: Optional[str] = None, channel: str = "library",
                 source_path: Optional[str] = None) -> None:
        if not root:
            raise ValueError("DsdEngine needs a root directory")
        self.root = os.path.abspath(os.path.expanduser(root))
        self.settings = settings or DEFAULT_SETTINGS
        self._clock = clock
        self._store = DSDStore(self.root, clock=clock, is_registered=is_registered, doc_roots=doc_roots)
        self._inbox = _inbox.DsdInbox(self.root)
        self._on_answered = on_answered
        self._prefer_typed = prefer_typed
        self._answer_fields = answer_fields
        if channel not in CHANNELS:
            raise ValueError(f"channel must be one of {CHANNELS} (the entry point an answer is recorded through), got {channel!r}")
        self.channel = channel
        if source_path is not None and not isinstance(source_path, str):
            raise ValueError("source_path must be a string or None")
        _encodable(source_path)
        self._source_path = source_path
        self._tz = _resolve_tz(tz)
        self._answers_dir = os.path.abspath(os.path.expanduser(answers_dir)) if answers_dir else os.path.join(self.root, "answers")

    # -- where things live -----------------------------------------------------

    @property
    def answers_dir(self) -> str:
        """Where the plain-text answer files live (default ``<root>/answers``; pass ``answers_dir=`` to use an
        existing answers directory in place, wherever it is)."""
        return self._answers_dir

    def _writer(self):
        return make_decision_writer(os.path.join(self.answers_dir, self.settings.corpus_id + ".lts"),
                                    prefer_typed=self._prefer_typed, settings=self.settings)

    # -- create ----------------------------------------------------------------

    def create(self, instance_id: str, markdown: str) -> Dict[str, Any]:
        """File ``markdown`` as a DSD from ``instance_id``. Returns ``{dsd_id, instance_id, path, status,
        n_decisions, documents, document_warnings}``."""
        try:
            validate_instance_id(instance_id)
        except ValueError as exc:
            raise DsdRefused(str(exc)) from None
        if not isinstance(markdown, str) or not markdown.strip():
            raise DsdRefused("a DSD needs markdown text")
        verdict = validate_dsd(parse_dsd(markdown))
        if not verdict.ok:
            raise DsdRefused(verdict.message)
        try:
            rec = self._store.persist(instance_id, {"markdown": markdown})
        except (StoreError, ValueError) as exc:
            raise DsdRefused(str(exc)) from None
        return {"dsd_id": rec.dsd_id, "instance_id": rec.instance_id, "path": rec.path,
                "status": _inbox.STATUS_PENDING, "n_decisions": verdict.n_decisions,
                "documents": rec.documents, "document_warnings": rec.document_warnings}

    # -- list ------------------------------------------------------------------

    def list(self, status: Optional[str] = None) -> List[Dict[str, Any]]:
        """Stored DSDs, newest first. ``status``: ``pending`` | ``answered`` | any stored status string."""
        rows = []
        for r in self._inbox.list_records():
            if status == "pending":
                if r.answered or r.status != _inbox.STATUS_PENDING:
                    continue
            elif status is not None and r.status != status:
                continue
            rows.append({"dsd_id": r.dsd_id, "instance_id": r.instance_id, "status": r.status,
                         "created_epoch": r.created_epoch, "answered_epoch": r.answered_epoch,
                         "root_node_id": r.root_node_id})
        return rows

    # -- read ------------------------------------------------------------------

    def read(self, dsd_id: str) -> Dict[str, Any]:
        """One DSD: ``{dsd_id, instance_id, status, created_epoch, answered_epoch, root_node_id, markdown,
        recorded_via (None until answered, and None for an answer recorded before the field existed), decisions: [{id, question, theme, options, recommended, ...}], answers: {<dec id>: {selected,
        comment, comment_stored}}}``. ``answers`` is empty until the DSD is answered."""
        rec = self._inbox.read_direct(dsd_id)
        if rec is None:
            raise DsdRefused(f"no DSD {dsd_id!r}")
        doc = parse_dsd(rec.markdown)
        decisions = []
        for d in doc.decisions:
            rec_opt = d.option_by_id(d.recommended_id) if d.recommended_id is not None else None
            decisions.append({
                "id": d.id, "question": d.question, "theme": d.theme,
                "options": [o.label for o in d.options],
                "recommended": rec_opt.label if rec_opt is not None else None,
                "answerable": d.slot_line is not None})
        out = {"dsd_id": rec.dsd_id, "instance_id": rec.instance_id, "status": rec.status,
               "created_epoch": rec.created_epoch, "answered_epoch": rec.answered_epoch,
               "root_node_id": rec.root_node_id, "markdown": rec.markdown,
               "decisions": decisions, "answers": {}, "recorded_via": None}
        if rec.answered:
            out["answers"] = self._answers_of(rec)
            try:
                root = read_root(self.answers_dir, rec.dsd_id)
            except AnswersReadError as exc:
                raise DsdRefused(f"the answer file for {rec.dsd_id} cannot be read: {exc}") from None
            # the stored value as it is, or None when the file has none (recorded before the field existed): never a
            # proven path. :func:`~dsd_engine.persist.describe_recorded_via` gives the human-readable label.
            out["recorded_via"] = (root or {}).get("recorded-via")
        return out

    def _answers_of(self, rec) -> Dict[str, Dict[str, Any]]:
        exact = rec.raw.get("answer_comments") if isinstance(rec.raw.get("answer_comments"), dict) else {}
        try:
            nodes = read_answers(self.answers_dir, rec.dsd_id)["nodes"]
        except AnswersReadError as exc:
            raise DsdRefused(f"the answer file for {rec.dsd_id} cannot be read: {exc}") from None
        out: Dict[str, Dict[str, Any]] = {}
        for n in nodes:
            p = n["props"]
            dec_id = p.get("decision-ref") or n["node_id"].rsplit("-", 1)[-1]
            chosen = p.get("chosen", "")
            stored = p.get("comment", "")
            stored = "" if stored == _NO_COMMENT else stored
            out[dec_id] = {"selected": [] if chosen == _COMMENT_ONLY or not chosen else [chosen],
                           "comment": exact.get(dec_id, stored), "comment_stored": stored}
        return out

    # -- answer ----------------------------------------------------------------

    def answer(self, dsd_id: str, answers: Dict[str, Dict[str, Any]], *,
               answered_by: Optional[str] = None, answer_fields: Optional[bool] = None,
               submit_evidence: Optional[str] = None, answer_gate: Optional[Callable[[Dict[str, Any]], bool]] = None,
               recorded_via: Optional[str] = None, source_path: Optional[str] = None) -> Dict[str, Any]:
        """Record the answer to a pending DSD. ``answers``: ``{<decision id>: {"selected": [label], "comment":
        str}}`` (``selected`` may also be a bare string). Returns ``{ok, dsd_id, root_node_id, recorded_via,
        minted, answer_file, message}``; raises :class:`DsdRefused` (nothing written) when the form is refused, the
        DSD is unknown or no longer pending, a gate refuses, or another answer got there first.

        FIRST ANSWER WINS. The check that the DSD is still pending, the write of the answer file and the flip of the
        record all happen under one per-DSD lock, and the file is read back before this call returns ``ok``: ``ok``
        always means THIS caller's answer is the stored one. A later caller (a second client, an agent racing a human)
        is refused with "already answered", never told ``ok``.

        Order: everything about the form is validated first (types, encodability, every selected label EXACTLY one of
        the decision's option labels or the escape-hatch label, single-select, completeness); then the optional
        ``answer_gate``; then the lock and the write. A refusal at any step writes nothing (no directory, no lock
        file, no answer file).

        ``answered_by``: REFUSED when given ("answered_by is not recorded yet"): the answer format has no place for it in this version,
        and a value that is accepted and dropped silently would mislead. The parameter stays so the signature is unchanged.

        ``answer_fields``: whether this answer's nodes also carry the scalar per-answer properties (``ANSWER_FIELD_KEYS``: option positions, timing); the caller
        decides each time, and ``None`` means the constructor's default. ``submit_evidence``: when given, written
        on the root node as ``submit-evidence`` as supplied, except that square brackets are removed (a ``[ID]``
        in a value can mint an edge in the graph) and line breaks are folded to spaces (one property per line);
        the engine neither builds nor judges it.

        ``answer_gate``: an optional callable, a neutral seam for a host's own check. It is called ONCE, after the
        form is validated and before anything is written, with ``{dsd_id, instance_id, channel, decisions}``, and must
        return exactly ``True`` to let the answer through; ``False``, any other value, or an exception refuses the
        answer. The engine builds no gate and has no setting that requires one.

        Every answer is written with the root-node property ``recorded-via``: ``<channel>-gated`` when a gate was
        supplied and passed, ``<channel>-ungated`` when none was supplied (channels ``library`` and ``cli``). An engine
        built with ``channel="web"`` records ``web-presence-check`` and only when a gate passes (``recorded_via`` may
        be passed, and then must be exactly that, on such an engine). On any other channel ``recorded_via`` is refused.
        An answer whose path cannot be named is refused."""
        if answered_by is not None:
            raise DsdRefused("answered_by is not recorded yet: leave it out (nothing was written)")
        rec = self._inbox.read_direct(dsd_id)
        if rec is None:
            raise DsdRefused(f"no DSD {dsd_id!r}")
        if rec.status != _inbox.STATUS_PENDING:
            raise DsdRefused(f"{dsd_id} is {rec.status}, not pending: it cannot be answered again")
        # -- 1. the form, entirely, before anything with a side effect ----------------------------------------
        parsed = _to_answers(answers)
        _encodable(answered_by, submit_evidence, source_path)
        if source_path is not None and not isinstance(source_path, str):
            raise DsdRefused("source_path must be a string")
        if recorded_via is not None:
            if self.channel != WEB_CHANNEL:
                raise DsdRefused(f"recorded_via is refused on a {self.channel!r} engine: {WEB_PRESENCE_CHECK!r} is only "
                                 f"recorded by an engine built with channel={WEB_CHANNEL!r} and a gate that passes")
            if recorded_via != WEB_PRESENCE_CHECK:
                raise DsdRefused(f"recorded_via may only be {WEB_PRESENCE_CHECK!r}, got {recorded_via!r}")
        if self.channel == WEB_CHANNEL and answer_gate is None:
            raise DsdRefused(f"the {WEB_CHANNEL!r} channel can only record an answer through an answer_gate that passes")
        presented_doc = parse_dsd(rec.markdown)
        failures = form_failures(presented_doc, parsed)
        if failures:
            raise DsdRefused("REFUSED before save, form gate(s) failed:\n  - " + "\n  - ".join(failures))
        # -- 2. the gate (a host's own check), still before any write ------------------------------------------
        gated = False
        if answer_gate is not None:
            ctx = {"dsd_id": rec.dsd_id, "instance_id": rec.instance_id, "channel": self.channel,
                   "decisions": {k: {"selected": list(v.labels), "comment": v.comment} for k, v in parsed.items()}}
            try:
                verdict = answer_gate(ctx)
            except Exception as exc:                      # a gate that fails to run is a gate that refused
                raise DsdRefused(f"the answer gate could not decide ({type(exc).__name__}: {exc}); nothing was written") from None
            if verdict is not True:
                raise DsdRefused("the answer gate refused this answer; nothing was written")
            gated = True
        via = WEB_PRESENCE_CHECK if self.channel == WEB_CHANNEL else f"{self.channel}-{'gated' if gated else 'ungated'}"
        if via not in RECORDED_VIA_VALUES:                # cannot happen through the checks above; the engine still refuses it
            raise DsdRefused(f"cannot name how this answer is being recorded ({via!r}); nothing was written")
        # -- 3. one lock around: still pending? -> write -> read back -> flip ------------------------------------
        lock_path = os.path.join(self.root, "answer-" + rec.dsd_id)
        with corpus_lock(lock_path):
            rec = self._inbox.read_direct(dsd_id)
            if rec is None:
                raise DsdRefused(f"no DSD {dsd_id!r}")
            if rec.status != _inbox.STATUS_PENDING:
                raise DsdRefused(f"{dsd_id} was already answered (status {rec.status}) by an earlier caller: "
                                 f"the first answer stands and yours was not recorded")
            now = float(self._clock())
            decided_on = decided_date(now, self._tz)
            rt = DsdRoundTrip(self._writer(), decided_on=decided_on, answered_by=answered_by, clock=lambda: now,
                              answer_fields=(lambda: True) if self._answer_fields else None, on_answered=None)
            pres = rt.present(rec.instance_id, rec.markdown, dsd_id=rec.dsd_id,
                              source_path=(source_path if source_path is not None else self._source_path
                                           if self._source_path is not None else f"{rec.instance_id}/dsd/{rec.dsd_id}.json"),
                              documents=rec.raw.get("documents") if isinstance(rec.raw.get("documents"), list) else None)
            if not pres.ok:
                raise DsdRefused(pres.message)
            pres.presented.sent_epoch = rec.created_epoch
            answer_comments = {k: v.comment for k, v in parsed.items() if (v.comment or "").strip()}
            # -- an answer file already holds an answer but the record is still pending (a crash between the write and
            #    the flip, or a writer outside the engine): RECONCILE, never write a second one.
            try:
                stored_root = read_root(self.answers_dir, rec.dsd_id)
                stored_nodes = read_answers(self.answers_dir, rec.dsd_id)["nodes"] if stored_root is not None else []
            except AnswersReadError as exc:
                raise DsdRefused(f"the answer file for {rec.dsd_id} cannot be read: {exc}") from None
            if stored_root is not None:
                if not _same_answer(stored_nodes, parsed):
                    raise DsdRefused(f"{rec.dsd_id} already has an answer stored, and it is not the one you sent: the first "
                                     f"answer stands and yours was not recorded")
                root_id = root_node_id(rec.dsd_id)
                self._inbox.mark_answered(
                    rec.dsd_id, root_id, answer_summary=f"{len(stored_nodes)} decision(s) answered", answered_epoch=now,
                    written_markdown=pres.presented.doc.render_answers(parsed, mark_answered=True),
                    answer_comments=answer_comments)
                res = CompleteResult(ok=True, message=_RECOVERED_MESSAGE, root_node_id=root_id,
                                     mint_target=self._writer().shard_path(rec.dsd_id),
                                     minted_node_ids=[root_id] + [n["node_id"] for n in stored_nodes])
                out = {"ok": True, "recovered": True, "dsd_id": rec.dsd_id, "root_node_id": root_id,
                       "recorded_via": stored_root.get("recorded-via"), "minted": [], "answer_file": res.mint_target,
                       "message": _RECOVERED_MESSAGE}
                self._release(lock_path, rec.dsd_id)
            else:
                try:
                    res = rt.answer(pres.presented, parsed, submit_evidence=submit_evidence, answer_fields=answer_fields,
                                    recorded_via=via)
                except DsdMintRefused as exc:
                    raise DsdRefused(str(exc)) from None
                if not res.ok:
                    raise DsdRefused(res.message)
                why = stored_mismatch(res.mint_target, res.nodes)
                if why:                                   # the file does not hold THIS caller's answer: do not say ok
                    raise DsdRefused(f"another answer for {rec.dsd_id} is already stored and yours was not recorded ({why})")
                summary = f"{len(res.minted_node_ids) - 1} decision(s) answered"
                self._inbox.mark_answered(
                    rec.dsd_id, res.root_node_id, answer_summary=summary, answered_epoch=now,
                    written_markdown=res.written_text, answer_comments=answer_comments)
                out = {"ok": True, "recovered": False, "dsd_id": rec.dsd_id, "root_node_id": res.root_node_id,
                       "recorded_via": via, "minted": res.minted_node_ids, "answer_file": res.mint_target,
                       "message": res.message}
                self._release(lock_path, rec.dsd_id)
        if self._on_answered is not None:
            try:
                self._on_answered(pres.presented, res)
            except Exception as exc:                      # the answer is stored; a host hook failing cannot undo it
                out["message"] = f"{out['message']}; on_answered hook FAILED: {type(exc).__name__}: {exc}"
        return out

    def _release(self, lock_path: str, dsd_id: str) -> None:
        """Called under the lock after a successful answer: the DSD is answered, so every later caller is refused at the
        pending check and its lock file has no further use. Remove it, and sweep other answer-lock files that are stale
        (left by a refused or failed answer): one whose DSD is answered or gone and that nobody holds. Best effort."""
        import fcntl

        def drop(path: str) -> None:
            try:
                os.unlink(path)
            except OSError:
                pass

        drop(corpus_lock_path(lock_path))
        try:
            names = os.listdir(self.root)
        except OSError:
            return
        for name in names:
            if not (name.startswith(".answer-") and name.endswith(".lock")):
                continue
            other_id = name[len(".answer-"):-len(".lock")]
            if other_id == dsd_id:
                continue
            path = os.path.join(self.root, name)
            try:
                fd = os.open(path, os.O_RDWR)
            except OSError:
                continue
            try:
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except OSError:
                    continue                              # somebody holds it: not stale
                other = self._inbox.read_direct(other_id)
                if other is None or other.status != _inbox.STATUS_PENDING:
                    drop(path)
            finally:
                os.close(fd)


def _same_answer(stored_nodes: List[Dict[str, Any]], parsed: Dict[str, DecisionAnswer]) -> bool:
    """True when the stored decision nodes hold exactly the CONTENT of this caller's answer: the same decisions, the same
    selections and the same comments (compared in their stored single-line form). Times, the path it was recorded by and
    the other per-answer scalar properties are not part of the content."""
    stored = {n["props"].get("decision-ref", ""): (n["props"].get("chosen", ""), n["props"].get("comment", "")) for n in stored_nodes}
    mine = {}
    for dec_id, ans in parsed.items():
        labels = [l for l in ans.labels if l and l.strip()]
        comment = fold_comment(ans.comment or "")
        if not labels and not comment:
            continue
        mine[dec_id] = (", ".join(labels) if labels else "(comment only)", comment or "(none)")
    return stored == mine


def _resolve_tz(tz: Union[str, tzinfo]):
    if tz == "local" or isinstance(tz, tzinfo):
        return tz
    if isinstance(tz, str):
        from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

        try:
            return ZoneInfo(tz)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError(f"unknown time zone {tz!r} (use a tzinfo, an IANA name, or 'local')") from None
    raise ValueError(f"tz must be a tzinfo, an IANA name or 'local', got {tz!r}")


def decided_date(epoch: float, tz) -> str:
    """The calendar date (``YYYY-MM-DD``) of ``epoch`` in ``tz``; ``"local"`` = the machine's zone, as
    ``date.fromtimestamp`` gives it (DST of that instant included)."""
    if tz == "local":
        return date.fromtimestamp(epoch).isoformat()
    return datetime.fromtimestamp(epoch, tz).date().isoformat()


def _encodable(*texts: Optional[str]) -> None:
    """Refuse text that cannot be written as UTF-8 (a lone surrogate, say) BEFORE any file is touched."""
    for t in texts:
        if isinstance(t, str):
            try:
                t.encode("utf-8")
            except UnicodeEncodeError:
                raise DsdRefused("the answer contains text that cannot be encoded as UTF-8 (a lone surrogate?); nothing was written") from None


def _to_answers(answers: Any) -> Dict[str, DecisionAnswer]:
    """Validate the client's answer dict and turn it into model answers. Selection and comment stay separate."""
    if not isinstance(answers, dict) or not answers:
        raise DsdRefused("answers must be a non-empty object: {decision id: {selected, comment}}")
    out: Dict[str, DecisionAnswer] = {}
    for dec_id, a in answers.items():
        if not isinstance(a, dict):
            raise DsdRefused(f"{dec_id}: an answer must be an object with 'selected' and/or 'comment'")
        extra = sorted(set(a) - {"selected", "comment"})
        if extra:
            raise DsdRefused(f"{dec_id}: unknown answer field(s) {extra} (only 'selected' and 'comment')")
        sel = a.get("selected", [])
        if isinstance(sel, str):
            sel = [sel] if sel.strip() else []
        if not isinstance(sel, list) or not all(isinstance(x, str) for x in sel):
            raise DsdRefused(f"{dec_id}: 'selected' must be a list of option labels")
        com = a.get("comment", "")
        if com is None:
            com = ""
        if not isinstance(com, str):
            raise DsdRefused(f"{dec_id}: 'comment' must be a string")
        _encodable(str(dec_id), com, *sel)
        out[str(dec_id)] = DecisionAnswer(labels=[x for x in sel if x.strip()], comment=com)
    return out


__all__ = ["API_VERSION", "DsdEngine", "DsdRefused", "decided_date"]
