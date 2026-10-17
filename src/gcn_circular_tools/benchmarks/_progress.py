"""Terminal progress and plain-text logging for batch jobs."""

from contextlib import contextmanager
import logging
import sys
import time

from tqdm import tqdm
from tqdm.contrib.logging import logging_redirect_tqdm

REPORT_INTERVAL_SECONDS = 30.0
logger = logging.getLogger(__name__)


@contextmanager
def configure_logging(*, verbose: bool = False):
    """Configure package logs for this CLI invocation, then restore them."""
    packages = [logging.getLogger(name) for name in ("gcn_circular_parser", "gcn_circular_tools")]
    previous = [(log.handlers[:], log.level, log.propagate) for log in packages]
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s", datefmt="%Y-%m-%d %H:%M:%S"))
    try:
        for log in packages:
            log.handlers = [handler]
            log.setLevel(logging.DEBUG if verbose else logging.INFO)
            log.propagate = False
        # tqdm serializes log writes with bar redraws, including worker logs.
        with logging_redirect_tqdm(loggers=packages):
            yield
    finally:
        for log, (handlers, level, propagate) in zip(packages, previous):
            log.handlers = handlers
            log.setLevel(level)
            log.propagate = propagate
        handler.close()


def duration(seconds: float) -> str:
    """Format an elapsed or remaining duration without wrapping at 24 hours."""
    hours, remainder = divmod(max(0, int(seconds)), 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


class Progress:
    """Report job counts without putting terminal controls into log files."""

    def __init__(self, total: int, *, label: str, skipped: int = 0):
        self.total = total
        self.skipped = skipped
        self.started = time.monotonic()
        self.last_report = self.started
        self.completed = skipped
        self.terminal = sys.stderr.isatty()
        self.bar = tqdm(
            total=total,
            initial=skipped,
            desc=label,
            file=sys.stderr,
            disable=not self.terminal,
            dynamic_ncols=True,
            unit="circular",
        )

    @property
    def timeout(self) -> float:
        """Time until the next heartbeat, even if no jobs finish."""
        return max(0, REPORT_INTERVAL_SECONDS - (time.monotonic() - self.last_report))

    def update(self, *, successes: int, failures: int, active: int, saved: int | None, force: bool = False) -> None:
        """Refresh the bar or periodically append a plain progress line."""
        now = time.monotonic()
        finished = successes + failures
        completed = self.skipped + finished
        counts = f"ok={successes} failed={failures} skipped={self.skipped} active={active}"
        if saved is not None:
            counts += f" saved={saved}"
        if self.terminal:
            self.bar.set_postfix_str(counts, refresh=False)
            self.bar.update(completed - self.completed)
            if force or now - self.last_report >= REPORT_INTERVAL_SECONDS:
                self.bar.refresh()
        elif force or now - self.last_report >= REPORT_INTERVAL_SECONDS:
            eta = duration((now - self.started) * (self.total - completed) / finished) if finished else "unknown"
            if completed == self.total:
                eta = "00:00:00"
            percent = completed / self.total * 100 if self.total else 100
            logger.info(
                "Progress %s/%s (%.0f%%) | %s | elapsed=%s ETA=%s",
                completed,
                self.total,
                percent,
                counts,
                duration(now - self.started),
                eta,
            )
        self.completed = completed
        if force or now - self.last_report >= REPORT_INTERVAL_SECONDS:
            self.last_report = now

    def close(self) -> None:
        """Release the terminal line before the final summary."""
        self.bar.close()
