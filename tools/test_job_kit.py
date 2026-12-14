"""Tests for job_kit.py. They never touch the network: the mail server is a fake."""
import pytest

from job_kit import SETTINGS, JobKit


class FakeServer:
    """Stands in for smtplib.SMTP. It remembers what it was asked to do."""
    sent = []
    fail_login = False

    def __init__(self, host, port, timeout=None):
        self.host, self.port = host, port

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def starttls(self):
        pass

    def login(self, user, password):
        if FakeServer.fail_login:
            raise OSError("login refused")

    def send_message(self, message):
        FakeServer.sent.append(message)


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    FakeServer.sent = []
    FakeServer.fail_login = False
    for name in SETTINGS + ("ALERT_SMTP_PORT",):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def mail_settings(monkeypatch):
    monkeypatch.setenv("ALERT_SMTP_HOST", "mail.example.test")
    monkeypatch.setenv("ALERT_SMTP_USER", "me@example.test")
    monkeypatch.setenv("ALERT_SMTP_PASSWORD", "made-up-password")
    monkeypatch.setenv("ALERT_EMAIL_TO", "me@example.test")


def make_kit(tmp_path, **more):
    return JobKit("demo_job", log_dir=tmp_path / "logs", smtp_class=FakeServer, **more)


def log_text(kit):
    for handler in kit.log.handlers:
        handler.flush()
    return kit.log_file.read_text(encoding="utf-8")


def test_a_good_run_logs_start_and_end_and_sends_no_email(tmp_path, mail_settings):
    kit = make_kit(tmp_path, email_on_error=True)

    kit.run(lambda: kit.log.info("working"))

    text = log_text(kit)
    assert "START demo_job" in text and "working" in text and "END demo_job" in text
    assert FakeServer.sent == []


def test_a_crash_is_logged_emailed_and_exits_with_1(tmp_path, mail_settings):
    kit = make_kit(tmp_path, email_on_error=True)

    def main():
        raise ValueError("bad row 7")

    with pytest.raises(SystemExit) as stop:
        kit.run(main)

    assert stop.value.code == 1
    assert "FAILED demo_job" in log_text(kit) and "bad row 7" in log_text(kit)
    assert len(FakeServer.sent) == 1
    message = FakeServer.sent[0]
    assert message["Subject"] == "[ERROR] demo_job failed"
    assert message["To"] == "me@example.test"
    assert "bad row 7" in message.get_content()


def test_a_crash_sends_no_email_when_email_is_off(tmp_path, mail_settings):
    kit = make_kit(tmp_path)                          # email_on_error is False by default

    with pytest.raises(SystemExit):
        kit.run(lambda: 1 / 0)

    assert FakeServer.sent == []
    assert "ZeroDivisionError" in log_text(kit)


def test_missing_settings_are_named_and_nothing_is_sent(tmp_path, monkeypatch):
    monkeypatch.setenv("ALERT_SMTP_HOST", "mail.example.test")
    kit = make_kit(tmp_path, email_on_error=True)

    assert kit.send_email("subject", "body") is False

    assert FakeServer.sent == []
    assert "ALERT_SMTP_PASSWORD" in log_text(kit) and "ALERT_EMAIL_TO" in log_text(kit)


def test_a_mail_problem_never_hides_the_real_error(tmp_path, mail_settings):
    FakeServer.fail_login = True
    kit = make_kit(tmp_path, email_on_error=True)

    with pytest.raises(SystemExit) as stop:
        kit.run(lambda: 1 / 0)

    assert stop.value.code == 1
    text = log_text(kit)
    assert "ZeroDivisionError" in text and "Email not sent: OSError" in text


def test_the_password_is_never_written_to_the_log(tmp_path, mail_settings):
    FakeServer.fail_login = True
    kit = make_kit(tmp_path, email_on_error=True)

    kit.send_email("subject", "body")

    assert "made-up-password" not in log_text(kit)


def test_making_the_kit_twice_does_not_double_the_log_lines(tmp_path):
    make_kit(tmp_path)
    kit = make_kit(tmp_path)

    kit.log.info("only once")

    assert log_text(kit).count("only once") == 1
