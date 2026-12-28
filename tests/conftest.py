"""Pytest configuration for the ABasic suite."""

import os
import sys


def pytest_sessionfinish(session, exitstatus):
    config = session.config
    if not hasattr(config, "_abasic_exitstatus"):
        config._abasic_exitstatus = exitstatus


def pytest_unconfigure(config):
    """Hard-exit after a direct pytest run.

    The suite tears down hundreds of wx/GUI managers; on GTK the final
    native cleanup at interpreter exit (WebKit worker teardown in
    particular) can hang after every test has passed and the summary
    has printed. Nothing runs after this hook in a plain pytest run,
    so exiting here is safe; `tools/test_harness.py` (which calls
    pytest.main and prints its own report afterwards) is not affected.
    """
    banner = os.path.basename(sys.argv[0])
    if "pytest" in banner or banner in ("main.py", "__main__.py"):
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(int(getattr(config, "_abasic_exitstatus", 0)))
