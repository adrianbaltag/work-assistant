# Test examples (Python, pytest)

<!-- Own examples, written 2026-12-04. Same ideas as tests.md and mocking.md in mattpocock/skills (MIT). -->

## Test what the caller sees

```python
# GOOD: checks the result a caller cares about
def test_critical_alarm_opens_a_ticket():
    tickets = FakeTicketStore()
    handle_alarm({"site": "SITE-12", "severity": "critical"}, tickets)
    assert tickets.open_count("SITE-12") == 1


# BAD: checks how the code does it. Breaks if the inside is rearranged.
def test_handle_alarm_calls_build_payload(mocker):
    spy = mocker.patch("alarms.build_payload")
    handle_alarm({"site": "SITE-12", "severity": "critical"}, FakeTicketStore())
    spy.assert_called_once()
```

## Read it back through the code, not around it

```python
# BAD: goes around the code and looks in the database
def test_save_ticket_writes_a_row(db):
    save_ticket(db, site="SITE-12")
    assert db.execute("SELECT * FROM tickets WHERE site = 'SITE-12'").fetchone()


# GOOD: uses the code's own way to read
def test_saved_ticket_can_be_found(db):
    ticket_id = save_ticket(db, site="SITE-12")
    assert find_ticket(db, ticket_id).site == "SITE-12"
```

## The expected value comes from outside the code

```python
# BAD: works the answer out the same way the code does. It can never fail.
def test_total_outage_minutes():
    outages = [30, 45]
    assert total_outage_minutes(outages) == sum(outages)


# GOOD: a number worked out by hand
def test_total_outage_minutes():
    assert total_outage_minutes([30, 45]) == 75
```

## What to fake

Fake only the outside world:

- Other systems: the alarm API, Jira, the mail server
- The database (a small test database is better than a fake, when there is one)
- The clock and random numbers
- Files, sometimes (pytest's `tmp_path` is usually enough)

Never fake your own functions or classes. Never reach a live system from a test.

## Make the outside world easy to fake

Pass the outside thing in. Do not create it inside the function.

```python
# EASY to test: the caller hands in the client
def close_ticket(ticket_id, jira):
    return jira.close(ticket_id)


# HARD to test: the function builds its own client
def close_ticket(ticket_id):
    jira = JiraClient(os.environ["JIRA_TOKEN"])
    return jira.close(ticket_id)
```

Give each outside action its own small function. One catch-all function needs `if` logic inside
the fake.

```python
# GOOD: each one is faked by itself and returns one shape
class AlarmApi:
    def get_alarm(self, alarm_id): ...
    def list_open_alarms(self, site): ...


# BAD: the fake has to guess what each call wants
class AlarmApi:
    def call(self, path, **options): ...
```

A fake is a small class with the same methods:

```python
class FakeJira:
    def __init__(self):
        self.closed = []

    def close(self, ticket_id):
        self.closed.append(ticket_id)
        return "closed"


def test_close_ticket_reports_closed():
    assert close_ticket("DEMO-101", FakeJira()) == "closed"
```
