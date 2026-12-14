# Tracing a bad value back to its source

Read this when the error shows up deep in a call chain, or a value is already wrong when it arrives.
The error appears in one place, but the mistake was made earlier. Fix it where it was made.

## Steps

1. **Name the symptom.** Which value is wrong, and where did you see it?
2. **Find the line that used it.** That line is where the error showed, not the cause.
3. **Ask "who called this, and with what?"** Go one caller up. Is the value already wrong there?
4. **Repeat** until you reach the first place where the value is still right going in and wrong
   coming out. That is the source.
5. **Fix at the source.** Then go back to step 5 of `SKILL.md`.

## Example

```python
# Symptom: the report is saved into the wrong folder.
def save_report(rows, folder):        # folder is "" here: wrong on arrival, not the cause
    path = Path(folder) / "report.csv"

def build_report(config):             # one caller up: config["out_dir"] is already ""
    save_report(rows, config["out_dir"])

def load_config(path):                # the source: a missing key was replaced with ""
    return {"out_dir": raw.get("out_dir", "")}
```

The fix belongs in `load_config` (fail with a clear message when `out_dir` is missing), not in `save_report`.

## When you cannot see the callers

Add one tagged debug log at the spot, with the value and the call stack:

```python
import traceback
log.debug("[DEBUG-a4f2] folder=%r\n%s", folder, "".join(traceback.format_stack()))
```

Run the failing command once, read where the value came from, then remove the log.

## After the fix

If bad input caused the bug, add one check where the data first comes in, with a plain error
message. More checks further down only when I ask.
