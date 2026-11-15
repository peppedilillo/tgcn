"""Tests for selecting source circulars from a manifest."""

import json
from pathlib import Path
from unittest.mock import Mock

from click import ClickException
from click.testing import CliRunner
import httpx
from openai import APIError
import pytest

from gcn_circular_parser import Circular, Parser
from gcn_circular_parser.config import RequestSettings
from gcn_circular_parser.llm import ErrorInfo, Meta, ModelOutputError
from gcn_circular_parser.segmenter import AnnotatedLine
from gcn_circular_tools import brun
from gcn_circular_tools.brun import lines as lines_module
from gcn_circular_tools.brun import quantities as quantities_module
from gcn_circular_tools.brun.cli import main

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


def saved_lines(circular: Circular) -> lines_module.LinesOutput:
    """Return a reusable line result for a circular."""
    return lines_module.LinesOutput(data=lines_module.LinesData(
        circularId=circular.circularId,
        lines=[
            AnnotatedLine(id=index, value=value, kind="other")
            for index, value in enumerate(circular.body.splitlines())
        ],
    ))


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

    with pytest.raises(ValueError, match=rf"\[{missing_id}\]"):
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

    parser = Mock(spec=Parser)
    parser.annotate_lines.side_effect = annotate

    output = lines_module._annotate_lines(minibench1[0], parser)

    assert output.data.circularId == minibench1[0].circularId
    assert output.data.lines is None
    assert output.meta == summaries


@pytest.mark.parametrize("error", [AttributeError("Programming error"), ValueError("Invalid configuration")])
def test_annotate_lines_propagates_unexpected_errors(minibench1, error):
    """Unexpected errors propagate instead of becoming failed outputs."""
    parser = Mock(spec=Parser)
    parser.annotate_lines.side_effect = error

    with pytest.raises(type(error)) as raised:
        lines_module._annotate_lines(minibench1[0], parser)

    assert raised.value is error


def test_empty_annotations_count_as_success():
    """An empty annotation list represents a completed operation."""
    output = lines_module.LinesOutput(data=lines_module.LinesData(circularId=1, lines=[]))

    assert output.success is True


def test_missing_annotations_count_as_failure():
    """Null annotations represent an operation that did not complete."""
    output = lines_module.LinesOutput(data=lines_module.LinesData(circularId=1, lines=None))

    assert output.success is False


def test_extract_quantities_annotates_when_line_output_is_missing(minibench1):
    """Without saved lines, quantity extraction annotates the circular first."""
    circular = minibench1[0]
    parser = Mock(spec=Parser)
    parser.annotate_lines.return_value = [
        AnnotatedLine(id=index, value=value, kind="other")
        for index, value in enumerate(circular.body.splitlines())
    ]
    parser.extract_quantities.return_value = []

    output = quantities_module._extract_quantities(circular, parser, line_output=None)

    parser.annotate_lines.assert_called_once()
    assert output.success is True


def test_extract_quantities_propagates_failed_line_output(minibench1):
    """Failed saved lines produce a failed result without model calls."""
    circular = minibench1[0]
    parser = Mock(spec=Parser)
    line_output = lines_module.LinesOutput(data=lines_module.LinesData(circularId=circular.circularId))

    output = quantities_module._extract_quantities(circular, parser, line_output=line_output)

    parser.annotate_lines.assert_not_called()
    parser.extract_quantities.assert_not_called()
    assert output.success is False
    assert output.data.segments is None
    assert output.data.quantities is None


def test_extract_quantities_reports_stale_lines_without_model_calls(minibench1, caplog):
    """Stale annotations fail this circular while leaving other jobs runnable."""
    circular = minibench1[0]
    parser = Mock(spec=Parser)
    line_output = saved_lines(circular)
    line_output.data.lines[0].value = "Old text"

    output = quantities_module._extract_quantities(circular, parser, line_output=line_output)

    assert output.success is False
    assert f"Failed circular {circular.circularId} [segmentation]" in caplog.text
    parser.annotate_lines.assert_not_called()
    parser.extract_quantities.assert_not_called()


