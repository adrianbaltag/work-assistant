<!-- Adapted from github.com/mattpocock/skills (diagnosing-bugs, MIT) and obra/superpowers (MIT, © 2025 Jesse Vincent): stop after 3 failed fixes.
     The licences: `ticket-flow/LICENSE-mattpocock-skills.txt`, `ticket-flow/LICENSE-superpowers.txt`. -->
<!-- Left out for colleagues: searching old commits, browser checks, profiling, tracing a value through a call chain. -->

# A bug

Part of Step 2 in `SKILL.md`, next to this file. Use it for a bug whose cause is not clear at
once, or a test that fails and you cannot say why. Do the steps in order. No fix before step 5.

1. **One command that fails** on this bug, and will pass once it is fixed. A test first; else
   the script run on small made-up data. Never a live system, not even to see the bug.
   Done when: you ran it and it shows the same wrong thing the engineer saw.
2. **Shrink it.** Cut inputs and steps one at a time, and run it again after each cut. Keep a
   cut only if it still fails.
   Done when: taking away any one piece left makes it pass.
3. **3 to 5 possible causes**, most likely first. Each says what it predicts: "if X is the
   cause, changing Y makes the bug go away." Look for the same thing working elsewhere in the
   code, and list the differences. Show the engineer the list before you test anything: they
   may know which one it is. No answer: start with the first.
   Done when: the engineer has seen the list.
4. **One change at a time.** Change one thing, run the command, undo it if it was only a try.
   A debug log goes only where it tells two causes apart, and every one starts with the same
   tag, such as `[DEBUG-x1]`.
   Done when: one cause's prediction came true.
5. **Fix it.** The shrunk case becomes a failing test (the Step 2 rule: watch it fail first).
   Fix the cause, not the place where the error showed.
   Run this milestone's test files, then the command from step 1 on the first, full case.
   Done when: the new test passes and those test files are green.
6. **Clean up.** Remove every debug log: search for the tag, nothing is left. Tell the engineer
   in two or three lines: the cause, the fix, the test that guards it.

A fix that did not work: undo it, go back to step 3 with what you learned, and count it.
**After 3 failed fixes: stop.** Do not try a fourth. Tell the engineer the three tries and what
each showed. The plan may be wrong: fix it together by "Changing the plan later" in
`ticket-flow:plan-milestones`.
