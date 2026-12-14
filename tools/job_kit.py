"""job_kit.py - logging and "email me on error" for any Python script.

Copy this one file into a project. It uses only Python's own library (works on Python 3.10+).

How to use it in a script:

    from job_kit import JobKit

    kit = JobKit("late_orders_report", email_on_error=True)   # True for PROD scripts
    log = kit.log

    def main():
        log.info("started")
        ...                                                   # your work

    if __name__ == "__main__":
        kit.run(main)        # logs start and end; on a crash: logs it, emails you, exits with 1

Email settings come from environment variables, never from a file in the project:

    ALERT_SMTP_HOST      the mail server, for example smtp.gmail.com
    ALERT_SMTP_PORT      optional, 587 by default
    ALERT_SMTP_USER      the login (also used as the sender)
    ALERT_SMTP_PASSWORD  the password or app password
    ALERT_EMAIL_TO       where the error email goes
"""
import logging
import os
import smtplib
import sys
import traceback
from email.message import EmailMessage
from logging.handlers import RotatingFileHandler
from pathlib import Path

LOG_FORMAT = "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"
SETTINGS = ("ALERT_SMTP_HOST", "ALERT_SMTP_USER", "ALERT_SMTP_PASSWORD", "ALERT_EMAIL_TO")


class JobKit:
    """One object per script. It holds the logger and knows how to email you."""

    def __init__(self, job_name, email_on_error=False, log_dir="logs", smtp_class=smtplib.SMTP):
        # job_name       -> used in the log file name and the email subject
        # email_on_error -> True for PROD scripts, False for practice projects
        # smtp_class     -> only tests change this, to use a fake mail server
        self.job_name = job_name
        self.email_on_error = email_on_error
        self.smtp_class = smtp_class
        self.log_file = Path(log_dir) / f"{job_name}.log"
        self.log = self._make_logger()

    def _make_logger(self):
        """A logger that writes to the screen and to logs/<job_name>.log."""
        self.log_file.parent.mkdir(parents=True, exist_ok=True)
        logger = logging.getLogger(self.job_name)
        logger.setLevel(logging.INFO)
        logger.handlers.clear()                      # no doubled lines if JobKit is made twice
        logger.propagate = False
        # The file is cut at about 1 MB and 5 old copies are kept, so it never fills the disk.
        to_file = RotatingFileHandler(self.log_file, maxBytes=1_000_000, backupCount=5, encoding="utf-8")
        to_screen = logging.StreamHandler()
        for handler in (to_file, to_screen):
            handler.setFormatter(logging.Formatter(LOG_FORMAT))
            logger.addHandler(handler)
        return logger

    def missing_settings(self):
        """The names of the email settings that are not set. An empty list means all are set."""
        return [name for name in SETTINGS if not os.environ.get(name)]

    def send_email(self, subject, body):
        """Send one plain-text email to yourself. Returns True if it was sent, False if not.

        It never raises: a mail problem must not hide the real error of the script.
        """
        missing = self.missing_settings()
        if missing:
            self.log.error("Email not sent. These settings are missing: %s", ", ".join(missing))
            return False
        message = EmailMessage()
        message["Subject"] = subject
        message["From"] = os.environ["ALERT_SMTP_USER"]
        message["To"] = os.environ["ALERT_EMAIL_TO"]
        message.set_content(body)
        try:
            port = int(os.environ.get("ALERT_SMTP_PORT", "587"))
            with self.smtp_class(os.environ["ALERT_SMTP_HOST"], port, timeout=30) as server:
                server.starttls()
                server.login(os.environ["ALERT_SMTP_USER"], os.environ["ALERT_SMTP_PASSWORD"])
                server.send_message(message)
        except Exception as error:  # noqa: BLE001 - any mail problem is logged, never raised
            self.log.error("Email not sent: %s: %s", type(error).__name__, error)
            return False
        self.log.info("Email sent: %s", subject)
        return True

    def run(self, main):
        """Run your main() function. Log the start and the end. On a crash: log, email, exit 1."""
        self.log.info("START %s", self.job_name)
        try:
            main()
        except Exception:  # noqa: BLE001 - this is the one place that catches everything
            details = traceback.format_exc()
            self.log.error("FAILED %s\n%s", self.job_name, details)
            if self.email_on_error:
                self.send_email(
                    f"[ERROR] {self.job_name} failed",
                    f"The script {self.job_name} stopped with an error.\n\n{details}\n"
                    f"Full log: {self.log_file.resolve()}",
                )
            sys.exit(1)
        self.log.info("END %s", self.job_name)
