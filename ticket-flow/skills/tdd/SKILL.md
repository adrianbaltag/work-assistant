---
name: tdd
description: How to write a good test, one at a time, before the code. Use when building or fixing application or library logic test-first, or when the user says "TDD" or "red-green".
---
<!-- Based on github.com/mattpocock/skills (skills/engineering/tdd, commit dc4eb4d), MIT: see LICENSE-mattpocock-skills.txt at the plugin's top. -->
<!-- Ours: Python examples, plain English, the retro lessons. Cut: pointers to codebase-design and code-review. -->
<!-- Taken from his, 2026-12-12 (setup rethink, row 9): mock drift, and his "respect ADRs" as decision records. -->

`rules/code-work.md` says when to test first. This skill says how to make those tests worth keeping.

Not in a ticket folder run by the ticket-flow plugin: `build-milestone` runs test-then-code there.

## Before the first test

1. If the project has a `GLOSSARY.md`, read it. Test names use its words.
   Respect the decision records in `docs/decisions/` that cover the code you touch.
2. Agree the test points with me. A test point is a function, method or command that other code
   calls. The test checks what it does from the outside, never how it works inside.
   - List the test points you plan to use. One line each: what a test there catches, what it misses.
   - Ask me once: "Are these the right test points?" Wait for my yes.
   - No test at a point I have not agreed. We cannot test everything: this puts the effort on the
     main paths and the hard logic.
   - A bug fix with one clear test point: name it and carry on, no question.
   - Test points already listed in a plan I approved: name them and carry on, no question.
     <!-- Retro 2026-12-09: bring-in-repo's approved plan listed the tests; asking again changed nothing. -->
   - Code that writes or deletes files: a missing folder and a locked file are listed test
     points (`rules/code-work.md`).
     <!-- Retro 2026-12-06: the 0.2.6 notepad write skipped the locked-file test; review caught it. -->

## The loop

1. Write one test. Run it. It must fail, and for the reason you expect.
2. Write the least code that makes it pass. No extras for tests that do not exist yet.
3. Run the test files of the code you are changing. Green: go to the next test. The whole suite runs
   once, at the end, before shipping, with the browser tests: a full run every round costs minutes
   and tokens.

One test point, one test, one small piece of code per round. Never write all the tests first: each
test should use what the last round taught you. Checks on the wording of skill or docs files: one
batch is fine, as long as you watch them all fail first.
<!-- Retro 2026-12-05: 9 wording checks for plugin 0.2.3 went in one batch; one at a time added nothing. --> Tidying the code is not part of the loop. It waits
for the review.

## A good test

- Reads like a promise to the caller: `test_closed_ticket_is_not_reopened`.
- Still passes when the inside of the code is rewritten and the behaviour is the same.
- Gets its expected value from somewhere other than the code: a number you worked out by hand, an
  example from the spec.
- Fakes only the outside world: database, alarm API, email, clock, files. Never your own functions.
- A fake does only what the real thing does: it returns, raises or writes nothing the real one
  never would. Otherwise the test passes against behaviour that does not exist (mock drift). Take
  the fake's behaviour from a recorded reply, the real thing's docs or its types.
- A pattern check (regex, secret check, parser) gets tests on both sides: lines it must catch and
  lines it must let through. Fixing it: for each case the fix lets through, add the nearest case it
  must still catch, and the other way round.
  <!-- Retro 2026-12-06: the 0.2.4 password check took 3 review rounds; each fix opened a hole on the other side. -->
- A check that depends on a temporary file existing (a draft, a lock): also test the file left
  behind after Esc or a crash.
  <!-- Retro 2026-12-07: 0.2.8 "quiet while the draft exists" stayed quiet forever; review caught it. -->
- A test for an error message checks the advice in it (what to do), not only that a message
  came. Also make the function callers use fail in a way no single check expects (a folder that
  can't be listed): it must still give a plain message.
  <!-- Retro 2026-12-09: bring-in-repo took 3 rechecks; each repair left another call without a plain error. -->

## Bad tests

| Sign | Fix |
|---|---|
| Breaks when code is rearranged but behaves the same | Test through the function callers use |
| Checks that one of your own functions "was called" | Check the result instead |
| Looks in the database or a file to see what happened | Read it back through the code's own function |
| Works out the expected value the same way the code does | Write the expected value as a plain number or text |

First test in a project, or not sure what to fake: read `examples.md`.
