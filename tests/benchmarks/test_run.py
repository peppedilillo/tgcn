"""Tests for the benchmark annotation runner CLI."""

import asyncio
from dataclasses import replace
import json
import time

from _reported_samples import flux
from click.testing import CliRunner
import pytest

from gcn_circular_parser import circulars
from gcn_circular_parser import llm
from gcn_circular_parser import reported
from gcn_circular_parser import units
from gcn_circular_parser.segmenter import AnnotatedLine
from gcn_circular_parser.segmenter import Segment
from gcn_circular_tools.benchmarks import run


@pytest.fixture(autouse=True)
def llm_configuration(monkeypatch):
    """Provide generic LLM settings while tests replace annotation requests."""
    monkeypatch.setattr(circulars, "annotate_lines", annotated)
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setenv("LLM_BASE_URL", "https://llm.example/v1")
    monkeypatch.setenv("LINES_LLM_MODEL", "line-model")
    monkeypatch.setenv("QUANTITIES_LLM_MODEL", "quantity-model")


def write_jsonl(path, records):
    """Write RECORDS as JSONL to PATH."""
    path.write_text("".join(f"{json.dumps(record)}\n" for record in records))


def circular_record(identifier, body="One line"):
    """Return a valid benchmark circular record."""
    return {
        "circularId": identifier,
        "subject": f"Circular {identifier}",
        "createdOn": 1767225600000,
        "submitter": "A submitter",
        "body": body,
    }


def annotated(circular, **kwargs):
    """Return a deterministic line annotation for CIRCULAR."""
    return [
        AnnotatedLine(id=index, value=value, kind="other") for index, value in enumerate(circular.body.splitlines())
    ]


def benchmark_paths(tmp_path, manifest_ids, randomized_records, curated_records=()):
    """Create and return the three input paths for a run invocation."""
    manifest = tmp_path / "manifest.jsonl"
    randomized = tmp_path / "randomized.jsonl"
    curated = tmp_path / "curated.jsonl"
    write_jsonl(
        manifest,
        [{"circularId": identifier} for identifier in manifest_ids],
    )
    write_jsonl(randomized, randomized_records)
    write_jsonl(curated, curated_records)
    return manifest, randomized, curated


def invoke_run(manifest, *circulars_and_options, standard_input=None):
    """Run run lines with its manifest, circular sources, and options."""
    return CliRunner().invoke(
        run.main,
        ["lines", str(manifest), *map(str, circulars_and_options)],
        input=standard_input,
    )


def invoke_quantities(manifest, *circulars_and_options, standard_input=None):
    """Run run quantities with its manifest, circular sources, and options."""
    return CliRunner().invoke(
        run.main,
        ["quantities", str(manifest), *map(str, circulars_and_options)],
        input=standard_input,
    )


def test_lines_writes_annotated_jsonl(tmp_path, monkeypatch):
    """Successful annotations are compact JSONL records on standard output."""
    paths = benchmark_paths(
        tmp_path,
        [2, 1],
        [circular_record(1, "First\nSecond")],
        [circular_record(2)],
    )
    monkeypatch.setattr(circulars, "annotate_lines", lambda circular, **kwargs: annotated(circular))

    result = invoke_run(*paths)

    assert result.exit_code == 0
    assert [json.loads(line)["data"] for line in result.stdout.splitlines()] == [
        {
            "circularId": 2,
            "lines": [{"id": 0, "value": "One line", "kind": "other"}],
        },
        {
            "circularId": 1,
            "lines": [
                {"id": 0, "value": "First", "kind": "other"},
                {"id": 1, "value": "Second", "kind": "other"},
            ],
        },
    ]


def test_lines_accepts_a_single_circular_source(tmp_path, monkeypatch):
    """The variadic circular-source argument accepts one source file."""
    manifest, randomized, _ = benchmark_paths(tmp_path, [1], [circular_record(1)])
    monkeypatch.setattr(circulars, "annotate_lines", lambda circular, **kwargs: annotated(circular))

    result = invoke_run(manifest, randomized)

    assert result.exit_code == 0
    assert [json.loads(line)["data"]["circularId"] for line in result.stdout.splitlines()] == [1]


def test_lines_emits_every_manifest_record_in_order(tmp_path, monkeypatch):
    """Every supplied manifest record is processed in order."""
    paths = benchmark_paths(
        tmp_path,
        [2, 1, 3],
        [circular_record(identifier) for identifier in [1, 2, 3]],
    )
    monkeypatch.setattr(circulars, "annotate_lines", lambda circular, **kwargs: annotated(circular))

    result = invoke_run(*paths)

    assert result.exit_code == 0
    assert [json.loads(line)["data"]["circularId"] for line in result.stdout.splitlines()] == [2, 1, 3]


