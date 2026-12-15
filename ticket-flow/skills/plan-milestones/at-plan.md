# Before you write PLAN.md

Write `PLAN.md` in the project folder. One section per milestone, about one line for each test
or function. Keep it short: say each thing once, the reason in a few words.

A step names one of these: a test and what it checks, with exact values from
`requirements.md`; a function with its name, inputs, output and file; or a command and the
output that means it passed.

A step that decides nothing ("handle edge cases", "add tests", "TBD") is a gap. Fix it, or
turn it into a question. A hook refuses a `PLAN.md` that still has a `TBD` in it.

Do not write the code here. If `PLAN.md` is longer than the code it describes, you wrote the
code: cut it back to names and tests.
