# Before you write a test file

- Test first for application and library logic: write a failing test, watch it
  fail, then write the least code that passes. Docs, config, one-off scripts and
  styling are exempt from test first: verify those by running them and say how.
- How to write each test: the `ticket-flow:tdd` skill.
- Unit tests: many, on fake data. Run them after every change.
- Code that writes or deletes files: also test a missing folder and a locked file.
- End-to-end tests: a few, main paths only, in `tests/e2e`. Run them only before
  shipping, because they take minutes; the normal test run leaves them out.
- Dashboards: test that the page opens, the main data shows and the main button
  works, using Playwright. Installing Playwright is the user's call, so ask first.
- Output a person reads (a page, a summary, a message Claude writes): after the live try, show the user
  the output word for word. Let the user judge it.
- Automations: run the whole script on fake data. Test and verify on fake data only,
  never on live systems, one-off scripts included.
- Keep every test as strong as it is: fix the code, never the test. A red suite is reported red, with
  output.