def test_lines_allows_duplicate_manifest_records_when_requested(tmp_path, monkeypatch):
    """Repeated manifest records run independently only with the opt-in flag."""
    manifest, randomized, _ = benchmark_paths(tmp_path, [1, 1], [circular_record(1)])
    calls = []

    def fake_annotation(circular):
        calls.append(circular.number)
        return annotated(circular)

    monkeypatch.setattr(circulars, "annotate_lines", lambda circular, **kwargs: fake_annotation(circular))

    rejected = invoke_run(manifest, randomized)
    accepted = invoke_run(manifest, randomized, "--allow-duplicate")

    assert rejected.exit_code != 0
    assert "duplicate circularId 1" in rejected.output
    assert accepted.exit_code == 0
    assert calls == [1, 1]
    assert [json.loads(line)["data"]["circularId"] for line in accepted.stdout.splitlines()] == [1, 1]


def test_lines_reads_a_filtered_manifest_from_standard_input(tmp_path, monkeypatch):
    """Standard-input manifests process only their supplied records in order."""
    circulars_path = tmp_path / "circulars.jsonl"
    write_jsonl(circulars_path, [circular_record(identifier) for identifier in [1, 2, 3]])
    manifest = "\n".join(
        json.dumps(record)
        for record in [
            {"circularId": 3},
            {"circularId": 1},
        ]
    )
    attempted = []

    def fake_annotation(circular):
        attempted.append(circular.number)
        return annotated(circular)

    monkeypatch.setattr(circulars, "annotate_lines", lambda circular, **kwargs: fake_annotation(circular))

    result = invoke_run("-", circulars_path, standard_input=manifest)

    assert result.exit_code == 0
    assert [json.loads(line)["data"]["circularId"] for line in result.stdout.splitlines()] == [3, 1]
    assert attempted == [3, 1]


def test_lines_requires_at_least_one_circular_source(tmp_path):
    """The variadic circular-source argument cannot be empty."""
    manifest, _, _ = benchmark_paths(tmp_path, [], [])

    result = CliRunner().invoke(run.main, ["lines", str(manifest)])

    assert result.exit_code != 0
    assert "Missing argument 'CIRCULARS...'" in result.output


@pytest.mark.parametrize("name", ["LLM_API_KEY", "LLM_BASE_URL"])
def test_lines_fails_before_reading_inputs_without_llm_configuration(tmp_path, monkeypatch, name):
    """A missing LLM setting is reported before the command reads its inputs."""
    manifest, randomized, _ = benchmark_paths(tmp_path, [1], [circular_record(1)])
    monkeypatch.delenv(name)
    monkeypatch.setattr(run, "load_circulars", lambda paths: pytest.fail("sources should not be loaded"))

    result = invoke_run(manifest, randomized)

    assert result.exit_code != 0
    assert f"{name} is not set." in result.output
    assert result.stdout == ""


def test_lines_preserves_manifest_order_after_out_of_order_completions(tmp_path, monkeypatch):
    """A quick later request cannot overtake an earlier manifest record."""
    paths = benchmark_paths(tmp_path, [1, 2], [circular_record(1), circular_record(2)])
    first_may_finish = False
    completion_order = []

    def fake_annotation(circular):
        nonlocal first_may_finish
        if circular.number == 1:
            while not first_may_finish:
                time.sleep(0.001)
        else:
            first_may_finish = True
        completion_order.append(circular.number)
        return annotated(circular)

    monkeypatch.setattr(circulars, "annotate_lines", lambda circular, **kwargs: fake_annotation(circular))

    result = invoke_run(*paths, "--batch-size", "2")

    assert result.exit_code == 0
    assert completion_order == [2, 1]
    assert [json.loads(line)["data"]["circularId"] for line in result.stdout.splitlines()] == [1, 2]


def test_lines_replenishes_the_pool_without_exceeding_batch_size(tmp_path, monkeypatch):
    """A completed request starts the next job while older work is still running."""
    paths = benchmark_paths(tmp_path, [1, 2, 3, 4], [circular_record(identifier) for identifier in range(1, 5)])
    active = 0
    maximum_active = 0
    first_finished = False
    third_started_before_first_finished = False
    started = []

    async def fake_to_thread(function, circular, **kwargs):
        nonlocal active, maximum_active, first_finished, third_started_before_first_finished
        active += 1
        maximum_active = max(maximum_active, active)
        started.append(circular.number)
        if circular.number == 1:
            while 3 not in started:
                await asyncio.sleep(0)
            first_finished = True
        elif circular.number == 3:
            third_started_before_first_finished = not first_finished
        else:
            await asyncio.sleep(0)
        active -= 1
        return annotated(circular)

    monkeypatch.setattr(run.asyncio, "to_thread", fake_to_thread)

    result = invoke_run(*paths, "--batch-size", "2")

    assert result.exit_code == 0
    assert started == [1, 2, 3, 4]
    assert third_started_before_first_finished
    assert maximum_active == 2


