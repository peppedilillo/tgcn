"""Tests for selecting source circulars from a manifest."""

import json
from pathlib import Path
from unittest.mock import Mock

from click.testing import CliRunner
import httpx
from openai import APIError
import pytest

from gcn_circular_parser import Circular
from gcn_circular_parser.config import RequestSettings
from gcn_circular_parser.llm import ErrorInfo, Meta, ModelOutputError
from gcn_circular_tools import brun


FIXTURES = Path(__file__).parents[1] / "fixtures"


class SampleOutput(brun.Output):
    """A concrete output with a configurable completion status."""

    id: int | None = None
    succeeded: bool

    @property
    def success(self) -> bool:
        return self.succeeded


def mock_callback(circular: Circular) -> brun.Output:
    """Return a successful sample output for one circular."""
    return SampleOutput(succeeded=True)


@pytest.fixture
def minimanifest():
    """Load the sample manifest records."""
    return brun.read_manifest(FIXTURES / "minimanifest.jsonl")


@pytest.fixture
def minibench1():
    """Load the first sample circular collection."""
    return brun.read_circulars(FIXTURES / "minibench1.jsonl")


@pytest.fixture
def minibench2():
    """Load the second sample circular collection."""
    return brun.read_circulars(FIXTURES / "minibench2.jsonl")


def test_selects_all_manifest_circulars(minimanifest, minibench1, minibench2):
    """A complete manifest selects every source circular."""
    circulars = minibench1 + minibench2

    assert {r.circularId for r in minimanifest} == {c.circularId for c in circulars}
    selected = brun.select_circulars(minimanifest, circulars)

    assert selected == circulars


def test_selects_only_manifest_circulars(minimanifest, minibench1, minibench2):
    """Source circulars absent from the manifest are excluded."""
    selected = brun.select_circulars(minimanifest[:1], minibench1 + minibench2)

    assert selected == [minibench1[0]]


def test_rejects_missing_manifest_circular(minimanifest, minibench1, minibench2):
    """A missing source circular is identified in the error."""
    missing_id = minimanifest[0].circularId
    circulars = [c for c in minibench1 + minibench2 if c.circularId != missing_id]

    with pytest.raises(ValueError, match=rf"Missing circulars: \[{missing_id}\]"):
        brun.select_circulars(minimanifest, circulars)


def test_selects_in_manifest_order(minimanifest, minibench1, minibench2):
    """Manifest order takes precedence over source order."""
    circulars = minibench1 + minibench2

    selected = brun.select_circulars(minimanifest[::-1], circulars)

    assert selected == circulars[::-1]


def test_preserves_repeated_manifest_entries(minimanifest, minibench1, minibench2):
    """Repeated manifest entries select the same circular again."""
    selected = brun.select_circulars([minimanifest[0]] * 2, minibench1 + minibench2)

    assert selected == [minibench1[0], minibench1[0]]


def test_rejects_duplicate_source_ids(minimanifest, minibench1, minibench2):
    """Duplicate source IDs are rejected even when their bodies differ."""
    duplicate = minibench1[0].model_copy(update={"body": "A different body"})

    with pytest.raises(ValueError, match=f"Duplicate source circular: {duplicate.circularId}"):
        brun.select_circulars(minimanifest, minibench1 + minibench2 + [duplicate])


def test_empty_manifest_selects_nothing(minibench1, minibench2):
    """An empty manifest selects no circulars from the sources."""
    assert brun.select_circulars([], minibench1 + minibench2) == []


def test_run_concurrent_emits_successful_outputs(minibench1, minibench2):
    """The callback produces one successful output per circular."""
    circulars = minibench1 + minibench2

    outputs = []
    failures = brun.run_concurrent(circulars, mock_callback, batch_size=2, emit=outputs.append)
    assert failures == 0

    assert len(outputs) == len(circulars)
    assert all(isinstance(output, brun.Output) and output.success for output in outputs)


def test_run_concurrent_continues_after_failed_output(minibench1, minibench2):
    """A failed output is retained and processing continues."""
    circulars = minibench1 + minibench2
    processed = []

    def callback(circular: Circular) -> SampleOutput:
        processed.append(circular)
        return SampleOutput(succeeded=len(processed) > 1)

    outputs = []
    failures = brun.run_concurrent(circulars, callback, batch_size=1, emit=outputs.append)
    assert failures == 1

    assert processed == circulars
    assert len(outputs) == len(circulars)
    assert outputs[0].success is False
    assert all(output.success for output in outputs[1:])


def test_run_concurrent_propagates_other_errors(minibench1):
    """A catastrophic callback error aborts the run."""
    errors = (
        RuntimeError("Catastrophic error"),
        # this will catch `ctrl+c`
        BaseException("Even more catastrophic error"),
    )

    for error in errors:
        def callback(circular: Circular) -> brun.Output:
            raise error

        with pytest.raises(BaseException) as raised:
            brun.run_concurrent(minibench1, callback, batch_size=1, emit=lambda output: None)

    assert raised.value is error


def test_run_concurrent_respects_input_order(minibench1, minibench2):
    """Emitted outputs follow the input circular order."""
    circulars = minibench1 + minibench2

    def callback(circular: Circular):
        return SampleOutput(id=circular.circularId, succeeded=True)

    outputs = []
    failures = brun.run_concurrent(circulars, callback, batch_size=2, emit=outputs.append)
    assert failures == 0
    assert [output.id for output in outputs] == [c.circularId for c in circulars]


