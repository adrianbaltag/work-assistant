"""The glue script: a ticket's script/src (main.py + its modules, job_kit.py among them) becomes ONE file.

    python glue.py "<ticket folder>"            writes script/standalone/<folder name>.py
    python glue.py "<ticket folder>" --check    glues, then runs script/tests twice: on src, then on the glued file

The glued file is what goes to the server: one file, nothing to install beside it. Nobody edits it by hand:
change src, then glue again. Its name is the ticket folder's name, lower case, "-" made "_" (DEMO-7 -> demo_7.py).

How the file is made:
- a header line, then every `from __future__` import, then the Python and third-party imports, each once;
- then each module of script/src, the ones it imports from first, main.py last;
- `from <local module> import ...` lines are dropped (all modules now share one file);
- only main.py's `if __name__ == "__main__":` block is kept.
Test files (test_*.py, conftest.py) in script/src are never glued.

Refused, with one plain line and nothing written: `import <local module>` or a relative import, the same top-level
name in two modules, an import cycle, no main.py, a local import that is not at the top of its module, a renamed
local import (`as`), a name the other module does not have, a local module named like a Python module.

--check: the glued run loads the glued file through glue_shim.py (a pytest plugin, next to this file), under every
src module name, so `from report import x` and monkeypatches in the tests reach the glued code. Prints both counts.
Exit 0 = glued (and, with --check, both runs green with the same count). Exit 1 = refused or red; the reason is logged, on stderr.
"""
import argparse
import ast
import logging
import os
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

log = logging.getLogger("glue")

HERE = Path(__file__).resolve().parent
HEADER = "# Made by glue.py from script/src on {day}. Do not edit by hand: change src, then glue again."
NOTHING = "Nothing was written."
TEST_MINUTES = 10                     # one test run longer than this is stopped


class GlueError(Exception):
    """A plain-English reason the glue stopped. Nothing was written."""


# ---------- reading script/src ----------

def is_test_file(path):
    return path.name.startswith("test_") or path.name == "conftest.py"


def src_modules(folder):
    """{module name: path} of script/src, test files left out. A missing folder is a GlueError."""
    folder = Path(folder)
    if not folder.is_dir():
        raise GlueError(f"There is no folder {folder}. Give the ticket folder's whole path, in quotes. {NOTHING}")
    src = folder / "script" / "src"
    if not src.is_dir():
        raise GlueError(f"{folder.name} has no script/src folder. Glue works only on a ticket with its code in "
                        f"script/src (main.py and its modules). {NOTHING}")
    for inner in sorted(src.iterdir()):
        if inner.is_dir() and inner.name != "__pycache__" and any(inner.rglob("*.py")):
            raise GlueError(f"script/src/{inner.name} is a folder of modules. Glue takes only the .py files at "
                            f"the top of script/src: move its modules up into script/src, then glue again. "
                            f"{NOTHING}")
    modules = {path.stem: path for path in sorted(src.glob("*.py")) if not is_test_file(path)}
    if "main.py" not in {path.name for path in modules.values()}:
        raise GlueError(f"script/src in {folder.name} has no main.py. Put the script's start in "
                        f"script/src/main.py, then glue again. {NOTHING}")
    for name in modules:
        if name in sys.stdlib_module_names:
            raise GlueError(f"script/src/{name}.py has the name of a Python module ({name}). "
                            f"Please rename it, then glue again. {NOTHING}")
    return modules


def is_run_block(node):
    """True for `if __name__ == "__main__":` (either way round)."""
    if not isinstance(node, ast.If) or not isinstance(node.test, ast.Compare) or len(node.test.ops) != 1:
        return False
    sides = [node.test.left, node.test.comparators[0]]
    names = [side.id for side in sides if isinstance(side, ast.Name)]
    texts = [side.value for side in sides if isinstance(side, ast.Constant)]
    return isinstance(node.test.ops[0], ast.Eq) and names == ["__name__"] and texts == ["__main__"]