def test_lines_uses_default_and_custom_execution_options(tmp_path, monkeypatch):
    """The command passes default and explicit execution options to the runner."""
    paths = benchmark_paths(tmp_path, [1], [circular_record(1)])
    options = []

    async def fake_annotate(circulars, batch_size):
        options.append(batch_size)

    monkeypatch.setattr(run, "annotate_circulars", fake_annotate)

    default = invoke_run(*paths)
    custom = invoke_run(*paths, "--batch-size", "3")

    assert default.exit_code == 0
    assert custom.exit_code == 0
    assert options == [16, 3]


def test_lines_emits_null_for_failed_requests_and_monitors_stderr(tmp_path, monkeypatch):
    """Failed requests do not stop later requests or contaminate JSONL output."""
    paths = benchmark_paths(tmp_path, [1, 2, 3], [circular_record(identifier) for identifier in range(1, 4)])

    def fake_annotation(circular):
        if circular.number == 2:
            raise RuntimeError("request timed out")
        return annotated(circular)

    monkeypatch.setattr(circulars, "annotate_lines", lambda circular, **kwargs: fake_annotation(circular))

    result = invoke_run(*paths)

    assert result.exit_code == 0
    assert [json.loads(line)["data"] for line in result.stdout.splitlines()] == [
        {"circularId": 1, "lines": [{"id": 0, "value": "One line", "kind": "other"}]},
        {"circularId": 2, "lines": None},
        {"circularId": 3, "lines": [{"id": 0, "value": "One line", "kind": "other"}]},
    ]
    assert "Failed circular 2: request timed out" in result.stderr
    assert "Annotating 3 circulars with concurrency 16..." in result.stderr
    assert "Completed 3 circulars in" in result.stderr
    assert "2 succeeded, 1 failed." in result.stderr
    assert "Annotating" not in result.stdout
    assert "Failed circular" not in result.stdout
    assert "Completed" not in result.stdout


@pytest.mark.parametrize("batch_size", ["0", "-1", "not-a-number"])
def test_lines_rejects_invalid_batch_sizes(tmp_path, batch_size):
    """The batch size must be a positive integer."""
    paths = benchmark_paths(tmp_path, [1], [circular_record(1)])

    result = invoke_run(*paths, "--batch-size", batch_size)

    assert result.exit_code != 0
    assert "Invalid value for '--batch-size'" in result.output


def test_lines_rejects_malformed_duplicate_and_missing_input_records(tmp_path):
    """Input validation matches the existing benchmark JSONL commands."""
    manifest, randomized, curated = benchmark_paths(tmp_path, [1], [circular_record(1)])

    manifest.write_text("not json\n")
    malformed = invoke_run(manifest, randomized, curated)

    write_jsonl(manifest, [{}])
    missing_manifest_id = invoke_run(manifest, randomized, curated)

    write_jsonl(manifest, [{"circularId": 1}])
    write_jsonl(randomized, [{"circularId": 1}])
    missing_body = invoke_run(manifest, randomized, curated)

    write_jsonl(randomized, [{"circularId": 1, "body": "Missing fields"}])
    incomplete = invoke_run(manifest, randomized, curated)

    write_jsonl(randomized, [circular_record(1)])
    write_jsonl(curated, [circular_record(1)])
    duplicate = invoke_run(manifest, randomized, curated)

    write_jsonl(curated, [])
    write_jsonl(randomized, [circular_record(2)])
    missing = invoke_run(manifest, randomized, curated)

    assert malformed.exit_code != 0
    assert f"Could not read {manifest}:1:" in malformed.output
    assert missing_manifest_id.exit_code != 0
    assert "circularId must be an integer" in missing_manifest_id.output
    assert missing_body.exit_code != 0
    assert "body must be a string" in missing_body.output
    assert incomplete.exit_code != 0
    assert f"Could not read {randomized}:1:" in incomplete.output
    assert duplicate.exit_code != 0
    assert "duplicate circularId 1" in duplicate.output
    assert missing.exit_code != 0
    assert "circularId 1 is not in the circular sources" in missing.output


