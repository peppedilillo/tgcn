"""Progress stays readable in terminals and append-only logs."""

import asyncio
from io import StringIO
import logging
import re

from pydantic import BaseModel
from pydantic import ValidationError

from gcn_circular_parser import circulars
from gcn_circular_parser import llm
from gcn_circular_tools import _progress
from gcn_circular_tools import run


class Terminal(StringIO):
    def isatty(self):
        return True


def test_redirected_progress_is_periodic_plain_text(monkeypatch):
    """Frequent completions do not flood logs or include terminal controls."""
    stream = StringIO()
    clock = [0.0]
    monkeypatch.setattr(_progress.sys, "stderr", stream)
    monkeypatch.setattr(_progress.time, "monotonic", lambda: clock[0])
    with _progress.configure_logging():
        progress = _progress.Progress(10, label="Running")
        progress.update(successes=0, failures=0, active=2, saved=0, force=True)
        clock[0] = 10
        progress.update(successes=1, failures=0, active=2, saved=0)
        assert len(stream.getvalue().splitlines()) == 1
        clock[0] = 30
        progress.update(successes=2, failures=1, active=2, saved=1)
        progress.close()

    lines = stream.getvalue().splitlines()
    assert len(lines) == 2
    assert "Progress 3/10" in lines[1]
    assert "ok=2 failed=1 skipped=0 active=2 saved=1" in lines[1]
    assert "ETA=00:01:10" in lines[1]
    assert re.match(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} INFO", lines[1])
    assert "\r" not in stream.getvalue()
    assert "\x1b" not in stream.getvalue()


def test_terminal_worker_warning_has_its_own_line(monkeypatch):
    """Worker logs are printed separately and the live bar is redrawn."""
    stream = Terminal()
    monkeypatch.setattr(_progress.sys, "stderr", stream)
    with _progress.configure_logging():
        progress = _progress.Progress(2, label="Running")
        progress.update(successes=0, failures=0, active=1, saved=0, force=True)
        asyncio.run(asyncio.to_thread(circulars.logger.warning, "Circular 42: skipped a table"))
        progress.close()

    output = stream.getvalue()
    warning = next(line for line in re.split(r"[\r\n]", output) if "WARNING" in line)
    assert re.match(r"\d{4}-\d{2}-\d{2} .* WARNING Circular 42: skipped a table$", warning)
    assert "Running" in output.split(warning)[1]


def test_logging_is_restored_after_command(monkeypatch):
    """Repeated CLI calls do not leave handlers or change library logging."""
    stream = StringIO()
    monkeypatch.setattr(_progress.sys, "stderr", stream)
    log = logging.getLogger("gcn_circular_parser")
    previous = (log.handlers[:], log.level, log.propagate)
    for _ in range(2):
        with _progress.configure_logging():
            circulars.logger.warning("one warning")
        assert (log.handlers, log.level, log.propagate) == previous
    assert stream.getvalue().count("one warning") == 2


def test_resumed_progress_counts_skipped_jobs(monkeypatch):
    """Resumed jobs count toward completion, but not toward new successes."""
    stream = StringIO()
    monkeypatch.setattr(_progress.sys, "stderr", stream)
    with _progress.configure_logging():
        progress = _progress.Progress(10, label="Running", skipped=7)
        progress.update(successes=2, failures=1, active=0, saved=10, force=True)
        progress.close()
    assert "Progress 10/10 (100%)" in stream.getvalue()
    assert "ok=2 failed=1 skipped=7 active=0 saved=10" in stream.getvalue()


def test_schema_failure_reports_field_without_input_values():
    """A wrapped schema failure includes a useful validation detail."""

    class Output(BaseModel):
        count: int

    try:
        Output.model_validate({"count": "private input"})
    except ValidationError as cause:
        error = llm.ModelOutputError("The model output does not match the expected schema")
        error.__cause__ = cause
    message = run.error_message(error)
    assert "count" in message
    assert "valid integer" in message
    assert "private input" not in message
