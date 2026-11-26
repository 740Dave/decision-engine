"""Two clients of the engine API with the SAME four methods, so the contract tests can run against both.

A second client (a host application with its own interface) proves it honours the contract by providing an object with
``create(instance_id, markdown)``, ``list(status=None)``, ``read(dsd_id)`` and ``answer(dsd_id, answers)`` that
raise :class:`dsd_engine.api.DsdRefused` on a refusal, and adding it to ``CLIENT_FACTORIES`` below (or by
passing its factory to the contract tests through the ``client`` fixture in ``conftest.py``).
"""

import json
import os
import subprocess
import sys

from dsd_engine.api import DsdEngine, DsdRefused

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class InProcessClient:
    """Calls :class:`~dsd_engine.api.DsdEngine` directly."""

    name = "in-process"
    channel = "library"             # the entry point this client goes through; it names the recorded-via value

    def __init__(self, root):
        self.root = str(root)
        self._eng = DsdEngine(self.root)

    def create(self, instance_id, markdown):
        return self._eng.create(instance_id, markdown)

    def list(self, status=None):
        return self._eng.list(status)

    def read(self, dsd_id):
        return self._eng.read(dsd_id)

    def answer(self, dsd_id, answers, **opts):
        return self._eng.answer(dsd_id, answers, **opts)


class CliClient:
    """Drives ``python -m dsd_engine`` as a subprocess; a non-zero exit 1 becomes :class:`DsdRefused`."""

    name = "cli"
    channel = "cli"

    def __init__(self, root, env=None):
        self.root = str(root)
        self._env = dict(os.environ, **(env or {}))
        if not os.environ.get("DSD_TEST_USE_INSTALLED"):          # set to run the CLI from the INSTALLED package, not the source tree
            self._env["PYTHONPATH"] = REPO + os.pathsep + self._env.get("PYTHONPATH", "")
        os.makedirs(self.root, exist_ok=True)
        self._n = 0

    def _run(self, *args):
        p = subprocess.run([sys.executable, "-m", "dsd_engine", *args, "--json"], capture_output=True, text=True,
                           env=self._env, cwd=self.root)
        # exit 1 is a refusal ONLY when the CLI said so; any other exit-1 (an uncaught traceback) is a failure,
        # never a refusal (a crash must not pass a "must be refused" test).
        if p.returncode == 1 and p.stderr.startswith("refused: "):
            raise DsdRefused(p.stderr.strip()[len("refused: "):])
        assert p.returncode == 0, f"cli rc={p.returncode}: {p.stderr}"
        return json.loads(p.stdout)

    def _tmp(self, name, text):
        self._n += 1
        path = os.path.join(self.root, f".client-{self._n}-{name}")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return path

    def create(self, instance_id, markdown):
        f = self._tmp("dsd.md", markdown)
        return self._run("create", "--root", self.root, "--from-id", instance_id, f)

    def list(self, status=None):
        extra = ["--status", status] if status else []
        return self._run("list", "--root", self.root, *extra)

    def read(self, dsd_id):
        return self._run("show", "--root", self.root, dsd_id)

    def answer(self, dsd_id, answers, answer_fields=None, submit_evidence=None):
        f = self._tmp("answers.json", json.dumps(answers))
        extra = []
        if answer_fields is not None:
            extra.append("--answer-fields" if answer_fields else "--no-answer-fields")
        if submit_evidence is not None:
            extra += ["--submit-evidence", submit_evidence]
        return self._run("answer", "--root", self.root, dsd_id, f, *extra)


CLIENT_FACTORIES = {"in-process": InProcessClient, "cli": CliClient}