def test_quantities_reuse_validated_precomputed_lines(tmp_path, monkeypatch):
    """Quantities use supplied annotations without requesting new ones."""
    manifest, randomized, _ = benchmark_paths(tmp_path, [1], [circular_record(1, "First.\nSecond.")])
    lines_path = tmp_path / "lines.jsonl"
    write_jsonl(
        lines_path,
        [
            {
                "circularId": 1,
                "lines": [
                    {"id": 0, "value": "First.", "kind": "other"},
                    {"id": 1, "value": "Second.", "kind": "other"},
                ],
            }
        ],
    )
    captured = []
    monkeypatch.setattr(
        circulars, "annotate_lines", lambda circular, **kwargs: pytest.fail("precomputed lines should be used")
    )
    monkeypatch.setattr(
        circulars, "extract_quantities", lambda circular, segments, **_context: captured.append(segments) or []
    )

    result = invoke_quantities(manifest, randomized, "--lines", lines_path)

    assert result.exit_code == 0
    assert [json.loads(line)["data"] for line in result.stdout.splitlines()] == [
        {
            "circularId": 1,
            "segments": [
                {"id": 0, "value": "First.", "kind": "other"},
                {"id": 1, "value": "Second.", "kind": "other"},
            ],
            "quantities": [],
        }
    ]
    assert [(segment.id, segment.value) for segment in captured[0]] == [(0, "First."), (1, "Second.")]
    assert [segment.kind for segment in captured[0]] == ["other", "other"]


def test_quantities_annotate_contextually_without_lines_file(tmp_path, monkeypatch):
    """Quantities obtain annotations contextually when no file is supplied."""
    manifest, randomized, _ = benchmark_paths(tmp_path, [1], [circular_record(1)])
    attempted = []

    def fake_annotation(circular):
        attempted.append(circular.number)
        return annotated(circular)

    monkeypatch.setattr(circulars, "annotate_lines", lambda circular, **kwargs: fake_annotation(circular))
    monkeypatch.setattr(circulars, "extract_quantities", lambda circular, segments, **_context: [])

    result = invoke_quantities(manifest, randomized)

    assert result.exit_code == 0
    assert attempted == [1]
    assert [json.loads(line)["data"] for line in result.stdout.splitlines()] == [
        {
            "circularId": 1,
            "segments": [{"id": 0, "value": "One line", "kind": "other"}],
            "quantities": [],
        }
    ]


def test_quantities_serialize_flux_integration_windows(tmp_path, monkeypatch):
    """Benchmark quantity JSONL uses the current flux timing schema."""
    manifest, randomized, _ = benchmark_paths(tmp_path, [1], [circular_record(1, "A 10-second bin.")])
    interval = reported.TimeInterval(
        start=None,
        end=None,
        duration=reported.UnsignedNumericToken(text="10", segment_id=0),
        duration_unit=units.UnitTime.SECOND,
    )
    extracted = flux(0, integration_window=interval)
    monkeypatch.setattr(circulars, "annotate_lines", lambda circular, **kwargs: annotated(circular))
    monkeypatch.setattr(circulars, "extract_quantities", lambda circular, segments, **_context: [extracted])

    result = invoke_quantities(manifest, randomized)

    assert result.exit_code == 0
    quantity = json.loads(result.stdout)["data"]["quantities"][0]
    assert quantity["integration_window"] == {
        "start": None,
        "end": None,
        "duration": {"text": "10", "segment_id": 0},
        "duration_unit": "second",
    }


def test_quantities_validate_all_lines_before_launching_requests(tmp_path, monkeypatch):
    """An invalid later annotation record prevents every quantity request."""
    manifest, randomized, _ = benchmark_paths(tmp_path, [1, 2], [circular_record(1), circular_record(2)])
    lines_path = tmp_path / "lines.jsonl"
    write_jsonl(
        lines_path,
        [
            {"circularId": 1, "lines": [{"id": 0, "value": "One line", "kind": "other"}]},
            {"circularId": 2, "lines": None},
        ],
    )
    monkeypatch.setattr(run, "extract_circular_quantities", lambda *args: pytest.fail("requests should not start"))

    result = invoke_quantities(manifest, randomized, "--lines", lines_path)

    assert result.exit_code != 0
    assert "lines must not be null" in result.output


@pytest.mark.parametrize(
    "content, message",
    [
        ("not json\n", "Could not read"),
        (json.dumps({"circularId": 1, "lines": []}) + "\n", "lines must annotate every body line"),
        (
            json.dumps({"circularId": 1, "lines": [{"id": 0, "value": "One line", "kind": "wrong"}]}) + "\n",
            "invalid line annotations",
        ),
    ],
)
def test_quantities_reject_malformed_incomplete_and_invalid_lines(tmp_path, content, message):
    """Malformed, incomplete, and invalid annotation files are rejected."""
    manifest, randomized, _ = benchmark_paths(tmp_path, [1], [circular_record(1)])
    lines_path = tmp_path / "lines.jsonl"
    lines_path.write_text(content)

    result = invoke_quantities(manifest, randomized, "--lines", lines_path)

    assert result.exit_code != 0
    assert message in result.output


