"""The DSD present -> answer ROUND-TRIP, headless.

    sender files a DSD -> ``present`` (context guard) -> human answers -> ``answer``
        (form gates -> write-back into the markdown -> mint ``DEC-DSD-*`` nodes via the injected writer)
        -> optional ``on_answered`` hook (the host tells the asking agent)

* ``present`` runs the CONTEXT GUARD: a DSD missing What-this-is / Why-it-matters is REFUSED, persisting
  NOTHING and reporting loudly.
* ``answer`` runs the FORM gates (single-select v1 + completeness/escape-hatch), writes the answers back into
  the slots, and mints the nodes via the injected :class:`DecisionWriter`.

The write target is INJECTED: a coordinator built without a :class:`DecisionWriter` cannot quietly write a
live corpus.
"""

from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

from .ids import validate_instance_id as _validate_instance_id
from .model import (
    DecisionAnswer,
    DsdDocument,
    answer_is_complete,
    enforce_single_select,
    label_is_option,
    fold_comment,
    parse_dsd,
    validate_dsd,
)
from .persist import DecisionWriter, DsdNode, mint_dsd_nodes, root_node_id


@dataclass
class PresentedDsd:
    """A DSD that PASSED the context guard and is ready to render+answer."""
    instance_id: str
    dsd_id: str
    doc: DsdDocument
    source_path: str = ""
    #: the DSD record's send-time document entries (name + sha256 ...);
    #: carried onto the answer nodes as ``documents-at-send``.
    documents: List[dict] = field(default_factory=list)
    #: when the DSD was filed (epoch; 0 = unknown), for ``seconds-from-sent-to-answered``.
    sent_epoch: float = 0.0


@dataclass
class PresentResult:
    ok: bool
    message: str
    presented: Optional[PresentedDsd] = None
    n_decisions: int = 0


@dataclass
class CompleteResult:
    ok: bool
    message: str
    root_node_id: str = ""
    written_text: str = ""
    saved_path: str = ""
    mint_target: str = ""
    minted_node_ids: List[str] = field(default_factory=list)
    #: the nodes this call built and handed to the writer (for a caller that must verify what was stored)
    nodes: List[DsdNode] = field(default_factory=list)
    gate_failures: List[str] = field(default_factory=list)


