"""A pytest plugin for `glue.py --check`: the project's tests run on the glued file, not on script/src.

glue.py starts pytest with `-p glue_shim` and two settings:
    GLUE_FILE     the glued file (script/standalone/<folder>.py)
    GLUE_MODULES  the src module names, comma between (main,report,sums,job_kit)

Before pytest collects a test, this loads the glued file once and puts it in sys.modules under every src module
name. So a test's `from report import summary` or `import main` gets the glued code, and a monkeypatch on
`report.x` changes the one shared file. Without GLUE_FILE it does nothing.
"""
import importlib.util
import os
import sys
from pathlib import Path


def load_glued(path, names):
    """Loads the glued file as one module and registers it under each name. Returns the module."""
    path = Path(path)
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    for name in [path.stem] + names:
        sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


if os.environ.get("GLUE_FILE"):
    load_glued(os.environ["GLUE_FILE"], [n for n in os.environ.get("GLUE_MODULES", "").split(",") if n])