def test_quantities_require_each_manifest_id_once_and_accept_extra_annotations(tmp_path, monkeypatch):
    """The full annotations source may include circulars outside an excerpt."""
    manifest, randomized, _ = benchmark_paths(tmp_path, [2], [circular_record(1), circular_record(2)])
    lines_path = tmp_path / "lines.jsonl"
    write_jsonl(
        lines_path,
        [
            {"circularId": 1, "lines": [{"id": 0, "value": "One line", "kind": "other"}]},
            {"circularId": 2, "lines": [{"id": 0, "value": "One line", "kind": "other"}]},
        ],
    )
    monkeypatch.setattr(circulars, "extract_quantities", lambda circular, segments, **_context: [])

    accepted = invoke_quantities(manifest, randomized, "--lines", lines_path)

    write_jsonl(lines_path, [{"circularId": 1, "lines": []}, {"circularId": 1, "lines": []}])
    duplicate = invoke_quantities(manifest, randomized, "--lines", lines_path)

    write_jsonl(lines_path, [{"circularId": 1, "lines": []}])
    missing = invoke_quantities(manifest, randomized, "--lines", lines_path)

    assert accepted.exit_code == 0
    assert [json.loads(line)["data"]["circularId"] for line in accepted.stdout.splitlines()] == [2]
    assert duplicate.exit_code != 0
    assert "duplicate circularId 1" in duplicate.output
    assert missing.exit_code != 0
    assert "missing lines for manifest circularId 2" in missing.output


def test_quantities_process_every_manifest_record_in_order(tmp_path, monkeypatch):
    """Every supplied manifest record is processed in order."""
    paths = benchmark_paths(
        tmp_path,
        [2, 1, 3],
        [circular_record(identifier) for identifier in [1, 2, 3]],
    )
    monkeypatch.setattr(circulars, "extract_quantities", lambda circular, segments, **_context: [])

    result = invoke_quantities(*paths)

    assert result.exit_code == 0
    assert [json.loads(line)["data"]["circularId"] for line in result.stdout.splitlines()] == [2, 1, 3]


def test_quantities_allow_duplicate_manifest_records_when_requested(tmp_path, monkeypatch):
    """Repeated manifest records reuse annotations but extract quantities independently."""
    manifest, randomized, _ = benchmark_paths(tmp_path, [1, 1], [circular_record(1)])
    lines_path = tmp_path / "lines.jsonl"
    write_jsonl(lines_path, [{"circularId": 1, "lines": [{"id": 0, "value": "One line", "kind": "other"}]}])
    calls = []
    monkeypatch.setattr(
        circulars, "extract_quantities", lambda circular, segments, **_context: calls.append(segments) or []
    )

    rejected = invoke_quantities(manifest, randomized, "--lines", lines_path)
    accepted = invoke_quantities(manifest, randomized, "--lines", lines_path, "--allow-duplicate")

    assert rejected.exit_code != 0
    assert "duplicate circularId 1" in rejected.output
    assert accepted.exit_code == 0
    assert len(calls) == 2
    assert [json.loads(line)["data"]["circularId"] for line in accepted.stdout.splitlines()] == [1, 1]


def test_quantities_read_a_filtered_manifest_from_standard_input(tmp_path, monkeypatch):
    """Standard-input manifests process only their supplied records in order."""
    circulars_path = tmp_path / "circulars.jsonl"
    write_jsonl(circulars_path, [circular_record(identifier) for identifier in [1, 2, 3]])
    manifest = "\n".join(
        json.dumps(record)
        for record in [
            {"circularId": 3},
            {"circularId": 1},
        ]
    )
    monkeypatch.setattr(circulars, "extract_quantities", lambda circular, segments, **_context: [])

    result = invoke_quantities("-", circulars_path, standard_input=manifest)

    assert result.exit_code == 0
    assert [json.loads(line)["data"]["circularId"] for line in result.stdout.splitlines()] == [3, 1]


def test_quantities_replenish_the_pool_without_exceeding_batch_size(tmp_path, monkeypatch):
    """A finished quantity request starts replacement work immediately."""
    manifest, randomized, _ = benchmark_paths(tmp_path, [1, 2, 3, 4], [circular_record(i) for i in range(1, 5)])
    active = 0
    maximum_active = 0
    first_finished = False
    third_started_before_first_finished = False
    started = []

    async def fake_to_thread(function, circular, *, lines, **kwargs):
        nonlocal active, maximum_active, first_finished, third_started_before_first_finished
        active += 1
        maximum_active = max(maximum_active, active)
        started.append(circular.number)
        if circular.number == 1:
            while 3 not in started:
                await asyncio.sleep(0)
            first_finished = True
        elif circular.number == 3:
            third_started_before_first_finished = not first_finished
        else:
            await asyncio.sleep(0)
        active -= 1
        return ([Segment(id=0, value="One line", kind="other")], [])

    monkeypatch.setattr(run.asyncio, "to_thread", fake_to_thread)

    result = invoke_quantities(manifest, randomized, "--batch-size", "2")

    assert result.exit_code == 0
    assert started == [1, 2, 3, 4]
    assert third_started_before_first_finished
    assert maximum_active == 2
    assert [json.loads(line)["data"]["circularId"] for line in result.stdout.splitlines()] == [1, 2, 3, 4]