class DsdRoundTrip:
    """Coordinates the headless DSD round-trip: present (context guard) -> answer (form gates, write-back,
    persist). ``decision_writer`` is the injected write seam. Telling the asking agent that an answer arrived
    is the HOST's business (notifying the asking agent is left to it): pass ``on_answered(presented, result)``, called
    once after a successful persist; an exception it raises is reported in the result message and never turns a
    persisted answer into a refusal.
    """

    def __init__(self, decision_writer: DecisionWriter, *, decided_on: Optional[str] = None,
                 on_answered: Optional[Callable[["PresentedDsd", "CompleteResult"], None]] = None,
                 answered_by: Optional[str] = None,
                 answer_fields: Optional[Callable[[], bool]] = None,
                 clock: Callable[[], float] = None) -> None:
        import time as _t

        self._writer = decision_writer
        self._decided_on = decided_on
        self._on_answered = on_answered
        self._answered_by = answered_by
        # a zero-arg flag reader: True = the answer nodes also carry the scalar per-answer fields.
        self._answer_fields = answer_fields
        self._clock = clock or _t.time

    # -- present (the context guard) -----------------------------------------

    def present(self, instance_id: str, markdown: str, *, dsd_id: str,
                source_path: str = "", documents: Optional[List[dict]] = None) -> PresentResult:
        """Parse + context-guard a DSD. A DSD missing required context is REFUSED
        here — nothing downstream runs. The same gate any host tool applies."""
        _validate_instance_id(instance_id)
        doc = parse_dsd(markdown, path=source_path or None)
        verdict = validate_dsd(doc)
        if not verdict.ok:
            return PresentResult(ok=False, message=verdict.message,
                                 n_decisions=verdict.n_decisions)
        return PresentResult(
            ok=True, message=verdict.message, n_decisions=verdict.n_decisions,
            presented=PresentedDsd(instance_id=instance_id, dsd_id=dsd_id, doc=doc,
                                   source_path=source_path,
                                   documents=list(documents or [])))

    # -- answer (gates -> write-back -> persist -> inject) -------------------

    def answer(self, presented: PresentedDsd, answers: Dict[str, DecisionAnswer],
               *, save: bool = False, mark_answered: bool = True,
               submit_evidence: Optional[str] = None,
               answer_fields: Optional[bool] = None,
               recorded_via: str) -> CompleteResult:
        """Complete the round-trip for a presented DSD.

        1. FORM gates: single-select-v1 + escape-hatch over each answered decision,
           AND the pipeline-enforced completeness gate — every answerable (slotted)
           decision must be covered, so an OMITTED decision is refused here, not just
           left out by a client. Any failure REFUSES the whole save (no partial
           persist, no inject, no answered-flip).
        2. WRITE-BACK: render answers into the ``Your call:`` / ``Comments:`` slots
           (atomic save to ``source_path`` when ``save`` and a path exists).
        3. PERSIST: mint the root + per-decision ``DEC-DSD-*`` nodes via the
           injected writer.
        4. HOOK: ``on_answered`` (if given) is called once the answer is persisted.
        """
        doc = presented.doc
        failures = form_failures(doc, answers)

        if failures:
            return CompleteResult(
                ok=False,
                message="REFUSED before save — form gate(s) failed:\n  - "
                        + "\n  - ".join(failures),
                gate_failures=failures)

        # (2) write-back (rendered here, written to disk only after the fidelity check below)
        written = doc.render_answers(answers, mark_answered=mark_answered)
        if save and not presented.source_path:
            return CompleteResult(
                ok=False,
                message="save requested but the presented DSD has no source_path")

        # (3) persist — mint nodes via the injected writer. THIS is the success
        #     criterion: if the answer persisted (nodes minted + durable), the submit
        #     SUCCEEDED. A mint failure raises out of here — a genuine, loud refusal.
        fields_on = False
        if answer_fields is not None:                 # the per-call choice wins over the constructor's default
            fields_on = bool(answer_fields)
        elif self._answer_fields is not None:
            try:
                fields_on = bool(self._answer_fields())
            except Exception:  # noqa: BLE001 - a flag-read fault means OFF: the nodes are today's
                fields_on = False
        nodes: List[DsdNode] = mint_dsd_nodes(
            presented.dsd_id, presented.instance_id, doc.decisions, answers,
            source_path=presented.source_path, decided_on=self._decided_on,
            documents=presented.documents or None,
            **({"submit_evidence": submit_evidence} if submit_evidence else {}),
            recorded_via=recorded_via,
            **({"answer_fields": {"sent_epoch": presented.sent_epoch, "answered_epoch": self._clock()}} if fields_on else {}))
        root_id = root_node_id(presented.dsd_id)
        # (2b/3a) comment-fidelity: BEFORE anything is written, the record's Comments line and each
        #     node's comment must be exactly the shared fold of what was submitted. A difference (a cut at a line break,
        #     at N chars, anywhere) refuses the WHOLE save loudly: nothing minted, the record stays pending.
        fidelity = comment_fidelity_failures(written, nodes, answers, root_id)
        if fidelity:
            return CompleteResult(
                ok=False,
                message="REFUSED before save: the comment would not be stored exactly as typed "
                        "(nothing was written; your answers are kept as a draft):\n  - " + "\n  - ".join(fidelity),
                gate_failures=fidelity)
        saved_path = ""
        if save:
            _atomic_write(presented.source_path, written)
            saved_path = presented.source_path
        mint_target = self._writer.mint(nodes)
        persisted = bool(nodes)

        head = f"Answer saved ({len(nodes)} node(s) minted, root {root_id})"
        result = CompleteResult(
            ok=persisted, message=head, root_node_id=root_id, written_text=written,
            saved_path=saved_path, mint_target=str(mint_target),
            minted_node_ids=[n.node_id for n in nodes], nodes=nodes)
        if self._on_answered is not None:
            try:
                self._on_answered(presented, result)
            except Exception as exc:                   # the answer is persisted; the host's hook failing cannot undo it
                result.message = f"{head}; on_answered hook FAILED: {type(exc).__name__}: {exc}"
        return result

    # -- convenience: present + answer in one call ---------------------------

    def run(self, instance_id: str, markdown: str, answers: Dict[str, DecisionAnswer],
            *, dsd_id: str, recorded_via: str, source_path: str = "", save: bool = False) -> CompleteResult:
        pres = self.present(instance_id, markdown, dsd_id=dsd_id, source_path=source_path)
        if not pres.ok:
            return CompleteResult(ok=False, message=pres.message)
        return self.answer(pres.presented, answers, save=save, recorded_via=recorded_via)


