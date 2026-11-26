import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
# A SOURCE run (the default) tests the checkout: put its root on the path. An INSTALLED run
# (DSD_TEST_USE_INSTALLED=1) must not: it tests the package in site-packages, and pytest_sessionstart below refuses to
# run if the import resolves anywhere else.
if not os.environ.get("DSD_TEST_USE_INSTALLED"):
    sys.path.insert(0, os.path.dirname(HERE))

from clients import CLIENT_FACTORIES  # noqa: E402

FIXTURES = os.path.join(HERE, "fixtures")


@pytest.fixture
def sample_md():
    with open(os.path.join(FIXTURES, "sample_dsd.md"), encoding="utf-8") as fh:
        return fh.read()


@pytest.fixture(params=sorted(CLIENT_FACTORIES))
def client(request, tmp_path):
    """Every contract test runs once per client. Add a client by registering it in tests/clients.py."""
    return CLIENT_FACTORIES[request.param](tmp_path / "store")


def factlattice_or_loud_skip():
    """Import lts-engine's parser or skip LOUDLY: a skip here means lint / no-property-loss was NOT checked."""
    try:
        import factlattice  # noqa: F401
        import factlattice_engine  # noqa: F401
        import factlattice_engine.authoring  # noqa: F401
        import factlattice_engine.lint.__main__  # noqa: F401
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"LOUD SKIP: factlattice is not importable ({type(exc).__name__}); "
                    "the lint / no-property-loss checks did NOT run")


def pytest_sessionstart(session):
    """When asked to test the INSTALLED package, refuse to run if the import resolves to the source tree."""
    if os.environ.get("DSD_TEST_USE_INSTALLED"):
        import dsd_engine

        if "site-packages" not in os.path.abspath(dsd_engine.__file__):
            raise pytest.UsageError(f"DSD_TEST_USE_INSTALLED is set but dsd_engine was imported from {dsd_engine.__file__}")