def test_extract_quantities_propagates_unexpected_value_errors(minibench1, monkeypatch):
    """Unrelated ValueErrors are not treated as segmentation failures."""
    circular = minibench1[0]
    parser = Mock(spec=Parser)
    error = ValueError("Sentence spans lost text")
    monkeypatch.setattr(quantities_module.segmenter, "segment_lines", Mock(side_effect=error))

    with pytest.raises(ValueError) as raised:
        quantities_module._extract_quantities(circular, parser, line_output=saved_lines(circular))

    assert raised.value is error


def test_extract_quantities_reuses_successful_line_output(minibench1):
    """Saved annotations avoid another line annotation call."""
    circular = minibench1[0]
    parser = Mock(spec=Parser)
    parser.extract_quantities.return_value = []
    line_output = lines_module.LinesOutput(data=lines_module.LinesData(
        circularId=circular.circularId,
        lines=[
            AnnotatedLine(id=index, value=value, kind="other")
            for index, value in enumerate(circular.body.splitlines())
        ],
    ))

    output = quantities_module._extract_quantities(circular, parser, line_output=line_output)

    parser.annotate_lines.assert_not_called()
    parser.extract_quantities.assert_called_once()
    assert output.success is True


def test_extract_quantities_excludes_saved_line_metadata(minibench1):
    """A quantity run records its calls without copying earlier line calls."""
    circular = minibench1[0]
    earlier_call = Meta(
        stage="lines", success=True, elapsed_seconds=0.1, response_id=None,
        url="https://example.invalid",
        settings=RequestSettings(api="responses", model="test", parameters={}), usage=None,
    )
    quantity_call = earlier_call.model_copy(update={"stage": "quantities"})
    line_output = lines_module.LinesOutput(
        meta=[earlier_call],
        data=lines_module.LinesData(
            circularId=circular.circularId,
            lines=[
                AnnotatedLine(id=index, value=value, kind="other")
                for index, value in enumerate(circular.body.splitlines())
            ],
        ),
    )
    parser = Mock(spec=Parser)

    def extract(circular, *, segments, on_call):
        on_call(quantity_call)
        return []

    parser.extract_quantities.side_effect = extract

    output = quantities_module._extract_quantities(circular, parser, line_output=line_output)

    assert output.meta == [quantity_call]


def test_extract_quantities_includes_line_metadata_from_current_run(minibench1):
    """A quantity run records line calls when it performs annotation itself."""
    circular = minibench1[0]
    line_call = Meta(
        stage="lines", success=True, elapsed_seconds=0.1, response_id=None,
        url="https://example.invalid",
        settings=RequestSettings(api="responses", model="test", parameters={}), usage=None,
    )
    quantity_call = line_call.model_copy(update={"stage": "quantities"})
    parser = Mock(spec=Parser)

    def annotate(circular, *, on_call):
        on_call(line_call)
        return [
            AnnotatedLine(id=index, value=value, kind="other")
            for index, value in enumerate(circular.body.splitlines())
        ]

    def extract(circular, *, segments, on_call):
        on_call(quantity_call)
        return []

    parser.annotate_lines.side_effect = annotate
    parser.extract_quantities.side_effect = extract

    output = quantities_module._extract_quantities(circular, parser)

    assert output.meta == [line_call, quantity_call]