def form_failures(doc: DsdDocument, answers: Dict[str, DecisionAnswer]) -> List[str]:
    """Every reason the form gates refuse ``answers`` for ``doc`` (empty list = acceptable). Pure; touches nothing.
    Callers that run something with side effects first (a gate) must call this BEFORE it.

    * each answered decision exists; at most one selection (single-select v1); a selection is present; the
      escape-hatch label carries a comment; and every selected label is EXACTLY one of that decision's option
      labels (or the escape-hatch label): see :func:`~dsd_engine.model.label_is_option`;
    * the completeness gate: every answerable (slotted) decision is covered."""
    by_id = {d.id: d for d in doc.decisions}
    failures: List[str] = []
    for dec_id, ans in answers.items():
        dec = by_id.get(dec_id)
        if dec is None:
            failures.append(f"answer for unknown decision {dec_id!r}")
            continue
        ok_single, why_single = enforce_single_select(dec, ans)
        if not ok_single:
            failures.append(why_single)
        ok_complete, why_complete = answer_is_complete(ans)
        if not ok_complete:
            failures.append(f"{dec_id}: {why_complete}")
        for label in ans.labels:
            if label and label.strip() and not label_is_option(dec, label):
                shown = label if len(label) <= 60 else label[:57] + "..."
                failures.append(f"{dec_id}: {shown!r} is not one of the options of this decision")
    for dec in doc.decisions:
        if dec.slot_line is None:
            continue                       # read-only decision: cannot be answered
        if dec.id not in answers:
            failures.append(f"{dec.id}: decision not answered — the completeness gate "
                            f"requires every decision to be answered before save")
    return failures


def comment_fidelity_failures(written: str, nodes: List[DsdNode], answers: Dict[str, DecisionAnswer],
                              root_id: str) -> List[str]:
    """comment-fidelity (3): one failure line per answered decision whose written-back
    ``**Comments:**`` line (found by re-parsing ``written`` exactly as every record reader will) or whose answer node's
    ``comment`` property is not EXACTLY ``fold_comment(<submitted comment>)``. Compares whole strings, never a regex
    group, so trailing markdown-ish characters cannot hide a difference. Empty list = faithful."""
    doc = parse_dsd(written)
    lines = doc.lines
    by_id = {d.id: d for d in doc.decisions}
    node_by_id = {n.node_id: n for n in nodes}
    out: List[str] = []
    for dec_id, ans in answers.items():
        want = fold_comment(ans.comment or "")
        labels = [l for l in ans.labels if l and l.strip()]
        if not labels and not want:
            continue                                   # unanswered: nothing written, nothing minted
        node = node_by_id.get(f"{root_id}-{dec_id}")
        got_node = node.properties.get("comment") if node is not None else None
        if got_node != (want or "(none)"):
            out.append(f"{dec_id}: the answer node's comment holds {len(got_node or '')} chars, "
                       f"the submitted comment folds to {len(want)}")
        if not want:
            continue
        dec = by_id.get(dec_id)
        line = lines[dec.comment_line] if dec is not None and dec.comment_line is not None else None
        if line != f"**Comments:** {want}":
            out.append(f"{dec_id}: the record's Comments line holds "
                       f"{'no line' if line is None else str(len(line)) + ' chars'}, "
                       f"the submitted comment folds to {len(want)}")
    return out


def default_answers_from_preselect(doc: DsdDocument) -> Dict[str, DecisionAnswer]:
    """The HEADLESS answer stub (tests / scripted round-trips): EXPLICITLY accept
    each decision's recommendation (recommendation-line -> bold-row -> none). A
    decision with no recommendation is left UNANSWERED (no label), so it is not
    minted — the same shape a human who skipped it would produce.

    (The form pre-selects NOTHING; this stub models a human who chose to agree.)"""
    out: Dict[str, DecisionAnswer] = {}
    for dec in doc.decisions:
        if dec.recommended_id is None:
            continue
        opt = dec.option_by_id(dec.recommended_id)
        if opt is not None:
            out[dec.id] = DecisionAnswer(labels=[opt.label], comment="")
    return out


def _atomic_write(path: str, text: str) -> None:
    """Write-temp-then-rename so a failure leaves the original untouched save-behavior atomic)."""
    path = os.path.abspath(path)
    d = os.path.dirname(path) or "."
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".dsd-", suffix=".tmp", dir=d)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
