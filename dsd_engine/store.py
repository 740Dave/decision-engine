"""The on-disk DSD store: where a filed DSD lives until it is answered.

Layout: ``<root>/<instance_id>/dsd/<dsd_id>.json`` (one JSON record per DSD). ``instance_id`` names the sender.
Ids are minted from a millisecond clock and published with ``os.link`` so two filings can never overwrite each
other, even across sender directories and processes. :class:`~dsd_engine.inbox.DsdInbox` is the read side.

The host-only parts of a session-driven store (a live-session registry, a tool-call error) are two plain
arguments: ``is_registered`` (an optional ``callable(instance_id) -> bool``) and
:class:`StoreError`.
"""

from __future__ import annotations

import contextlib
import glob
import json
import os
import secrets
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from .ids import ensure_contained, validate_instance_id as _validate_instance_id


class StoreError(ValueError):
    """A filing the store refuses, with a message safe to show to the sender."""


@dataclass
class DSDRecord:
    dsd_id: str
    instance_id: str
    path: str
    #: the send-time record of each listed document (sha256/size/mtime or a
    #: named status) + the loud warnings (a missing document still persists).
    documents: List[Dict[str, Any]] = field(default_factory=list)
    document_warnings: List[str] = field(default_factory=list)


class DSDStore:
    """Persists DSD payloads to disk (the seam; rendering is a client's job).

    Layout: ``<root>/<instance_id>/dsd/<dsd_id>.json``. ``root`` is required: a DSD lives
    under the directory of the sender it came from. This is the persistence half of filing a DSD; rendering
    it for the human is a client's job.
    """

    def __init__(
        self,
        root: str,
        clock: Callable[[], float] = time.time,
        is_registered: Optional[Callable[[str], bool]] = None,
        doc_roots: Optional[List[str]] = None,
    ) -> None:
        if not root:
            raise ValueError("DSDStore needs an explicit root")
        self._root = os.path.abspath(os.path.expanduser(root))
        self._clock = clock
        # Optional sender check so persist() can refuse an unknown sender (a host with a session registry passes one).
        self._is_registered = is_registered
        # the allow-listed document roots (None = none: every listed document is recorded as refused).
        self._doc_roots = doc_roots

    @contextlib.contextmanager
    def _mint_lock(self):
        """Exclusive flock on ``<root>/.dsd-mint.lock``: serialises the cross-dir id scan + publish across
        threads and processes (flock is per open file description, so separate opens exclude each other)."""
        import fcntl

        os.makedirs(self._root, exist_ok=True)
        fd = os.open(os.path.join(self._root, ".dsd-mint.lock"), os.O_RDWR | os.O_CREAT, 0o666)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            os.close(fd)             # closing releases the lock

    def persist(self, instance_id: str, dsd: Dict[str, Any], *, extra: Optional[Dict[str, Any]] = None) -> DSDRecord:
        # SECURITY: instance_id here is caller-supplied (an agent passes it when filing).
        # It names an on-disk directory under _root; a traversal-shaped id ("../../x") would
        # otherwise write a DSD record OUTSIDE the root. Reject separators/traversal/null here.
        _validate_instance_id(instance_id)
        # And it must name a REAL registered session, not an arbitrary/typo'd id
        # that would create a junk directory. When a registry is wired, refuse an
        # unregistered id.
        if self._is_registered is not None and not self._is_registered(instance_id):
            raise StoreError(f"no registered sender: {instance_id!r}")
        ts = self._clock()
        # a markdown decision that parses to ZERO options
        # is REFUSED here too (the direct path), persist is the ONE enforcement point (every filing path calls it).
        _md = dsd.get("markdown") if isinstance(dsd, dict) else None
        if isinstance(_md, str) and _md.strip():
            from .model import parse_dsd, zero_options_message

            _zmsg = zero_options_message(parse_dsd(_md))
            if _zmsg:
                raise StoreError(_zmsg)
        dsd_dir = os.path.join(self._root, instance_id, "dsd")
        # SECURITY: a SAFE-shaped id can still
        # escape _root if a symlink was pre-planted at <root>/<instance_id>;
        # makedirs(exist_ok=True) would follow it. Resolve-and-contain the target
        # dir BEFORE creating it, so a planted symlink is refused, not followed.
        ensure_contained(self._root, dsd_dir)
        os.makedirs(dsd_dir, exist_ok=True)
        ms = int(ts * 1000)
        # record each listed document's sha256/size/mtime AT SEND. A missing
        # document warns loudly (returned to the sender + kept in the record) but the DSD
        # still persists. Additive: a DSD with no **Documents:** line gets no new key, so
        # its record is byte-identical to before. Never lets a documents hiccup lose a DSD.
        doc_entries: List[Dict[str, Any]] = []
        doc_warnings: List[str] = []
        md = dsd.get("markdown") if isinstance(dsd, dict) else None
        if isinstance(md, str) and md.strip():
            try:
                from .documents import describe_for_persist

                doc_entries, doc_warnings = describe_for_persist(md, self._doc_roots)
            except Exception as exc:  # noqa: BLE001
                doc_warnings = [f"DOCUMENTS NOT RECORDED: {type(exc).__name__}: {exc}"]
        # the id is minted from a millisecond clock, so two persists in
        # one ms used to share an id and the second os.replace() silently destroyed the first. Now the record
        # is written + fsynced to a unique temp file and PUBLISHED with os.link(), which fails (never
        # replaces) when the target exists; on a collision the ms value is bumped until a free id is found,
        # so the id stays ``dsd-<hex>`` for every reader. Other instances' dirs are checked too (readers
        # look an id up across every instance dir): the scan-then-link step runs under an flock on
        # <root>/.dsd-mint.lock (every writer, every process and thread, takes it), so an id is unique across
        # dirs too. Per-dir exclusivity (os.link) stays as the second belt. Only the scan + link are locked.
        while True:
            dsd_id = f"dsd-{ms:x}"
            path = os.path.join(dsd_dir, f"{dsd_id}.json")
            record = {
                "dsd_id": dsd_id,
                "instance_id": instance_id,
                "created_epoch": ts,
                "status": "pending-human-review",
                "dsd": dsd,
            }
            if extra:     # additive record keys (for example `replaces`, set by a tool outside this engine); None = the record is exactly as before
                record.update(extra)
            if doc_entries:
                record["documents"] = doc_entries
            if doc_warnings:
                record["document_warnings"] = doc_warnings
            payload = (json.dumps(record, indent=2) + "\n").encode("utf-8")
            tmp = os.path.join(dsd_dir, f".{dsd_id}.{os.getpid()}.{secrets.token_hex(6)}.tmp")
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666)
            try:
                with os.fdopen(fd, "wb") as fh:
                    fh.write(payload)
                    fh.flush()
                    os.fsync(fh.fileno())
                try:
                    with self._mint_lock():
                        if any(os.path.lexists(os.path.join(d, f"{dsd_id}.json"))
                               for d in glob.glob(os.path.join(self._root, "*", "dsd")) if d != dsd_dir):
                            raise FileExistsError(dsd_id)   # taken in another instance dir
                        os.link(tmp, path)      # exclusive publish: raises FileExistsError, never overwrites
                except FileExistsError:
                    ms += 1
                    continue
            finally:
                try:
                    os.unlink(tmp)
                except FileNotFoundError:
                    pass
            break
        try:
            dfd = os.open(dsd_dir, os.O_RDONLY)
            try:
                os.fsync(dfd)
            finally:
                os.close(dfd)
        except OSError:  # directory fsync is best-effort
            pass
        return DSDRecord(dsd_id=dsd_id, instance_id=instance_id, path=path,
                         documents=doc_entries, document_warnings=doc_warnings)