def test_quantities_preserve_order_and_continue_after_annotation_and_quantity_failures(tmp_path, monkeypatch):
    """Failures are isolated and cannot reorder later quantity output."""
    manifest, randomized, _ = benchmark_paths(
        tmp_path,
        [1, 2, 3],
        [circular_record(1), circular_record(2, "Quantity failure"), circular_record(3)],
    )

    def fake_annotation(circular):
        if circular.number == 1:
            raise RuntimeError("annotation timed out")
        return annotated(circular)

    def fake_extract(circular, segments, **_context):
        if any(segment.value == "Quantity failure" for segment in segments):
            raise RuntimeError("quantity timed out")
        return []

    monkeypatch.setattr(circulars, "annotate_lines", lambda circular, **kwargs: fake_annotation(circular))
    monkeypatch.setattr(circulars, "extract_quantities", fake_extract)

    result = invoke_quantities(manifest, randomized)

    assert result.exit_code == 0
    assert [json.loads(line)["data"] for line in result.stdout.splitlines()] == [
        {"circularId": 1, "segments": None, "quantities": None},
        {"circularId": 2, "segments": None, "quantities": None},
        {
            "circularId": 3,
            "segments": [{"id": 0, "value": "One line", "kind": "other"}],
            "quantities": [],
        },
    ]
    assert "Failed circular 1: annotation timed out" in result.stderr
    assert "Failed circular 2: quantity timed out" in result.stderr


def test_lines_does_not_require_a_quantity_model(tmp_path, monkeypatch):
    """Line-only jobs do not depend on quantity extraction configuration."""
    monkeypatch.delenv("QUANTITIES_LLM_MODEL")
    paths = benchmark_paths(tmp_path, [1], [circular_record(1)])

    result = invoke_run(*paths)

    assert result.exit_code == 0
    assert json.loads(result.stdout)["data"]["lines"] is not None


def test_saved_lines_do_not_require_an_annotation_model(tmp_path, monkeypatch):
    """Saved annotations let quantity jobs skip annotation configuration."""
    monkeypatch.delenv("LINES_LLM_MODEL")
    paths = benchmark_paths(tmp_path, [1], [circular_record(1)])
    lines_path = tmp_path / "lines.jsonl"
    write_jsonl(
        lines_path,
        [
            {
                "circularId": 1,
                "lines": [
                    {"id": 0, "value": "One line", "kind": "other"},
                ],
            }
        ],
    )
    monkeypatch.setattr(circulars, "annotate_lines", lambda _: pytest.fail("Saved lines should be used"))
    monkeypatch.setattr(circulars, "extract_quantities", lambda circular, segments, **kwargs: [])

    result = invoke_quantities(*paths, "--lines", lines_path)

    assert result.exit_code == 0
    assert json.loads(result.stdout)["data"]["quantities"] == []


@pytest.mark.parametrize(
    ("command", "saved_lines", "missing"),
    [
        ("lines", False, "LINES_LLM_MODEL"),
        ("quantities", False, "LINES_LLM_MODEL"),
        ("quantities", False, "QUANTITIES_LLM_MODEL"),
        ("quantities", True, "QUANTITIES_LLM_MODEL"),
    ],
)
def test_jobs_require_models_for_their_active_stages(tmp_path, monkeypatch, command, saved_lines, missing):
    """The runner rejects missing configuration for a stage it will execute."""
    monkeypatch.delenv(missing)
    paths = benchmark_paths(tmp_path, [1], [circular_record(1)])
    options = []
    if saved_lines:
        path = tmp_path / "lines.jsonl"
        path.write_text("")
        options = ["--lines", path]
    invoke = invoke_run if command == "lines" else invoke_quantities

    result = invoke(*paths, *options)

    assert result.exit_code != 0
    assert f"{missing} is not set." in result.output
    assert result.stdout == ""


def test_empty_saved_lines_remain_a_successful_empty_result(tmp_path, monkeypatch):
    """Empty saved annotations are present data, not a request to annotate."""
    paths = benchmark_paths(tmp_path, [1], [circular_record(1, "")])
    lines_path = tmp_path / "lines.jsonl"
    write_jsonl(lines_path, [{"circularId": 1, "lines": []}])
    monkeypatch.setattr(circulars, "annotate_lines", lambda _: pytest.fail("Saved lines should be used"))

    result = invoke_quantities(*paths, "--lines", lines_path)

    assert result.exit_code == 0
    assert json.loads(result.stdout)["data"] == {"circularId": 1, "segments": [], "quantities": []}


