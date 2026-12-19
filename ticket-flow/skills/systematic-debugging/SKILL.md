---
name: systematic-debugging
description: Step-by-step way to find and fix a bug. Use for any bug, failing test, error, crash, wrong output or slow code, before proposing a fix, and when an earlier fix did not work.
---
<!-- Best of both, 2026-12-14. Backbone: github.com/mattpocock/skills (skills/engineering/diagnosing-bugs, commit dc4eb4d), MIT: see LICENSE-mattpocock-skills.txt at the plugin's top. -->
<!-- Kept from obra/superpowers (MIT, (c) 2025 Jesse Vincent, LICENSE-superpowers.txt): stop after 3 failed fixes, compare with working code, trace a bad value back to its source. -->
<!-- Ours: plain English, Python examples, no bash helper script, never touches live systems. Left out on purpose: the "excuses" table and capitals. A step Claude keeps skipping gets a test or a script check. -->
<!-- Taken from his, 2026-12-12 (setup rethink, row 5): debugger before logs, tighten the loop, fuzz and old-vs-new loops, the cause in the commit message. -->

# Systematic debugging

Do the steps in order. Each step ends with a line that says what "done" looks like. No fix before step 5.

Not in a ticket folder run by the ticket-flow plugin: `build-milestone`'s `BUGS.md` runs there.

## Always

- Hide every secret before showing a command, output or log: write `<REDACTED>`.
- Never touch live systems to reproduce or test a bug. Use fake data, a saved copy of the input,
  or ask me.
- Read the whole error message and stack trace first. Read the project's `GLOSSARY.md` if it has one.

## 1. Build one command that fails on this bug

Find a single command that goes red on this bug and will go green once it is fixed. Try in this order:

1. A failing test (unit first, then a wider one).
2. The script run on a small fake input, compared with the right output.
3. A saved copy of the real input (file, payload, log) replayed through the code. Redact it first.
4. A tiny script that calls only the broken function.
5. Wrong output only sometimes: a fuzz loop. Run the code on 1,000 random inputs and catch the
   ones that come out wrong.
6. Two versions or two settings disagree: run the same input through the
   old version and the new version (or both settings) and compare the outputs.
7. For a page: a Playwright check, if Playwright is installed. Installing it is my call.
8. For "it broke recently": check the last commits and `git diff`, or `git bisect run` with the command.
9. Nothing else works: give me numbered steps to do by hand and tell me what to paste back.

**Tighten the loop.** Once you have a command, make it tight:

- Faster: skip setup that does not matter, run only the one test.
- Sharper: check the exact symptom I reported, not "it did not crash".
- Steady: same result every run. Fix the clock, seed random numbers, use `tmp_path`, no network.

A 30-second flaky command is barely better than none; a 2-second steady one finds the bug. A bug
that shows only sometimes: loop the command until it fails often enough to work with.

Cannot build one after a real try: stop. Tell me what you tried and what you need from me.

Done when: you ran the command, showed me the command and its redacted output, and it failed with
the same symptom I reported.

## 2. Shrink it

Remove inputs, steps and settings one at a time. Re-run after each cut. Keep a cut only if the
command still fails.

Done when: removing any one remaining piece makes the command pass.

## 3. List the possible causes

- Look for the same thing working somewhere else in the project. List every difference between the
  working code and the broken code, even small ones.
- The error is deep in a call chain, or a bad value arrives from somewhere else: read `tracing.md`.
- Write 3 to 5 possible causes, most likely first. Each one says what it predicts:
  "If X is the cause, then changing Y makes the bug go away."
- Show me the list before testing. I may know which one it is. If I don't answer, start with the first.
- Don't know something: say "I don't understand X". Don't guess.

Done when: I have seen a ranked list and every cause on it has a prediction.

## 4. Test one cause at a time

- Change one thing, run the command, undo it if it was only a probe.
- Debugger first: one `breakpoint()` (or the REPL) beats ten logs.
- Add a debug log only where it tells two causes apart. Start every debug log with the same tag,
  for example `[DEBUG-a4f2]`, so they are easy to find and remove.
- Slow code: measure first (a timer or a profiler). Logs don't find slowness.
- A cause is ruled out: say so and move to the next one. Don't stack a second change on the first.

Done when: one cause is confirmed by its prediction coming true.

## 5. Fix it

1. Turn the shrunk case into a test that fails. Watch it fail. (My test-first rule.)
2. Fix the cause, not the place where the error showed up. One change. No extra clean-up on the way.
3. Watch the test pass. Run the full test suite.
4. Re-run the command from step 1 on the original, un-shrunk case.

The fix did not work: undo it, go back to step 3 with what you learned, and count the try.

**After 3 failed fixes: stop.** Don't try a fourth. Tell me the three tries and what each one
showed. The design may be the problem, and that is my decision.

No good place for a test: say so. That is a finding about the code, not a reason to skip.

Done when: the new test passes, the suite is green, and the step 1 command is green on the original case.

## 6. Clean up

- Remove every tagged debug log. Search for the tag to prove none is left.
- Delete throwaway scripts made in step 1, or tell me where they are.
- When the fix is committed, the commit message names the cause, so the next person who debugs
  this code learns it.
- Tell me in two or three plain lines: the cause, the fix, and the test that now guards it.

Done when: the search for the tag finds nothing and I have the summary.

## If no cause is found

Some bugs come from outside the code (network, timing, another system). Say what you checked and
ruled out, add clear error handling and a log line at that spot, and tell me it is not solved.