def bound_names(node):
    """The names a top-level statement puts in its module (not the ones inside functions or classes)."""
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        yield node.name
        return
    if isinstance(node, (ast.Lambda, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
        return
    if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
        yield node.id
    if isinstance(node, (ast.Import, ast.ImportFrom)):
        for alias in node.names:
            yield alias.asname or alias.name.split(".")[0]
    for child in ast.iter_child_nodes(node):
        yield from bound_names(child)


def import_meaning(node, alias):
    """What an import binds, so two modules importing the same thing do not count as a clash."""
    if isinstance(node, ast.Import):
        return ("module", alias.name if alias.asname else alias.name.split(".")[0])
    return ("from", node.module, alias.name)


class Module:
    """One src module, read: what is hoisted, what is cut, what it defines, what it takes from other modules."""

    def __init__(self, name, path, local_names):
        self.name, self.file = name, path.name
        self.lines = path.read_text(encoding="utf-8").splitlines()
        try:
            tree = ast.parse("\n".join(self.lines), filename=self.file)
        except SyntaxError as err:
            raise GlueError(f"script/src/{self.file} does not run: line {err.lineno}: {err.msg}. "
                            f"Fix it, then glue again. {NOTHING}") from err
        self.hoisted = []        # (node, alias) of Python and third-party imports
        self.takes = {}          # local module -> names this module takes from it
        self.defines = {}        # name -> meaning ("def", module) or an import meaning
        self.cut = set()         # line numbers (1-based) left out of the glued file
        kept_lines = set()
        self.refuse_nested_local_imports(tree, local_names)
        for node in tree.body:
            first = min([node.lineno] + [d.lineno for d in getattr(node, "decorator_list", [])])
            span = set(range(first, node.end_lineno + 1))
            if isinstance(node, ast.Import):
                self.read_import(node, local_names)
            elif isinstance(node, ast.ImportFrom):
                self.read_from_import(node, local_names)
            elif is_run_block(node) and name != "main":
                pass
            else:
                kept_lines |= span
                for bound in bound_names(node):
                    self.defines.setdefault(bound, ("def", name))
                continue
            self.cut |= span
        if self.cut & kept_lines:
            raise GlueError(f"script/src/{self.file}: put each import on its own line (no `;`), "
                            f"then glue again. {NOTHING}")
        self.kept_spans = kept_lines

    def refuse_nested_local_imports(self, tree, local_names):
        top = set(map(id, tree.body))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.level:
                raise GlueError(f"script/src/{self.file} line {node.lineno} has a relative import. "
                                f"Write from {node.module or '<module>'} import <name>, then glue again. "
                                f"{NOTHING}")
            if id(node) in top or not isinstance(node, (ast.Import, ast.ImportFrom)):
                continue
            names = [node.module] if isinstance(node, ast.ImportFrom) else [a.name for a in node.names]
            if any(n in local_names for n in names):
                raise GlueError(f"script/src/{self.file} line {node.lineno} imports a src module inside a block. "
                                f"Move that import to the top of {self.file}, then glue again. {NOTHING}")

    def read_import(self, node, local_names):
        for alias in node.names:
            if alias.name.split(".")[0] in local_names:
                raise GlueError(f"script/src/{self.file} line {node.lineno}: import {alias.name} cannot be glued. "
                                f"Write from {alias.name} import <name> instead, then glue again. {NOTHING}")
            self.hoisted.append((node, alias))
            self.defines.setdefault(alias.asname or alias.name.split(".")[0], import_meaning(node, alias))

    def read_from_import(self, node, local_names):
        if node.module not in local_names:
            for alias in node.names:
                self.hoisted.append((node, alias))
                if node.module != "__future__":
                    self.defines.setdefault(alias.asname or alias.name, import_meaning(node, alias))
            return
        for alias in node.names:
            if alias.asname:
                raise GlueError(f"script/src/{self.file} line {node.lineno}: `from {node.module} import "
                                f"{alias.name} as {alias.asname}` cannot be glued (all modules share one file). "
                                f"Use the name {alias.name} itself, then glue again. {NOTHING}")
            self.takes.setdefault(node.module, []).append(alias.name)

    def body(self):
        """The module's own lines, cuts left out, runs of blank lines between statements made at most 2."""
        out, blanks = [], 0
        for number, line in enumerate(self.lines, start=1):
            if number in self.cut:
                continue
            between = number not in self.kept_spans
            if between and not line.strip():
                blanks += 1
                if blanks > 2 or not out:
                    continue
            else:
                blanks = 0
            out.append(line)
        while out and not out[-1].strip():
            out.pop()
        return out


# ---------- checks across modules ----------

def check_names(modules):
    """Each top-level name means one thing in the glued file, and every `from m import x` finds x in m."""
    meanings, owners = {}, {}
    for module in modules.values():
        for name, meaning in module.defines.items():
            meanings.setdefault(name, set()).add(meaning)
            owners.setdefault(name, set()).add(module.file)
    for name in sorted(meanings):
        if len(meanings[name]) > 1 and len(owners[name]) > 1:
            files = " and ".join(sorted(owners[name]))
            raise GlueError(f"The name {name} is at the top of {files}: in one glued file they would clash. "
                            f"Rename one of them, then glue again. {NOTHING}")
    for module in modules.values():
        for other, names in module.takes.items():
            for name in names:
                if name != "*" and modules[other].defines.get(name) is None:
                    raise GlueError(f"{module.file} takes {name} from {other}.py, but {other}.py has no {name}. "
                                    f"Fix the import, then glue again. {NOTHING}")


def glue_order(modules):
    """Module names, each after the modules it takes from, main last. A cycle is a GlueError."""
    for module in modules.values():
        if "main" in module.takes:
            raise GlueError(f"{module.file} imports from main.py. main.py must come last: move what it needs "
                            f"into another module, then glue again. {NOTHING}")
    order, done = [], set()
    waiting = sorted(name for name in modules if name != "main")
    while waiting:
        ready = [name for name in waiting if set(modules[name].takes) <= done]
        if not ready:
            raise GlueError(f"These modules import from each other in a cycle: {', '.join(waiting)}. "
                            f"Move the shared part into one module, then glue again. {NOTHING}")
        order += ready
        done |= set(ready)
        waiting = [name for name in waiting if name not in done]
    return order + ["main"]


def import_lines(modules, order):
    """The hoisted imports: __future__ first, then Python's own, then third-party; each once, first seen first."""
    groups = {"future": {}, "python": {}, "other": {}}
    for name in order:
        for node, alias in modules[name].hoisted:
            if isinstance(node, ast.Import):
                top = alias.name.split(".")[0]
                group = groups["python" if top in sys.stdlib_module_names else "other"]
                line = f"import {alias.name}" + (f" as {alias.asname}" if alias.asname else "")
                group.setdefault(line, None)
                continue
            top = node.module.split(".")[0]
            kind = "future" if node.module == "__future__" else (
                "python" if top in sys.stdlib_module_names else "other")
            names = groups[kind].setdefault(f"from {node.module} import", {})
            names.setdefault(alias.name + (f" as {alias.asname}" if alias.asname else ""), None)
    lines = []
    for kind in ("future", "python", "other"):
        part = [key if value is None else f"{key} {', '.join(value)}" for key, value in groups[kind].items()]
        if part:
            lines += part + [""]
    return lines


# ---------- writing ----------

def out_path(folder):
    folder = Path(folder).resolve()
    return folder / "script" / "standalone" / (folder.name.lower().replace("-", "_") + ".py")


def glue_text(folder, today):
    paths = src_modules(folder)
    modules = {name: Module(name, path, set(paths)) for name, path in paths.items()}
    check_names(modules)
    order = glue_order(modules)
    lines = [HEADER.format(day=today.isoformat()), ""] + import_lines(modules, order)
    for name in order:
        lines += ["", f"# ---- from {modules[name].file} ----"] + modules[name].body() + [""]
    text = "\n".join(lines).rstrip() + "\n"
    target = out_path(folder)
    try:
        compile(text, target.name, "exec")
    except SyntaxError as err:
        raise GlueError(f"The glued file would not run (line {err.lineno}: {err.msg}). "
                        f"Please report this to whoever keeps glue.py. {NOTHING}") from err
    return text


def write_glued(folder, today=None):
    """Writes script/standalone/<folder>.py and returns its path. Refused or locked = GlueError, nothing changed."""
    text = glue_text(folder, today or date.today())
    target = out_path(folder)
    spare = target.with_name(target.name + ".new")
    made_folder = not target.parent.exists()
    try:
        target.parent.mkdir(exist_ok=True)
        spare.write_text(text, encoding="utf-8", newline="\n")
        os.replace(spare, target)
    except OSError as err:
        spare.unlink(missing_ok=True)
        if made_folder and target.parent.is_dir() and not any(target.parent.iterdir()):
            target.parent.rmdir()
        raise GlueError(f"Could not write {target.name} ({err.strerror or err}). Close it in any program that "
                        f"has it open, then glue again. Nothing was changed.") from err
    return target


# ---------- the same tests on the glued file ----------

def tests_to_run(folder):
    script = Path(folder) / "script"
    targets = [path for path in sorted((script / "src").glob("test_*.py"))]
    if (script / "tests").is_dir():
        targets.insert(0, script / "tests")
    return [str(path.relative_to(script)) for path in targets]


def summary_line(output):
    """'9 passed' or '8 passed, 1 failed' from pytest's last line; '' when no count is there."""
    found = {kind: re.search(rf"(\d+) {kind}", output) for kind in ("passed", "failed", "error", "errors")}
    parts = [f"{found[kind].group(1)} {kind}" for kind in ("passed", "failed", "error", "errors") if found[kind]]
    return ", ".join(parts)


def run_tests(folder, glued=None, run=subprocess.run):
    """Runs script/tests with this Python. glued = a glued file: the shim loads it under every src module name."""
    script = Path(folder) / "script"
    env = dict(os.environ)
    paths = [str(script / "src")]
    if glued is not None:
        paths.insert(0, str(HERE))
        env["GLUE_FILE"] = str(Path(glued).resolve())
        env["GLUE_MODULES"] = ",".join(src_modules(folder))
    env["PYTHONPATH"] = os.pathsep.join(paths + [env["PYTHONPATH"]] if env.get("PYTHONPATH") else paths)
    command = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"]
    if glued is not None:
        command += ["-p", "glue_shim"]
    done = run(command + tests_to_run(folder), cwd=script, env=env, capture_output=True, text=True,
               timeout=TEST_MINUTES * 60)
    return done.returncode, done.stdout + done.stderr


def missing_module(output, folder):
    """The module a test run could not import (pytest, or a package the script uses), not one of src's. Or None."""
    for found in re.finditer(r"No module named '?([\w.]+)'?", output):
        name = found.group(1).split(".")[0]
        if name not in src_modules(folder):
            return name
    return None


def red(message):
    """A red check: the reason, logged (stderr when run from the command line). Returns the exit code 1."""
    sys.stdout.flush()                # the counts and failures above it come first, also through a pipe
    log.error("%s", message)
    return 1


def check(folder, glued, run=subprocess.run):
    """Both runs, both counts on stdout. Returns 0 when both are green with the same count, else 1."""
    if not tests_to_run(folder):
        return red("No tests: script/tests is missing. Add the project's tests there, then check again.")
    results = {}
    for label, file in (("src", None), ("glued", glued)):
        try:
            code, output = run_tests(folder, file, run)
        except subprocess.TimeoutExpired:
            return red(f"The {label} test run took more than {TEST_MINUTES} minutes and was stopped. A test may "
                       f"wait for input or for a real server: give it a fake, then check again.")
        missing = missing_module(output, folder)
        if missing:
            return red(f"This Python ({sys.executable}) has no {missing}. Run glue.py with the Python that runs "
                       f"the ticket's tests (its .venv), or install {missing} in this one, then check again.")
        results[label] = (code, summary_line(output))
        sys.stdout.write(f"{label}: {results[label][1] or 'no count'}\n")
        if code not in (0, 5):
            sys.stdout.write(output)
    if any(code == 5 for code, _ in results.values()):
        return red("No tests were found in script/tests. Add the project's tests there, then check again.")
    if results["src"][0] != 0:
        return red("The tests fail on src itself (see above): fix src first, then glue and check again.")
    if results["glued"][0] != 0:
        return red("The glued file fails tests that src passes. Look at the failures above, fix src, "
                   "then glue and check again.")
    if results["src"][1] != results["glued"][1]:
        return red("The two runs found a different number of tests. Glue again, then check again.")
    return 0


def main(argv, today=None, run=subprocess.run):
    to_screen = logging.StreamHandler(sys.stderr)        # a refusal is one plain line on stderr
    to_screen.setFormatter(logging.Formatter("%(message)s"))
    log.addHandler(to_screen)
    was, log.propagate = log.propagate, False
    try:
        return glue_command(argv, today, run)
    finally:
        log.removeHandler(to_screen)
        log.propagate = was


def glue_command(argv, today, run):
    parser = argparse.ArgumentParser(prog="glue.py", description="Glue script/src into one file.")
    parser.add_argument("folder", help="the ticket folder, its whole path in quotes")
    parser.add_argument("--check", action="store_true", help="also run the tests on src and on the glued file")
    args = parser.parse_args(argv)
    folder = Path(args.folder).resolve()          # "." from inside the ticket folder still gives its name
    try:
        target = write_glued(folder, today=today)
    except GlueError as err:
        log.error("%s", err)
        return 1
    sys.stdout.write(f"Glued: {target}\n")
    if args.check:
        return check(folder, target, run)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