def test_quantity_records_retain_tables_excluded_from_requests(tmp_path, monkeypatch):
    """Display and review records keep segments omitted from the model input."""
    body = "\n".join(["row"] * 12)
    paths = benchmark_paths(tmp_path, [1], [circular_record(1, body)])
    lines_path = tmp_path / "lines.jsonl"
    write_jsonl(
        lines_path,
        [{"circularId": 1, "lines": [{"id": index, "value": "row", "kind": "table"} for index in range(12)]}],
    )
    captured = []
    monkeypatch.setattr(circulars.llm, "extract_quantities", lambda segments, **kwargs: captured.extend(segments) or [])

    result = invoke_quantities(*paths, "--lines", lines_path)

    assert result.exit_code == 0
    assert captured == []
    assert json.loads(result.stdout)["data"]["segments"] == [{"id": 0, "value": body, "kind": "table"}]


def call_summary(*, success=True, response_id="response"):
    """Return synthetic metadata independent of production model defaults."""
    from gcn_circular_parser import llm

    return llm.Meta(
        success=success,
        elapsed_seconds=1.25,
        response_id=response_id,
        base_url="https://example.invalid/v1",
        settings=llm.RequestSettings("test", None, None, None, None),
        usage=llm.TokenUsage(input=100, output=20, cached_input=10),
    )


def test_lines_serializes_complete_call_summaries(tmp_path, monkeypatch):
    """Each callback retains settings, usage, and unknown values in the envelope."""
    from dataclasses import asdict

    paths = benchmark_paths(tmp_path, [1], [circular_record(1)])
    summaries = [call_summary(success=False), call_summary()]

    def annotate(circular, *, on_call):
        for summary in summaries:
            on_call(summary)
        return annotated(circular)

    monkeypatch.setattr(circulars, "annotate_lines", annotate)
    result = invoke_run(*paths)

    assert result.exit_code == 0
    record = json.loads(result.stdout)
    assert set(record) == {"meta", "data"}
    assert record["meta"] == [{"stage": "lines", **asdict(summary)} for summary in summaries]
    assert record["data"]["circularId"] == 1


@pytest.mark.parametrize("failed_stage", [None, "lines", "quantities"])
def test_quantities_retains_call_history_on_success_or_failure(tmp_path, monkeypatch, failed_stage):
    """Failures retain all summaries collected before the result was lost."""
    paths = benchmark_paths(tmp_path, [1], [circular_record(1)])

    def record_call(stage, callback):
        callback(call_summary(success=stage != failed_stage))
        if stage == failed_stage:
            raise RuntimeError("failed request")

    def annotate(circular, *, on_call):
        record_call("lines", on_call)
        return annotated(circular)

    def extract(circular, segments, *, on_call):
        record_call("quantities", on_call)
        return []

    monkeypatch.setattr(circulars, "annotate_lines", annotate)
    monkeypatch.setattr(circulars, "extract_quantities", extract)
    result = invoke_quantities(*paths)
    assert result.exit_code == 0
    record = json.loads(result.stdout)
    stages = ["lines"] if failed_stage == "lines" else ["lines", "quantities"]
    assert [(call["stage"], call["success"]) for call in record["meta"]] == [
        (stage, stage != failed_stage) for stage in stages
    ]
    assert record["data"]["quantities"] == ([] if failed_stage is None else None)
    if failed_stage:
        assert record["data"]["segments"] is None


def test_failed_line_job_keeps_its_summary(tmp_path, monkeypatch):
    """A failed annotation still reports its invocation cost."""
    paths = benchmark_paths(tmp_path, [1], [circular_record(1)])

    def annotate(circular, *, on_call):
        on_call(call_summary(success=False))
        raise RuntimeError("failed request")

    monkeypatch.setattr(circulars, "annotate_lines", annotate)
    result = invoke_run(*paths)
    assert result.exit_code == 0
    record = json.loads(result.stdout)
    assert record["data"] == {"circularId": 1, "lines": None}
    assert record["meta"][0]["success"] is False


@pytest.mark.parametrize("enveloped", [False, True])
def test_saved_lines_record_only_new_calls(tmp_path, monkeypatch, enveloped):
    """Reusing either annotation format does not charge historical calls again."""
    paths = benchmark_paths(tmp_path, [1], [circular_record(1)])
    path = tmp_path / "lines.jsonl"
    data = {"circularId": 1, "lines": [{"id": 0, "value": "One line", "kind": "other"}]}
    write_jsonl(path, [{"meta": [{"stage": "lines"}], "data": data} if enveloped else data])

    def extract(circular, segments, *, on_call):
        on_call(call_summary())
        return []

    monkeypatch.setattr(circulars, "extract_quantities", extract)
    result = invoke_quantities(*paths, "--lines", path)
    assert result.exit_code == 0
    assert [call["stage"] for call in json.loads(result.stdout)["meta"]] == ["quantities"]