@pytest.mark.parametrize("error", [
    APIError("Request failed", request=httpx.Request("POST", "https://example.invalid"), body=None),
    ModelOutputError("Invalid annotations"),
], ids=["api-error", "model-output-error"])
def test_annotate_lines_preserves_metadata_on_expected_failure(minibench1, error):
    """Failed annotation retains every attempt's metadata and null lines."""
    summaries = [
        Meta(
            stage="lines",
            success=False,
            elapsed_seconds=0.1,
            response_id=f"attempt-{attempt}",
            url="https://example.invalid",
            settings=RequestSettings(api="responses", model="test", parameters={}),
            usage=None,
            error=ErrorInfo(phase="request", type=type(error).__name__, message=str(error)),
        )
        for attempt in range(2)
    ]

    def annotate(circular, *, on_call):
        for summary in summaries:
            on_call(summary)
        raise error

    parser = Mock(spec=brun.Parser)
    parser.annotate_lines.side_effect = annotate

    output = brun._annotate_lines(minibench1[0], parser)

    assert output.data.circularId == minibench1[0].circularId
    assert output.data.lines is None
    assert output.meta == summaries


@pytest.mark.parametrize("error", [AttributeError("Programming error"), ValueError("Invalid configuration")])
def test_annotate_lines_propagates_unexpected_errors(minibench1, error):
    """Unexpected errors propagate instead of becoming failed outputs."""
    parser = Mock(spec=brun.Parser)
    parser.annotate_lines.side_effect = error

    with pytest.raises(type(error)) as raised:
        brun._annotate_lines(minibench1[0], parser)

    assert raised.value is error


def test_empty_annotations_count_as_success():
    """An empty annotation list represents a completed operation."""
    output = brun.LinesOutput(data=brun.LinesData(circularId=1, lines=[]))

    assert output.success is True


def test_missing_annotations_count_as_failure():
    """Null annotations represent an operation that did not complete."""
    output = brun.LinesOutput(data=brun.LinesData(circularId=1, lines=None))

    assert output.success is False


def test_lines_with_manifest_selects_in_manifest_order(tmp_path, config_path, minimanifest, monkeypatch):
    """Dry output contains only manifest circulars in manifest order."""
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    manifest = tmp_path / "manifest.jsonl"
    chosen = [minimanifest[2], minimanifest[0]]
    manifest.write_text("".join(record.model_dump_json() + "\n" for record in chosen))
    output = tmp_path / "output.jsonl"

    result = CliRunner().invoke(brun.main, [
        "lines", "--dry", "--config", str(config_path), "--manifest", str(manifest),
        "--output", str(output), str(FIXTURES / "minibench1.jsonl"), str(FIXTURES / "minibench2.jsonl"),
    ])

    assert result.exit_code == 0, result.output
    rows = [json.loads(line) for line in output.read_text().splitlines()]
    assert [row["data"]["circularId"] for row in rows] == [record.circularId for record in chosen]
    assert all(row["meta"] == [] and row["data"]["lines"] is None for row in rows)


def test_lines_without_manifest_uses_source_order(tmp_path, config_path, minibench1, minibench2, monkeypatch):
    """Dry stdout contains all source circulars in source order."""
    monkeypatch.delenv("LLM_API_KEY", raising=False)

    result = CliRunner().invoke(brun.main, [
        "lines", "--dry", "--config", str(config_path),
        str(FIXTURES / "minibench2.jsonl"), str(FIXTURES / "minibench1.jsonl"),
    ])

    assert result.exit_code == 0, result.output
    rows = [json.loads(line) for line in result.stdout.splitlines()]
    assert [row["data"]["circularId"] for row in rows] == [
        circular.circularId for circular in minibench2 + minibench1
    ]
    assert all(row["meta"] == [] and row["data"]["lines"] is None for row in rows)


def test_lines_without_stage_configuration_does_not_start_jobs(tmp_path, monkeypatch):
    """A missing lines stage fails before any circular callback runs."""
    config = tmp_path / "config.json"
    config.write_text(brun.Configuration(api_urls={}).model_dump_json())
    output = tmp_path / "output.jsonl"
    callback = Mock(side_effect=AssertionError("A circular was processed"))
    monkeypatch.setattr(brun, "_dry_lines", callback)

    result = CliRunner().invoke(brun.main, [
        "lines", "--dry", "--config", str(config), "--output", str(output),
        str(FIXTURES / "minibench1.jsonl"),
    ])

    assert result.exit_code != 0
    assert "Line annotation is not configured" in result.output
    callback.assert_not_called()
    assert not output.exists()


def test_emits_contiguous_prefix_before_next_completion(minibench1, minibench2, monkeypatch):
    """Later results wait for a gap, then emit before more work is collected."""
    circulars = (minibench1 + minibench2)[:3]
    emitted = []

    def completions(futures):
        futures = list(futures)
        yield futures[1]
        assert emitted == []
        yield futures[0]
        assert [output.id for output in emitted] == [c.circularId for c in circulars[:2]]
        yield futures[2]

    monkeypatch.setattr(brun, "as_completed", completions)
    brun.run_concurrent(
        circulars, lambda c: SampleOutput(id=c.circularId, succeeded=True),
        batch_size=2, emit=emitted.append,
    )
    assert [output.id for output in emitted] == [c.circularId for c in circulars]


def test_emitted_prefix_survives_exception(minibench1, minibench2, monkeypatch):
    """An unexpected failure does not discard already emitted results."""
    circulars = minibench1 + minibench2
    emitted = []
    monkeypatch.setattr(brun, "as_completed", lambda futures: iter(futures))

    def callback(circular):
        if circular is circulars[1]:
            raise RuntimeError("broken")
        return SampleOutput(id=circular.circularId, succeeded=True)

    with pytest.raises(RuntimeError, match="broken"):
        brun.run_concurrent(circulars, callback, batch_size=1, emit=emitted.append)
    assert [output.id for output in emitted] == [circulars[0].circularId]