@pytest.mark.parametrize("error", [
    APIError("Request failed", request=httpx.Request("POST", "https://example.invalid"), body=None),
    ModelOutputError("Invalid quantities"),
], ids=["api-error", "model-output-error"])
def test_extract_quantities_preserves_metadata_on_expected_failure(minibench1, error):
    """Failed extraction keeps its segments and every quantity call summary."""
    circular = minibench1[0].model_copy(update={"body": "z = 0.1."})
    summaries = [
        Meta(
            stage="quantities", success=False, elapsed_seconds=0.1,
            response_id=f"attempt-{attempt}", url="https://example.invalid",
            settings=RequestSettings(api="responses", model="test", parameters={}),
            usage=None,
            error=ErrorInfo(phase="request", type=type(error).__name__, message=str(error)),
        )
        for attempt in range(2)
    ]

    def extract(circular, *, segments, on_call):
        for summary in summaries:
            on_call(summary)
        raise error

    parser = Mock(spec=Parser)
    parser.extract_quantities.side_effect = extract

    output = quantities_module._extract_quantities(circular, parser, line_output=saved_lines(circular))

    assert output.data.circularId == circular.circularId
    assert output.data.segments is not None
    assert output.data.quantities is None
    assert output.meta == summaries
    assert output.success is False


@pytest.mark.parametrize("error", [AttributeError("Programming error"), ValueError("Invalid configuration")])
def test_extract_quantities_propagates_unexpected_errors(minibench1, error):
    """Unexpected extraction errors propagate instead of becoming failed outputs."""
    circular = minibench1[0].model_copy(update={"body": "z = 0.1."})
    parser = Mock(spec=Parser)
    parser.extract_quantities.side_effect = error

    with pytest.raises(type(error)) as raised:
        quantities_module._extract_quantities(circular, parser, line_output=saved_lines(circular))

    assert raised.value is error


def test_empty_quantities_count_as_success():
    """An empty extraction represents a completed operation."""
    output = quantities_module.QuantitiesOutput(data=quantities_module.QuantitiesData(
        circularId=1, segments=[], quantities=[],
    ))

    assert output.success is True


def test_missing_quantities_count_as_failure():
    """Null quantities represent an operation that did not complete."""
    output = quantities_module.QuantitiesOutput(data=quantities_module.QuantitiesData(
        circularId=1, segments=[], quantities=None,
    ))

    assert output.success is False