@pytest.mark.parametrize("command", [invoke_run, invoke_quantities])
def test_empty_circular_has_no_calls(tmp_path, command):
    """An empty body needs no model invocation in either pipeline."""
    paths = benchmark_paths(tmp_path, [1], [circular_record(1, "")])
    result = command(*paths)
    assert result.exit_code == 0
    assert json.loads(result.stdout)["meta"] == []


def test_concurrent_duplicate_jobs_keep_separate_summaries(tmp_path, monkeypatch):
    """Metadata follows each manifest occurrence despite out-of-order completion."""
    paths = benchmark_paths(tmp_path, [1, 1, 2], [circular_record(1), circular_record(2)])
    started = 0
    completion_order = []

    async def fake_to_thread(function, circular, *, on_call):
        nonlocal started
        occurrence = started
        started += 1
        await asyncio.sleep(0.02 if occurrence == 0 else 0)
        on_call("lines", call_summary(response_id=str(occurrence)))
        completion_order.append(occurrence)
        return annotated(circular)

    monkeypatch.setattr(run.asyncio, "to_thread", fake_to_thread)
    result = invoke_run(*paths, "--allow-duplicate", "--batch-size", 3)
    assert result.exit_code == 0
    records = [json.loads(line) for line in result.stdout.splitlines()]
    assert completion_order[-1] == 0
    assert [record["data"]["circularId"] for record in records] == [1, 1, 2]
    assert [[call["response_id"] for call in record["meta"]] for record in records] == [["0"], ["1"], ["2"]]


@pytest.mark.parametrize("command", [invoke_run, invoke_quantities])
def test_runner_keeps_both_annotation_attempts(tmp_path, monkeypatch, command):
    """Both benchmark commands repair annotation and retain its call history."""
    monkeypatch.setenv("REPAIR_LLM_MODEL", "repair-model")
    paths = benchmark_paths(tmp_path, [1], [circular_record(1)])
    attempts = []

    def annotate(circular, *, settings=None, on_call):
        attempts.append(settings)
        success = len(attempts) == 2
        meta = call_summary(success=success)
        on_call(replace(meta, settings=settings or meta.settings))
        if not success:
            raise llm.ModelOutputError("Bad annotation")
        return annotated(circular)

    monkeypatch.setattr(circulars, "annotate_lines", annotate)
    monkeypatch.setattr(circulars, "extract_quantities", lambda circular, segments, **kwargs: [])
    result = command(*paths)

    assert result.exit_code == 0, result.exception
    record = json.loads(result.stdout)
    assert [(call["stage"], call["success"]) for call in record["meta"]] == [("lines", False), ("lines", True)]
    assert record["meta"][1]["settings"]["model"] == "repair-model"
    assert record["data"]["lines" if command is invoke_run else "quantities"] is not None


@pytest.mark.parametrize("repair_succeeds", [True, False])
def test_runner_repairs_quantities_from_saved_lines(tmp_path, monkeypatch, repair_succeeds):
    """Saved annotations skip the model while both extraction attempts persist."""
    monkeypatch.setenv("REPAIR_LLM_MODEL", "repair-model")
    paths = benchmark_paths(tmp_path, [1], [circular_record(1)])
    lines_path = tmp_path / "lines.jsonl"
    write_jsonl(lines_path, [{"circularId": 1, "lines": [{"id": 0, "value": "One line", "kind": "other"}]}])
    attempts = []

    def extract(circular, segments, *, settings=None, on_call):
        attempts.append(segments)
        success = len(attempts) == 2 and repair_succeeds
        meta = call_summary(success=success)
        on_call(replace(meta, settings=settings or meta.settings))
        if not success:
            raise llm.ModelOutputError("Bad quantity")
        return []

    monkeypatch.setattr(circulars, "annotate_lines", lambda *args, **kwargs: pytest.fail("Use saved lines"))
    monkeypatch.setattr(circulars, "extract_quantities", extract)
    result = invoke_quantities(*paths, "--lines", lines_path)

    assert result.exit_code == 0, result.exception
    record = json.loads(result.stdout)
    assert [(call["stage"], call["success"]) for call in record["meta"]] == [
        ("quantities", False),
        ("quantities", repair_succeeds),
    ]
    assert record["meta"][1]["settings"]["model"] == "repair-model"
    assert record["data"]["quantities"] == ([] if repair_succeeds else None)
    assert len(attempts) == 2
    assert attempts[0] is attempts[1]