def test_lines_with_manifest_selects_in_manifest_order(tmp_path, config_path, minimanifest, monkeypatch):
    """Dry output contains only manifest circulars in manifest order."""
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    manifest = tmp_path / "manifest.jsonl"
    chosen = [minimanifest[2], minimanifest[0]]
    manifest.write_text("".join(record.model_dump_json() + "\n" for record in chosen))
    output = tmp_path / "output.jsonl"

    result = CliRunner().invoke(main, [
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

    result = CliRunner().invoke(main, [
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
    monkeypatch.setattr(lines_module, "_dry_lines", callback)

    result = CliRunner().invoke(main, [
        "lines", "--dry", "--config", str(config), "--output", str(output),
        str(FIXTURES / "minibench1.jsonl"),
    ])

    assert result.exit_code != 0
    assert "Line annotation is not configured" in result.output
    callback.assert_not_called()
    assert not output.exists()


def test_quantities_without_manifest_uses_source_order(config_path, minibench1, minibench2, monkeypatch):
    """Dry quantity output contains all source circulars in source order."""
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.setattr(quantities_module, "sleep_exp", lambda: None)

    result = CliRunner().invoke(main, [
        "quantities", "--dry", "--config", str(config_path),
        str(FIXTURES / "minibench2.jsonl"), str(FIXTURES / "minibench1.jsonl"),
    ])

    assert result.exit_code == 0, result.output
    rows = [json.loads(row) for row in result.stdout.splitlines()]
    assert [row["data"]["circularId"] for row in rows] == [
        circular.circularId for circular in minibench2 + minibench1
    ]
    assert all(row["meta"] == [] and row["data"]["quantities"] is None for row in rows)


def test_quantities_without_stage_configuration_does_not_start_jobs(tmp_path, config_path, monkeypatch):
    """A missing quantities stage fails before any circular callback runs."""
    config = tmp_path / "config.json"
    settings = json.loads(config_path.read_text())
    settings["quantities"] = None
    config.write_text(json.dumps(settings))
    output = tmp_path / "output.jsonl"
    callback = Mock(side_effect=AssertionError("A circular was processed"))
    monkeypatch.setattr(quantities_module, "_dry_quantities", callback)

    result = CliRunner().invoke(main, [
        "quantities", "--dry", "--config", str(config), "--output", str(output),
        str(FIXTURES / "minibench1.jsonl"),
    ])

    assert result.exit_code != 0
    assert "Quantity extraction is not configured" in result.output
    callback.assert_not_called()
    assert not output.exists()


@pytest.mark.parametrize("command", ["lines", "quantities"])
def test_missing_api_key_is_a_cli_error(command, tmp_path, config_path, monkeypatch):
    """A paid run reports missing credentials before creating an output file."""
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    output = tmp_path / "output.jsonl"

    result = CliRunner().invoke(main, [
        command, "--config", str(config_path), "--output", str(output),
        str(FIXTURES / "minibench1.jsonl"),
    ])

    assert result.exit_code != 0
    assert "No API key provided" in result.output
    assert "LLM_API_KEY" in result.output
    assert not output.exists()


def test_quantities_reuses_available_lines_and_annotates_missing_ones(
    tmp_path, config_path, minibench1, monkeypatch,
):
    """The CLI passes saved lines by ID and leaves gaps for fresh annotation."""
    chosen = [minibench1[1], minibench1[0]]
    manifest = tmp_path / "manifest.jsonl"
    manifest.write_text("".join(json.dumps({"circularId": c.circularId, "is_curated": False}) + "\n" for c in chosen))
    lines_path = tmp_path / "lines.jsonl"
    lines_path.write_text(saved_lines(chosen[0]).model_dump_json() + "\n")
    calls = []

    def extract(circular, parser, *, line_output):
        calls.append((circular.circularId, line_output))
        return quantities_module.QuantitiesOutput(data=quantities_module.QuantitiesData(
            circularId=circular.circularId, segments=[], quantities=[],
        ))

    monkeypatch.setattr(quantities_module, "_extract_quantities", extract)
    result = CliRunner().invoke(main, [
        "quantities", "--config", str(config_path), "--manifest", str(manifest),
        "--lines-cache", str(lines_path), "--batch-size", "1", str(FIXTURES / "minibench1.jsonl"),
    ])

    assert result.exit_code == 0, result.output
    assert [json.loads(row)["data"]["circularId"] for row in result.stdout.splitlines()] == [
        c.circularId for c in chosen
    ]
    assert calls[0][0] == chosen[0].circularId
    assert calls[0][1].data == saved_lines(chosen[0]).data
    assert calls[1] == (chosen[1].circularId, None)


def test_quantities_accepts_complete_saved_lines_without_line_configuration(
    tmp_path, config_path, minibench1, monkeypatch,
):
    """Complete saved coverage makes the line stage optional."""
    config = tmp_path / "config.json"
    settings = json.loads(config_path.read_text())
    settings["lines"] = None
    config.write_text(json.dumps(settings))
    lines_path = tmp_path / "lines.jsonl"
    lines_path.write_text("".join(saved_lines(c).model_dump_json() + "\n" for c in minibench1))
    callback = Mock(side_effect=lambda c, parser, *, line_output: quantities_module.QuantitiesOutput(
        data=quantities_module.QuantitiesData(circularId=c.circularId, segments=[], quantities=[]),
    ))
    monkeypatch.setattr(quantities_module, "_extract_quantities", callback)

    result = CliRunner().invoke(main, [
        "quantities", "--config", str(config), "--lines-cache", str(lines_path),
        str(FIXTURES / "minibench1.jsonl"),
    ])

    assert result.exit_code == 0, result.output
    assert callback.call_count == len(minibench1)


def test_quantities_requires_line_configuration_for_missing_saved_lines(
    tmp_path, config_path, minibench1, monkeypatch,
):
    """Missing saved lines fail before starting jobs if annotation is unavailable."""
    config = tmp_path / "config.json"
    settings = json.loads(config_path.read_text())
    settings["lines"] = None
    config.write_text(json.dumps(settings))
    lines_path = tmp_path / "lines.jsonl"
    lines_path.write_text(saved_lines(minibench1[0]).model_dump_json() + "\n")
    callback = Mock(side_effect=AssertionError("A circular was processed"))
    monkeypatch.setattr(quantities_module, "_dry_quantities", callback)

    result = CliRunner().invoke(main, [
        "quantities", "--dry", "--config", str(config), "--lines-cache", str(lines_path),
        str(FIXTURES / "minibench1.jsonl"),
    ])

    assert result.exit_code != 0
    assert "Line annotation is not configured" in result.output
    callback.assert_not_called()


def test_quantities_uses_last_line_annotation(tmp_path, config_path, minibench1, monkeypatch):
    """The last cached annotation for an ID replaces earlier results."""
    circular = minibench1[0]
    source = tmp_path / "circulars.jsonl"
    source.write_text(circular.model_dump_json() + "\n")
    lines_path = tmp_path / "lines.jsonl"
    failed = lines_module.LinesOutput(data=lines_module.LinesData(circularId=circular.circularId))
    latest = saved_lines(circular)
    lines_path.write_text(failed.model_dump_json() + "\n" + latest.model_dump_json() + "\n")
    used = []

    def extract(circular, parser, *, line_output):
        used.append(line_output)
        return quantities_module.QuantitiesOutput(data=quantities_module.QuantitiesData(
            circularId=circular.circularId, segments=[], quantities=[],
        ))

    monkeypatch.setattr(quantities_module, "_extract_quantities", extract)
    result = CliRunner().invoke(main, [
        "quantities", "--config", str(config_path), "--lines-cache", str(lines_path), str(source),
    ])

    assert result.exit_code == 0, result.output
    assert len(used) == 1
    assert used[0].data == latest.data


def test_quantities_use_same_line_annotation_for_duplicated_circular_input(
    tmp_path, config_path, minibench1, monkeypatch,
):
    """Repeated manifest entries reuse the same cached annotation."""
    circular = minibench1[0]
    source = tmp_path / "circulars.jsonl"
    source.write_text(circular.model_dump_json() + "\n")
    manifest = tmp_path / "manifest.jsonl"
    record = json.dumps({"circularId": circular.circularId, "is_curated": False}) + "\n"
    manifest.write_text(record * 2)
    lines_path = tmp_path / "lines.jsonl"
    lines_path.write_text(saved_lines(circular).model_dump_json() + "\n")
    used = []

    def extract(circular, parser, *, line_output):
        used.append(line_output)
        return quantities_module.QuantitiesOutput(data=quantities_module.QuantitiesData(
            circularId=circular.circularId, segments=[], quantities=[],
        ))

    monkeypatch.setattr(quantities_module, "_extract_quantities", extract)
    result = CliRunner().invoke(main, [
        "quantities", "--config", str(config_path), "--manifest", str(manifest),
        "--lines-cache", str(lines_path), "--batch-size", "1", str(source),
    ])

    assert result.exit_code == 0, result.output
    assert len(result.stdout.splitlines()) == 2
    assert len(used) == 2
    assert used[0] is used[1]


def test_quantities_does_not_overwrite_saved_lines(tmp_path, config_path, minibench1):
    """An output path cannot replace the line results used as input."""
    lines_path = tmp_path / "lines.jsonl"
    original = saved_lines(minibench1[0]).model_dump_json() + "\n"
    lines_path.write_text(original)

    result = CliRunner().invoke(main, [
        "quantities", "--dry", "--config", str(config_path), "--lines-cache", str(lines_path),
        "--output", str(lines_path), str(FIXTURES / "minibench1.jsonl"),
    ])

    assert result.exit_code != 0
    assert "--output must differ from input files" in result.output
    assert lines_path.read_text() == original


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
