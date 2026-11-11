"""Tests for the benchmark annotation runner CLI."""

import asyncio
import json
import time
from types import SimpleNamespace

from _reported_samples import event_time
from _reported_samples import flux
from _reported_samples import redshift
from click.testing import CliRunner
import pytest

from gcn_circular_parser import circulars
from gcn_circular_parser import claims
from gcn_circular_parser import llm
from gcn_circular_parser import normalized
from gcn_circular_parser import reported
from gcn_circular_parser import units
from gcn_circular_parser.config import RequestSettings
from gcn_circular_parser.segmenter import AnnotatedLine
from gcn_circular_tools import _progress
from gcn_circular_tools import run


@pytest.fixture(autouse=True)
def llm_configuration(monkeypatch):
    """Provide deterministic annotations for benchmark jobs."""
    monkeypatch.setattr(circulars, "annotate_lines_responses", annotated)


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


def invoke_run(config_path, manifest, *circulars_and_options, standard_input=None):
    """Run run lines with its manifest, circular sources, and options."""
    return CliRunner().invoke(
        run.main,
        ["lines", "--config", str(config_path), str(manifest), *map(str, circulars_and_options)],
        input=standard_input,
    )


def invoke_quantities(config_path, manifest, *circulars_and_options, standard_input=None):
    """Run run quantities with its manifest, circular sources, and options."""
    return CliRunner().invoke(
        run.main,
        ["quantities", "--config", str(config_path), str(manifest), *map(str, circulars_and_options)],
        input=standard_input,
    )


def invoke_parse(config_path, manifest, *circulars_and_options, standard_input=None):
    """Run the full benchmark pipeline."""
    return CliRunner().invoke(
        run.main,
        ["parse", "--config", str(config_path), str(manifest), *map(str, circulars_and_options)],
        input=standard_input,
    )


def test_lines_writes_annotated_jsonl(config_path, tmp_path, monkeypatch):
    """Successful annotations are compact JSONL records on standard output."""
    paths = benchmark_paths(
        tmp_path,
        [2, 1],
        [circular_record(1, "First\nSecond")],
        [circular_record(2)],
    )
    monkeypatch.setattr(circulars, "annotate_lines_responses", lambda circular, **kwargs: annotated(circular))

    result = invoke_run(config_path, *paths)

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


def test_lines_accepts_a_single_circular_source(config_path, tmp_path, monkeypatch):
    """The variadic circular-source argument accepts one source file."""
    manifest, randomized, _ = benchmark_paths(tmp_path, [1], [circular_record(1)])
    monkeypatch.setattr(circulars, "annotate_lines_responses", lambda circular, **kwargs: annotated(circular))

    result = invoke_run(config_path, manifest, randomized)

    assert result.exit_code == 0
    assert [json.loads(line)["data"]["circularId"] for line in result.stdout.splitlines()] == [1]


def test_lines_emits_every_manifest_record_in_order(config_path, tmp_path, monkeypatch):
    """Every supplied manifest record is processed in order."""
    paths = benchmark_paths(
        tmp_path,
        [2, 1, 3],
        [circular_record(identifier) for identifier in [1, 2, 3]],
    )
    monkeypatch.setattr(circulars, "annotate_lines_responses", lambda circular, **kwargs: annotated(circular))

    result = invoke_run(config_path, *paths)

    assert result.exit_code == 0
    assert [json.loads(line)["data"]["circularId"] for line in result.stdout.splitlines()] == [2, 1, 3]


def test_lines_allows_duplicate_manifest_records_when_requested(config_path, tmp_path, monkeypatch):
    """Repeated manifest records run independently only with the opt-in flag."""
    manifest, randomized, _ = benchmark_paths(tmp_path, [1, 1], [circular_record(1)])
    calls = []

    def fake_annotation(circular):
        calls.append(circular.circularId)
        return annotated(circular)

    monkeypatch.setattr(circulars, "annotate_lines_responses", lambda circular, **kwargs: fake_annotation(circular))

    rejected = invoke_run(config_path, manifest, randomized)
    accepted = invoke_run(config_path, manifest, randomized, "--allow-duplicate")

    assert rejected.exit_code != 0
    assert "duplicate circularId 1" in rejected.output
    assert accepted.exit_code == 0
    assert calls == [1, 1]
    assert [json.loads(line)["data"]["circularId"] for line in accepted.stdout.splitlines()] == [1, 1]


def test_lines_reads_a_filtered_manifest_from_standard_input(config_path, tmp_path, monkeypatch):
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
        attempted.append(circular.circularId)
        return annotated(circular)

    monkeypatch.setattr(circulars, "annotate_lines_responses", lambda circular, **kwargs: fake_annotation(circular))

    result = invoke_run(config_path, "-", circulars_path, standard_input=manifest)

    assert result.exit_code == 0
    assert [json.loads(line)["data"]["circularId"] for line in result.stdout.splitlines()] == [3, 1]
    assert attempted == [3, 1]


def test_lines_requires_at_least_one_circular_source(config_path, tmp_path):
    """The variadic circular-source argument cannot be empty."""
    manifest, _, _ = benchmark_paths(tmp_path, [], [])

    result = CliRunner().invoke(run.main, ["lines", "--config", str(config_path), str(manifest)])

    assert result.exit_code != 0
    assert "Missing argument 'CIRCULARS...'" in result.output


def test_lines_requires_credentials_before_model_calls(config_path, tmp_path, monkeypatch):
    """Missing credentials are reported before starting model calls."""
    manifest, randomized, _ = benchmark_paths(tmp_path, [1], [circular_record(1)])
    monkeypatch.delenv("LLM_API_KEY")
    monkeypatch.setattr(circulars, "annotate_lines_responses", lambda *args, **kwargs: pytest.fail("no calls"))

    result = invoke_run(config_path, manifest, randomized)

    assert result.exit_code != 0
    assert "No API key provided." in result.output
    assert "export LLM_API_KEY=" in result.output
    assert result.stdout == ""


def test_lines_preserves_manifest_order_after_out_of_order_completions(config_path, tmp_path, monkeypatch):
    """A quick later request cannot overtake an earlier manifest record."""
    paths = benchmark_paths(tmp_path, [1, 2], [circular_record(1), circular_record(2)])
    first_may_finish = False
    completion_order = []

    def fake_annotation(circular):
        nonlocal first_may_finish
        if circular.circularId == 1:
            while not first_may_finish:
                time.sleep(0.001)
        else:
            first_may_finish = True
        completion_order.append(circular.circularId)
        return annotated(circular)

    monkeypatch.setattr(circulars, "annotate_lines_responses", lambda circular, **kwargs: fake_annotation(circular))

    result = invoke_run(config_path, *paths, "--batch-size", "2")

    assert result.exit_code == 0
    assert completion_order == [2, 1]
    assert [json.loads(line)["data"]["circularId"] for line in result.stdout.splitlines()] == [1, 2]


def test_lines_replenishes_the_pool_without_exceeding_batch_size(config_path, tmp_path, monkeypatch):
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
        started.append(circular.circularId)
        if circular.circularId == 1:
            while 3 not in started:
                await asyncio.sleep(0)
            first_finished = True
        elif circular.circularId == 3:
            third_started_before_first_finished = not first_finished
        else:
            await asyncio.sleep(0)
        active -= 1
        return function(circular, **kwargs)

    monkeypatch.setattr(run.asyncio, "to_thread", fake_to_thread)

    result = invoke_run(config_path, *paths, "--batch-size", "2")

    assert result.exit_code == 0
    assert started == [1, 2, 3, 4]
    assert third_started_before_first_finished
    assert maximum_active == 2


def test_lines_uses_default_and_custom_execution_options(config_path, tmp_path, monkeypatch):
    """The command passes default and explicit execution options to the runner."""
    paths = benchmark_paths(tmp_path, [1], [circular_record(1)])
    options = []

    async def fake_annotate(circulars, batch_size, **kwargs):
        options.append(batch_size)

    monkeypatch.setattr(run, "run_jobs", fake_annotate)

    default = invoke_run(config_path, *paths)
    custom = invoke_run(config_path, *paths, "--batch-size", "3")

    assert default.exit_code == 0
    assert custom.exit_code == 0
    assert options == [16, 3]


def test_lines_emits_null_for_failed_requests_and_monitors_stderr(config_path, tmp_path, monkeypatch):
    """Failed requests do not stop later requests or contaminate JSONL output."""
    paths = benchmark_paths(tmp_path, [1, 2, 3], [circular_record(identifier) for identifier in range(1, 4)])

    def fake_annotation(circular):
        if circular.circularId == 2:
            raise RuntimeError("request timed out")
        return annotated(circular)

    monkeypatch.setattr(circulars, "annotate_lines_responses", lambda circular, **kwargs: fake_annotation(circular))

    result = invoke_run(config_path, *paths)

    assert result.exit_code == 1
    assert [json.loads(line)["data"] for line in result.stdout.splitlines()] == [
        {"circularId": 1, "lines": [{"id": 0, "value": "One line", "kind": "other"}]},
        {"circularId": 2, "lines": None},
        {"circularId": 3, "lines": [{"id": 0, "value": "One line", "kind": "other"}]},
    ]
    assert "Failed circular 2 [lines]: request timed out" in result.stderr
    assert "Running 3 circulars with concurrency 16..." in result.stderr
    assert "Completed 3 circulars in" in result.stderr
    assert "2 succeeded, 1 failed." in result.stderr
    assert "Annotating" not in result.stdout
    assert "Failed circular" not in result.stdout
    assert "Completed" not in result.stdout


@pytest.mark.parametrize("batch_size", ["0", "-1", "not-a-number"])
def test_lines_rejects_invalid_batch_sizes(config_path, tmp_path, batch_size):
    """The batch size must be a positive integer."""
    paths = benchmark_paths(tmp_path, [1], [circular_record(1)])

    result = invoke_run(config_path, *paths, "--batch-size", batch_size)

    assert result.exit_code != 0
    assert "Invalid value for '--batch-size'" in result.output


def test_lines_rejects_malformed_duplicate_and_missing_input_records(config_path, tmp_path):
    """Input validation matches the existing benchmark JSONL commands."""
    manifest, randomized, curated = benchmark_paths(tmp_path, [1], [circular_record(1)])

    manifest.write_text("not json\n")
    malformed = invoke_run(config_path, manifest, randomized, curated)

    write_jsonl(manifest, [{}])
    missing_manifest_id = invoke_run(config_path, manifest, randomized, curated)

    write_jsonl(manifest, [{"circularId": 1}])
    write_jsonl(randomized, [{"circularId": 1}])
    missing_body = invoke_run(config_path, manifest, randomized, curated)

    write_jsonl(randomized, [{"circularId": 1, "body": "Missing fields"}])
    incomplete = invoke_run(config_path, manifest, randomized, curated)

    write_jsonl(randomized, [circular_record(1)])
    write_jsonl(curated, [circular_record(1)])
    duplicate = invoke_run(config_path, manifest, randomized, curated)

    write_jsonl(curated, [])
    write_jsonl(randomized, [circular_record(2)])
    missing = invoke_run(config_path, manifest, randomized, curated)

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


def test_quantities_reuse_validated_precomputed_lines(config_path, tmp_path, monkeypatch):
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
        circulars,
        "annotate_lines_responses",
        lambda circular, **kwargs: pytest.fail("precomputed lines should be used"),
    )
    monkeypatch.setattr(
        circulars, "extract_quantities", lambda circular, segments, **_context: captured.append(segments) or []
    )

    result = invoke_quantities(config_path, manifest, randomized, "--lines", lines_path)

    assert result.exit_code == 0
    assert [json.loads(line)["data"] for line in result.stdout.splitlines()] == [
        {
            "circularId": 1,
            "segments": [
                {"id": 0, "value": "First.", "kind": "other", "reference": [0, 6]},
                {"id": 1, "value": "Second.", "kind": "other", "reference": [7, 14]},
            ],
            "quantities": [],
        }
    ]
    assert [(segment.id, segment.value) for segment in captured[0]] == [(0, "First."), (1, "Second.")]
    assert [segment.kind for segment in captured[0]] == ["other", "other"]


def test_quantities_annotate_contextually_without_lines_file(config_path, tmp_path, monkeypatch):
    """Quantities obtain annotations contextually when no file is supplied."""
    manifest, randomized, _ = benchmark_paths(tmp_path, [1], [circular_record(1)])
    attempted = []

    def fake_annotation(circular):
        attempted.append(circular.circularId)
        return annotated(circular)

    monkeypatch.setattr(circulars, "annotate_lines_responses", lambda circular, **kwargs: fake_annotation(circular))
    monkeypatch.setattr(circulars, "extract_quantities", lambda circular, segments, **_context: [])

    result = invoke_quantities(config_path, manifest, randomized)

    assert result.exit_code == 0
    assert attempted == [1]
    assert [json.loads(line)["data"] for line in result.stdout.splitlines()] == [
        {
            "circularId": 1,
            "segments": [{"id": 0, "value": "One line", "kind": "other", "reference": [0, 8]}],
            "quantities": [],
        }
    ]


def test_quantities_serialize_flux_integration_windows(config_path, tmp_path, monkeypatch):
    """Benchmark quantity JSONL uses the current flux timing schema."""
    manifest, randomized, _ = benchmark_paths(tmp_path, [1], [circular_record(1, "A 10-second bin.")])
    interval = reported.TimeInterval(
        start=None,
        end=None,
        duration=reported.UnsignedNumericToken(text="10", segment_id=0),
        duration_unit=units.UnitTime.SECOND,
    )
    extracted = flux(0, integration_window=interval)
    monkeypatch.setattr(circulars, "annotate_lines_responses", lambda circular, **kwargs: annotated(circular))
    monkeypatch.setattr(circulars, "extract_quantities", lambda circular, segments, **_context: [extracted])

    result = invoke_quantities(config_path, manifest, randomized)

    assert result.exit_code == 0
    quantity = json.loads(result.stdout)["data"]["quantities"][0]
    assert quantity["integration_window"] == {
        "start": None,
        "end": None,
        "duration": {"text": "10", "segment_id": 0},
        "duration_unit": "second",
    }


def test_quantities_validate_all_lines_before_launching_requests(config_path, tmp_path, monkeypatch):
    """An invalid later annotation record prevents every quantity request."""
    manifest, randomized, _ = benchmark_paths(tmp_path, [1, 2], [circular_record(1), circular_record(2)])
    lines_path = tmp_path / "lines.jsonl"
    write_jsonl(
        lines_path,
        [
            {"circularId": 1, "lines": [{"id": 0, "value": "One line", "kind": "other"}]},
            {"circularId": 2, "lines": []},
        ],
    )
    monkeypatch.setattr(circulars, "extract_quantities", lambda *args, **kwargs: pytest.fail("no calls"))

    result = invoke_quantities(config_path, manifest, randomized, "--lines", lines_path)

    assert result.exit_code != 0
    assert "lines must annotate every body line" in result.output


@pytest.mark.parametrize(
    "content, message",
    [
        ("not json\n", "Could not read"),
        (json.dumps({"circularId": 1, "lines": []}) + "\n", "lines must annotate every body line"),
        (
            json.dumps({"circularId": 1, "lines": [{"id": 0, "value": "One line", "kind": "wrong"}]}) + "\n",
            "validation error",
        ),
    ],
)
def test_quantities_reject_malformed_incomplete_and_invalid_lines(config_path, tmp_path, content, message):
    """Malformed, incomplete, and invalid annotation files are rejected."""
    manifest, randomized, _ = benchmark_paths(tmp_path, [1], [circular_record(1)])
    lines_path = tmp_path / "lines.jsonl"
    lines_path.write_text(content)

    result = invoke_quantities(config_path, manifest, randomized, "--lines", lines_path)

    assert result.exit_code != 0
    assert message in result.output


def test_quantities_accept_missing_and_extra_annotations_but_reject_duplicates(config_path, tmp_path, monkeypatch):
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

    accepted = invoke_quantities(config_path, manifest, randomized, "--lines", lines_path)

    write_jsonl(lines_path, [{"circularId": 1, "lines": []}, {"circularId": 1, "lines": []}])
    duplicate = invoke_quantities(config_path, manifest, randomized, "--lines", lines_path)

    write_jsonl(lines_path, [{"circularId": 1, "lines": []}])
    missing = invoke_quantities(config_path, manifest, randomized, "--lines", lines_path)

    assert accepted.exit_code == 0
    assert [json.loads(line)["data"]["circularId"] for line in accepted.stdout.splitlines()] == [2]
    assert duplicate.exit_code != 0
    assert "duplicate circularId 1" in duplicate.output
    assert missing.exit_code == 0
    assert json.loads(missing.stdout)["data"]["quantities"] == []


def test_quantities_process_every_manifest_record_in_order(config_path, tmp_path, monkeypatch):
    """Every supplied manifest record is processed in order."""
    paths = benchmark_paths(
        tmp_path,
        [2, 1, 3],
        [circular_record(identifier) for identifier in [1, 2, 3]],
    )
    monkeypatch.setattr(circulars, "extract_quantities", lambda circular, segments, **_context: [])

    result = invoke_quantities(config_path, *paths)

    assert result.exit_code == 0
    assert [json.loads(line)["data"]["circularId"] for line in result.stdout.splitlines()] == [2, 1, 3]


def test_quantities_allow_duplicate_manifest_records_when_requested(config_path, tmp_path, monkeypatch):
    """Repeated manifest records reuse annotations but extract quantities independently."""
    manifest, randomized, _ = benchmark_paths(tmp_path, [1, 1], [circular_record(1)])
    lines_path = tmp_path / "lines.jsonl"
    write_jsonl(lines_path, [{"circularId": 1, "lines": [{"id": 0, "value": "One line", "kind": "other"}]}])
    calls = []
    monkeypatch.setattr(
        circulars, "extract_quantities", lambda circular, segments, **_context: calls.append(segments) or []
    )

    rejected = invoke_quantities(config_path, manifest, randomized, "--lines", lines_path)
    accepted = invoke_quantities(config_path, manifest, randomized, "--lines", lines_path, "--allow-duplicate")

    assert rejected.exit_code != 0
    assert "duplicate circularId 1" in rejected.output
    assert accepted.exit_code == 0
    assert len(calls) == 2
    assert [json.loads(line)["data"]["circularId"] for line in accepted.stdout.splitlines()] == [1, 1]


def test_quantities_read_a_filtered_manifest_from_standard_input(config_path, tmp_path, monkeypatch):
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

    result = invoke_quantities(config_path, "-", circulars_path, standard_input=manifest)

    assert result.exit_code == 0
    assert [json.loads(line)["data"]["circularId"] for line in result.stdout.splitlines()] == [3, 1]


def test_quantities_replenish_the_pool_without_exceeding_batch_size(config_path, tmp_path, monkeypatch):
    """A finished quantity request starts replacement work immediately."""
    manifest, randomized, _ = benchmark_paths(tmp_path, [1, 2, 3, 4], [circular_record(i) for i in range(1, 5)])
    active = 0
    maximum_active = 0
    first_finished = False
    third_started_before_first_finished = False
    started = []

    async def fake_to_thread(function, circular, **kwargs):
        nonlocal active, maximum_active, first_finished, third_started_before_first_finished
        active += 1
        maximum_active = max(maximum_active, active)
        started.append(circular.circularId)
        if circular.circularId == 1:
            while 3 not in started:
                await asyncio.sleep(0)
            first_finished = True
        elif circular.circularId == 3:
            third_started_before_first_finished = not first_finished
        else:
            await asyncio.sleep(0)
        active -= 1
        return function(circular, **kwargs)

    monkeypatch.setattr(circulars, "extract_quantities", lambda circular, segments, **kwargs: [])
    monkeypatch.setattr(run.asyncio, "to_thread", fake_to_thread)

    result = invoke_quantities(config_path, manifest, randomized, "--batch-size", "2")

    assert result.exit_code == 0
    assert started == [1, 2, 3, 4]
    assert third_started_before_first_finished
    assert maximum_active == 2
    assert [json.loads(line)["data"]["circularId"] for line in result.stdout.splitlines()] == [1, 2, 3, 4]


def test_quantities_preserve_order_and_continue_after_annotation_and_quantity_failures(
    config_path, tmp_path, monkeypatch
):
    """Failures are isolated and cannot reorder later quantity output."""
    manifest, randomized, _ = benchmark_paths(
        tmp_path,
        [1, 2, 3],
        [circular_record(1), circular_record(2, "Quantity failure"), circular_record(3)],
    )

    def fake_annotation(circular):
        if circular.circularId == 1:
            raise RuntimeError("annotation timed out")
        return annotated(circular)

    def fake_extract(circular, segments, **_context):
        if any(segment.value == "Quantity failure" for segment in segments):
            raise RuntimeError("quantity timed out")
        return []

    monkeypatch.setattr(circulars, "annotate_lines_responses", lambda circular, **kwargs: fake_annotation(circular))
    monkeypatch.setattr(circulars, "extract_quantities", fake_extract)

    result = invoke_quantities(config_path, manifest, randomized)

    assert result.exit_code == 1
    assert [json.loads(line)["data"] for line in result.stdout.splitlines()] == [
        {"circularId": 1, "segments": None, "quantities": None},
        {
            "circularId": 2,
            "segments": [{"id": 0, "value": "Quantity failure", "kind": "other", "reference": [0, 16]}],
            "quantities": None,
        },
        {
            "circularId": 3,
            "segments": [{"id": 0, "value": "One line", "kind": "other", "reference": [0, 8]}],
            "quantities": [],
        },
    ]
    assert "Failed circular 1 [lines]: annotation timed out" in result.stderr
    assert "Failed circular 2 [quantities]: quantity timed out" in result.stderr


def test_lines_does_not_require_a_quantity_model(config_path, tmp_path, monkeypatch):
    """Line-only jobs do not depend on quantity extraction configuration."""
    configuration = json.loads(config_path.read_text())
    del configuration["quantities"]
    config_path.write_text(json.dumps(configuration))
    paths = benchmark_paths(tmp_path, [1], [circular_record(1)])

    result = invoke_run(config_path, *paths)

    assert result.exit_code == 0
    assert json.loads(result.stdout)["data"]["lines"] is not None


def test_saved_lines_do_not_require_an_annotation_model(config_path, tmp_path, monkeypatch):
    """Saved annotations let quantity jobs skip annotation configuration."""
    configuration = json.loads(config_path.read_text())
    del configuration["lines"]
    config_path.write_text(json.dumps(configuration))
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
    monkeypatch.setattr(circulars, "annotate_lines_responses", lambda _: pytest.fail("Saved lines should be used"))
    monkeypatch.setattr(circulars, "extract_quantities", lambda circular, segments, **kwargs: [])

    result = invoke_quantities(config_path, *paths, "--lines", lines_path)

    assert result.exit_code == 0
    assert json.loads(result.stdout)["data"]["quantities"] == []


@pytest.mark.parametrize(
    ("command", "saved_lines", "missing"),
    [
        ("lines", False, "lines"),
        ("quantities", False, "lines"),
        ("quantities", False, "quantities"),
        ("quantities", True, "quantities"),
    ],
)
def test_jobs_require_models_for_their_active_stages(config_path, tmp_path, monkeypatch, command, saved_lines, missing):
    """The runner rejects missing configuration for a stage it will execute."""
    configuration = json.loads(config_path.read_text())
    del configuration[missing]
    config_path.write_text(json.dumps(configuration))
    paths = benchmark_paths(tmp_path, [1], [circular_record(1)])
    options = []
    if saved_lines:
        path = tmp_path / "lines.jsonl"
        path.write_text("")
        options = ["--lines", path]
    invoke = invoke_run if command == "lines" else invoke_quantities

    result = invoke(config_path, *paths, *options)

    assert result.exit_code != 0
    expected = "Line annotation" if missing == "lines" else "Quantity extraction"
    assert f"{expected} is not configured." in result.output
    assert result.stdout == ""


def test_empty_saved_lines_remain_a_successful_empty_result(config_path, tmp_path, monkeypatch):
    """Empty saved annotations are present data, not a request to annotate."""
    paths = benchmark_paths(tmp_path, [1], [circular_record(1, "")])
    lines_path = tmp_path / "lines.jsonl"
    write_jsonl(lines_path, [{"circularId": 1, "lines": []}])
    monkeypatch.setattr(circulars, "annotate_lines_responses", lambda _: pytest.fail("Saved lines should be used"))

    result = invoke_quantities(config_path, *paths, "--lines", lines_path)

    assert result.exit_code == 0
    assert json.loads(result.stdout)["data"] == {"circularId": 1, "segments": [], "quantities": []}


def test_quantity_records_retain_tables_excluded_from_requests(config_path, tmp_path, monkeypatch):
    """Display and review records keep segments omitted from the model input."""
    body = "\n".join(["row"] * 26)
    paths = benchmark_paths(tmp_path, [1], [circular_record(1, body)])
    lines_path = tmp_path / "lines.jsonl"
    write_jsonl(
        lines_path,
        [{"circularId": 1, "lines": [{"id": index, "value": "row", "kind": "table"} for index in range(26)]}],
    )
    captured = []
    monkeypatch.setattr(circulars.llm, "extract_quantities", lambda segments, **kwargs: captured.extend(segments) or [])

    result = invoke_quantities(config_path, *paths, "--lines", lines_path)

    assert result.exit_code == 0
    assert captured == []
    assert json.loads(result.stdout)["data"]["segments"] == [
        {"id": 0, "value": body, "kind": "table", "reference": [0, len(body)]}
    ]


def call_summary(*, stage="lines", success=True, response_id="response", error=None):
    """Return synthetic metadata independent of production model defaults."""
    from gcn_circular_parser import llm

    return llm.Meta(
        stage=stage,
        success=success,
        elapsed_seconds=1.25,
        response_id=response_id,
        url="https://example.invalid/v1/responses",
        settings=RequestSettings(api="responses", model="test", parameters={}),
        usage=llm.TokenUsage(input=100, output=20, cached_input=10),
        error=error,
    )


def test_lines_serializes_complete_call_summaries(config_path, tmp_path, monkeypatch):
    """Each callback retains settings, usage, and unknown values in the envelope."""

    paths = benchmark_paths(tmp_path, [1], [circular_record(1)])
    error = llm.ErrorInfo(
        phase=llm.CallPhase.PROCESSING,
        type="ModelOutputError",
        message="ModelOutputError: invalid annotations",
    )
    summaries = [call_summary(success=False, error=error), call_summary()]

    def annotate(circular, *, on_call, **kwargs):
        for summary in summaries:
            on_call(summary)
        return annotated(circular)

    monkeypatch.setattr(circulars, "annotate_lines_responses", annotate)
    result = invoke_run(config_path, *paths)

    assert result.exit_code == 0
    record = json.loads(result.stdout)
    assert set(record) == {"meta", "data"}
    assert record["meta"] == [{"stage": "lines", **summary.model_dump(mode="json")} for summary in summaries]
    assert record["meta"][0]["error"] == {
        "phase": "processing",
        "type": "ModelOutputError",
        "message": "ModelOutputError: invalid annotations",
    }
    assert record["data"]["circularId"] == 1


@pytest.mark.parametrize("failed_stage", [None, "lines", "quantities"])
def test_quantities_retains_call_history_on_success_or_failure(config_path, tmp_path, monkeypatch, failed_stage):
    """Failures retain all summaries collected before the result was lost."""
    paths = benchmark_paths(tmp_path, [1], [circular_record(1)])

    def record_call(stage, callback):
        callback(call_summary(stage=stage, success=stage != failed_stage))
        if stage == failed_stage:
            raise RuntimeError("failed request")

    def annotate(circular, *, on_call, **kwargs):
        record_call("lines", on_call)
        return annotated(circular)

    def extract(circular, segments, *, on_call, **kwargs):
        record_call("quantities", on_call)
        return []

    monkeypatch.setattr(circulars, "annotate_lines_responses", annotate)
    monkeypatch.setattr(circulars, "extract_quantities", extract)
    result = invoke_quantities(config_path, *paths)
    assert result.exit_code == int(failed_stage is not None)
    record = json.loads(result.stdout)
    stages = ["lines"] if failed_stage == "lines" else ["lines", "quantities"]
    assert [(call["stage"], call["success"]) for call in record["meta"]] == [
        (stage, stage != failed_stage) for stage in stages
    ]
    assert record["data"]["quantities"] == ([] if failed_stage is None else None)
    if failed_stage == "lines":
        assert record["data"]["segments"] is None
    else:
        assert record["data"]["segments"] is not None


def test_failed_line_job_keeps_its_summary(config_path, tmp_path, monkeypatch):
    """A failed annotation still reports its invocation cost."""
    paths = benchmark_paths(tmp_path, [1], [circular_record(1)])

    def annotate(circular, *, on_call, **kwargs):
        on_call(call_summary(success=False))
        raise RuntimeError("failed request")

    monkeypatch.setattr(circulars, "annotate_lines_responses", annotate)
    result = invoke_run(config_path, *paths)
    assert result.exit_code == 1
    record = json.loads(result.stdout)
    assert record["data"] == {"circularId": 1, "lines": None}
    assert record["meta"][0]["success"] is False


@pytest.mark.parametrize("enveloped", [False, True])
def test_saved_lines_record_only_new_calls(config_path, tmp_path, monkeypatch, enveloped):
    """Reusing either annotation format does not charge historical calls again."""
    paths = benchmark_paths(tmp_path, [1], [circular_record(1)])
    path = tmp_path / "lines.jsonl"
    data = {"circularId": 1, "lines": [{"id": 0, "value": "One line", "kind": "other"}]}
    write_jsonl(path, [{"meta": [{"stage": "lines"}], "data": data} if enveloped else data])

    def extract(circular, segments, *, on_call, **kwargs):
        on_call(call_summary(stage="quantities"))
        return []

    monkeypatch.setattr(circulars, "extract_quantities", extract)
    result = invoke_quantities(config_path, *paths, "--lines", path)
    assert result.exit_code == 0
    assert [call["stage"] for call in json.loads(result.stdout)["meta"]] == ["quantities"]


@pytest.mark.parametrize("command", [invoke_run, invoke_quantities])
def test_empty_circular_has_no_calls(config_path, tmp_path, command):
    """An empty body needs no model invocation in either pipeline."""
    paths = benchmark_paths(tmp_path, [1], [circular_record(1, "")])
    result = command(config_path, *paths)
    assert result.exit_code == 0
    assert json.loads(result.stdout)["meta"] == []


def test_concurrent_duplicate_jobs_keep_separate_summaries(config_path, tmp_path, monkeypatch):
    """Metadata follows each manifest occurrence despite out-of-order completion."""
    paths = benchmark_paths(tmp_path, [1, 1, 2], [circular_record(1), circular_record(2)])
    started = 0
    completion_order = []

    async def fake_to_thread(function, circular, *, data, on_call):
        nonlocal started
        occurrence = started
        started += 1
        await asyncio.sleep(0.02 if occurrence == 0 else 0)
        on_call("lines", call_summary(response_id=str(occurrence)))
        completion_order.append(occurrence)
        return function(circular, data, on_call)

    monkeypatch.setattr(run.asyncio, "to_thread", fake_to_thread)
    result = invoke_run(config_path, *paths, "--allow-duplicate", "--batch-size", 3)
    assert result.exit_code == 0
    records = [json.loads(line) for line in result.stdout.splitlines()]
    assert completion_order[-1] == 0
    assert [record["data"]["circularId"] for record in records] == [1, 1, 2]
    assert [[call["response_id"] for call in record["meta"]] for record in records] == [["0"], ["1"], ["2"]]


@pytest.mark.parametrize("command", [invoke_run, invoke_quantities])
def test_runner_keeps_both_annotation_attempts(config_path, tmp_path, monkeypatch, command):
    """Both benchmark commands repair annotation and retain its call history."""
    configuration = json.loads(config_path.read_text())
    for stage in ("lines", "quantities"):
        configuration[stage].append({"api": "responses", "model": "repair-model", "parameters": {}})
    config_path.write_text(json.dumps(configuration))
    paths = benchmark_paths(tmp_path, [1], [circular_record(1)])
    attempts = []

    def annotate(circular, *, settings=None, on_call, **kwargs):
        attempts.append(settings)
        success = len(attempts) == 2
        meta = call_summary(success=success)
        on_call(meta.model_copy(update={"settings": settings or meta.settings}))
        if not success:
            raise llm.ModelOutputError("Bad annotation")
        return annotated(circular)

    monkeypatch.setattr(circulars, "annotate_lines_responses", annotate)
    monkeypatch.setattr(circulars, "extract_quantities", lambda circular, segments, **kwargs: [])
    result = command(config_path, *paths)

    assert result.exit_code == 0, result.exception
    record = json.loads(result.stdout)
    assert [(call["stage"], call["success"]) for call in record["meta"]] == [("lines", False), ("lines", True)]
    assert record["meta"][1]["settings"]["model"] == "repair-model"
    assert record["data"]["lines" if command is invoke_run else "quantities"] is not None


@pytest.mark.parametrize("repair_succeeds", [True, False])
def test_runner_repairs_quantities_from_saved_lines(config_path, tmp_path, monkeypatch, repair_succeeds):
    """Saved annotations skip the model while both extraction attempts persist."""
    configuration = json.loads(config_path.read_text())
    for stage in ("lines", "quantities"):
        configuration[stage].append({"api": "responses", "model": "repair-model", "parameters": {}})
    config_path.write_text(json.dumps(configuration))
    paths = benchmark_paths(tmp_path, [1], [circular_record(1)])
    lines_path = tmp_path / "lines.jsonl"
    write_jsonl(lines_path, [{"circularId": 1, "lines": [{"id": 0, "value": "One line", "kind": "other"}]}])
    attempts = []

    def extract(circular, segments, *, settings=None, on_call, **kwargs):
        attempts.append(segments)
        success = len(attempts) == 2 and repair_succeeds
        meta = call_summary(stage="quantities", success=success)
        on_call(meta.model_copy(update={"settings": settings or meta.settings}))
        if not success:
            raise llm.ModelOutputError("Bad quantity")
        return []

    monkeypatch.setattr(circulars, "annotate_lines_responses", lambda *args, **kwargs: pytest.fail("Use saved lines"))
    monkeypatch.setattr(circulars, "extract_quantities", extract)
    result = invoke_quantities(config_path, *paths, "--lines", lines_path)

    assert result.exit_code == int(not repair_succeeds), result.exception
    record = json.loads(result.stdout)
    assert [(call["stage"], call["success"]) for call in record["meta"]] == [
        ("quantities", False),
        ("quantities", repair_succeeds),
    ]
    assert record["meta"][1]["settings"]["model"] == "repair-model"
    assert record["data"]["quantities"] == ([] if repair_succeeds else None)
    assert len(attempts) == 2
    assert attempts[0] is attempts[1]


@pytest.fixture
def parse_stages(monkeypatch):
    """Provide model stages with realistic quantities and per-call metadata."""
    quantity = redshift(0)
    claim = claims.Claim[reported.Quantity](
        subject=claims.Subject(id="source", aliases=["Example"], citations=[123]),
        propositions=[claims.Proposition(statement=claims.Class(name=claims.SciClass.GRB))],
        quantities=[quantity],
    )
    stages = SimpleNamespace(quantities=[quantity], extracted=[claim], calls=[], fail_at=None)

    def record(stage, on_call):
        stages.calls.append(stage)
        on_call(call_summary(stage=stage, success=stage != stages.fail_at, response_id=stage))
        if stage == stages.fail_at:
            raise RuntimeError(f"{stage} failed")

    def annotate(circular, *, on_call, **kwargs):
        record("lines", on_call)
        return annotated(circular)

    def extract_quantities(circular, segments, *, on_call, **kwargs):
        record("quantities", on_call)
        return stages.quantities

    def extract_claims(circular, segments, quantities, *, on_call, **kwargs):
        record("claims", on_call)
        return stages.extracted

    monkeypatch.setattr(circulars, "annotate_lines_responses", annotate)
    monkeypatch.setattr(circulars, "extract_quantities", extract_quantities)
    monkeypatch.setattr(circulars, "extract_claims", extract_claims)
    return stages


def saved_extraction(identifier=1, body="z = 0.1."):
    """Return one reusable reported extraction with source-backed segments."""
    return {
        "circularId": identifier,
        "segments": [{"id": 0, "value": body, "kind": "other", "reference": [0, len(body)]}],
        "quantities": [redshift(0).model_dump(mode="json")],
    }


def test_parse_runs_each_stage_once_and_matches_parser(config_path, tmp_path, parse_stages):
    """The benchmark includes stages and the canonical core parsed result."""
    paths = benchmark_paths(tmp_path, [1], [circular_record(1, "z = 0.1.")])

    result = invoke_parse(config_path, *paths)

    assert result.exit_code == 0, result.exception
    assert parse_stages.calls == ["lines", "quantities", "claims"]
    record = json.loads(result.stdout)
    assert set(record) == {"meta", "data"}
    data = record["data"]
    assert set(data) == {"circularId", "segments", "quantities", "claims", "parsed"}
    assert data["segments"] == saved_extraction()["segments"]
    assert data["quantities"] == saved_extraction()["quantities"]
    assert data["claims"][0] == {
        "subject": {"id": "source", "aliases": ["Example"], "citations": [123]},
        "propositions": [{"statement": {"kind": "class", "name": "grb"}, "qualifier": "asserted"}],
        "quantities": [0],
    }
    assert [call["stage"] for call in record["meta"]] == ["lines", "quantities", "claims"]
    parser = run.load_parser(config_path, lines=True, quantities=True, claims=True)
    expected = parser.parse(circulars.Circular.model_validate(circular_record(1, "z = 0.1.")))
    assert data["parsed"] == json.loads(expected.to_json())
    assert data["parsed"]["claims"][0]["quantities"][0]["reference"] == [[0, 8]]


def test_parse_resolves_year_from_publication_date(config_path, tmp_path, parse_stages):
    paths = benchmark_paths(tmp_path, [1], [circular_record(1)])
    quantity = event_time(0)
    quantity.value.date.year.text = "26"
    parse_stages.quantities = [quantity]
    parse_stages.extracted = [
        claims.Claim[reported.Quantity](subject=claims.Subject(id="burst"), propositions=[], quantities=[quantity])
    ]

    result = invoke_parse(config_path, *paths)

    assert result.exit_code == 0, result.exception
    quantity = json.loads(result.stdout)["data"]["parsed"]["claims"][0]["quantities"][0]
    assert quantity["value"]["year"] == 2026


def test_indexed_claims_preserve_associations_and_use_first_equal_quantity():
    """Indices keep association order and leave unassigned quantities alone."""
    quantities = [redshift(0), redshift(0, "0.2"), redshift(0), redshift(0, "0.3")]
    subject = claims.Subject(id="source")
    source = [
        claims.Claim[reported.Quantity](
            subject=subject, propositions=[], quantities=[quantities[1], quantities[2].model_copy(), quantities[1]]
        ),
        claims.Claim[reported.Quantity](
            subject=claims.Subject(id="other"), propositions=[], quantities=[quantities[0]]
        ),
        claims.Claim[reported.Quantity](subject=claims.Subject(id="empty"), propositions=[]),
    ]

    result = run.indexed_claims(source, quantities)

    assert [claim.quantities for claim in result] == [(1, 0, 1), (0,), ()]
    assert result[0].subject is subject
    assert len(quantities) == 4
    assert source[0].quantities[0] is quantities[1]


def test_indexed_claims_reject_quantities_absent_from_extraction():
    claim = claims.Claim[reported.Quantity](
        subject=claims.Subject(id="source"), propositions=[], quantities=[redshift(0)]
    )
    with pytest.raises(ValueError):
        run.indexed_claims([claim], [])


@pytest.mark.parametrize("failed_stage", ["lines", "quantities", "claims", "normalize", "serialize"])
def test_parse_keeps_completed_stages_on_failure(config_path, tmp_path, monkeypatch, parse_stages, failed_stage):
    """A later failure retains earlier stage data and every attempted call."""
    paths = benchmark_paths(tmp_path, [1], [circular_record(1, "z = 0.1.")])
    parse_stages.fail_at = failed_stage

    def fail(*args, **kwargs):
        raise ValueError(f"{failed_stage} failed")

    if failed_stage == "normalize":
        monkeypatch.setattr(normalized, "normalize_claims", fail)
    elif failed_stage == "serialize":
        monkeypatch.setattr(run.Parsed, "to_json", fail)

    result = invoke_parse(config_path, *paths)

    assert result.exit_code == 1, result.exception
    record = json.loads(result.stdout)
    data = record["data"]
    completed = {
        "lines": [],
        "quantities": ["segments"],
        "claims": ["segments", "quantities"],
        "normalize": ["segments", "quantities", "claims"],
        "serialize": ["segments", "quantities", "claims"],
    }[failed_stage]
    assert [key for key in ("segments", "quantities", "claims", "parsed") if data[key] is not None] == completed
    attempted = ["lines", "quantities", "claims"]
    if failed_stage in attempted:
        attempted = attempted[: attempted.index(failed_stage) + 1]
    assert [call["stage"] for call in record["meta"]] == attempted
    assert record["meta"][-1]["success"] == (failed_stage not in attempted)
    stage = "normalization" if failed_stage in ("normalize", "serialize") else failed_stage
    assert f"Failed circular 1 [{stage}]: {failed_stage} failed" in result.stderr
    assert "0 succeeded, 1 failed." in result.stderr


def test_parse_continues_after_failed_circular(config_path, tmp_path, monkeypatch, parse_stages):
    paths = benchmark_paths(tmp_path, [1, 2], [circular_record(1), circular_record(2)])
    extract = circulars.extract_claims

    def sometimes_fail(circular, *args, **kwargs):
        if circular.circularId == 1:
            raise RuntimeError("bad claims")
        return extract(circular, *args, **kwargs)

    monkeypatch.setattr(circulars, "extract_claims", sometimes_fail)

    result = invoke_parse(config_path, *paths)

    assert result.exit_code == 1, result.exception
    records = [json.loads(line)["data"] for line in result.stdout.splitlines()]
    assert [record["circularId"] for record in records] == [1, 2]
    assert records[0]["parsed"] is None
    assert records[1]["parsed"] is not None
    assert "1 succeeded, 1 failed." in result.stderr


def test_parse_without_claims_has_a_successful_empty_parsed_result(config_path, tmp_path, parse_stages):
    paths = benchmark_paths(tmp_path, [1], [circular_record(1)])
    parse_stages.extracted = []

    result = invoke_parse(config_path, *paths)

    assert result.exit_code == 0, result.exception
    data = json.loads(result.stdout)["data"]
    assert data["quantities"] == [quantity.model_dump(mode="json") for quantity in parse_stages.quantities]
    assert data["claims"] == []
    assert data["parsed"] == {"claims": []}
    assert "1 succeeded, 0 failed." in result.stderr


def test_parse_empty_circular_needs_no_model_calls(config_path, tmp_path, monkeypatch):
    paths = benchmark_paths(tmp_path, [1], [circular_record(1, "")])
    monkeypatch.setattr(circulars, "annotate_lines_responses", lambda circular, **kwargs: [])

    result = invoke_parse(config_path, *paths)

    assert result.exit_code == 0, result.exception
    assert json.loads(result.stdout) == {
        "meta": [],
        "data": {"circularId": 1, "segments": [], "quantities": [], "claims": [], "parsed": {"claims": []}},
    }


@pytest.mark.parametrize("enveloped", [False, True])
def test_parse_reuses_saved_quantities_and_records_only_new_calls(config_path, tmp_path, parse_stages, enveloped):
    paths = benchmark_paths(tmp_path, [1], [circular_record(1, "z = 0.1.")])
    path = tmp_path / "quantities.jsonl"
    data = saved_extraction()
    data.update(claims="ignored", parsed="ignored")
    record = {"meta": [{"stage": "old call"}], "data": data} if enveloped else data
    write_jsonl(path, [record, saved_extraction(99)])
    configuration = json.loads(config_path.read_text())
    del configuration["lines"], configuration["quantities"]
    config_path.write_text(json.dumps(configuration))

    result = invoke_parse(config_path, *paths, "--quantities", path)

    assert result.exit_code == 0, result.exception
    assert parse_stages.calls == ["claims"]
    record = json.loads(result.stdout)
    assert [call["stage"] for call in record["meta"]] == ["claims"]
    assert record["data"]["segments"] == data["segments"]
    assert record["data"]["quantities"] == data["quantities"]
    assert record["data"]["parsed"] is not None


@pytest.mark.parametrize("enveloped", [False, True])
@pytest.mark.parametrize("payload", [None, [{}]], ids=["failed", "invalid"])
def test_parse_reuses_quantities_despite_unselected_invalid_extractions(
    config_path, tmp_path, parse_stages, enveloped, payload
):
    """Unselected failures do not prevent retrying claims from saved results."""
    paths = benchmark_paths(tmp_path, [1], [circular_record(1, "z = 0.1.")])
    path = tmp_path / "quantities.jsonl"
    records = [
        {"circularId": 2, "segments": payload, "quantities": payload},
        saved_extraction(),
    ]
    write_jsonl(path, [{"meta": [], "data": record} if enveloped else record for record in records])

    result = invoke_parse(config_path, *paths, "--quantities", path)

    assert result.exit_code == 0, result.exception
    assert parse_stages.calls == ["claims"]
    data = json.loads(result.stdout)["data"]
    assert data["circularId"] == 1
    assert data["parsed"] is not None


def test_parse_output_can_be_reused_as_saved_quantities(config_path, tmp_path, parse_stages):
    paths = benchmark_paths(tmp_path, [1], [circular_record(1, "z = 0.1.")])
    first = invoke_parse(config_path, *paths)
    assert first.exit_code == 0, first.exception
    path = tmp_path / "parsed.jsonl"
    path.write_text(first.stdout)
    parse_stages.calls.clear()

    second = invoke_parse(config_path, *paths, "--quantities", path)

    assert second.exit_code == 0, second.exception
    assert parse_stages.calls == ["claims"]
    assert json.loads(first.stdout)["data"] == json.loads(second.stdout)["data"]
    assert [call["stage"] for call in json.loads(second.stdout)["meta"]] == ["claims"]


def test_parse_reuses_saved_lines_without_annotation_configuration(config_path, tmp_path, parse_stages):
    paths = benchmark_paths(tmp_path, [1], [circular_record(1, "z = 0.1.")])
    path = tmp_path / "lines.jsonl"
    write_jsonl(
        path, [{"meta": [], "data": {"circularId": 1, "lines": [{"id": 0, "value": "z = 0.1.", "kind": "other"}]}}]
    )
    configuration = json.loads(config_path.read_text())
    del configuration["lines"]
    config_path.write_text(json.dumps(configuration))

    result = invoke_parse(config_path, *paths, "--lines", path)

    assert result.exit_code == 0, result.exception
    assert parse_stages.calls == ["quantities", "claims"]
    assert [call["stage"] for call in json.loads(result.stdout)["meta"]] == ["quantities", "claims"]
    assert json.loads(result.stdout)["data"]["parsed"] is not None


def test_parse_rejects_conflicting_saved_inputs(config_path, tmp_path):
    paths = benchmark_paths(tmp_path, [1], [circular_record(1)])
    path = tmp_path / "saved.jsonl"
    path.write_text("")

    result = invoke_parse(config_path, *paths, "--lines", path, "--quantities", path)

    assert result.exit_code == 2
    assert "--lines and --quantities are mutually exclusive" in result.stderr
    assert result.stdout == ""


@pytest.mark.parametrize(
    ("saved", "missing"),
    [
        (None, "lines"),
        (None, "quantities"),
        (None, "claims"),
        ("lines", "quantities"),
        ("lines", "claims"),
        ("quantities", "claims"),
    ],
)
def test_parse_requires_configuration_for_active_stages(config_path, tmp_path, saved, missing):
    paths = benchmark_paths(tmp_path, [1], [circular_record(1)])
    configuration = json.loads(config_path.read_text())
    del configuration[missing]
    config_path.write_text(json.dumps(configuration))
    path = tmp_path / "saved.jsonl"
    path.write_text("")
    options = [f"--{saved}", path] if saved else []

    result = invoke_parse(config_path, *paths, *options)

    assert result.exit_code != 0
    expected = {"lines": "Line annotation", "quantities": "Quantity extraction", "claims": "Claims extraction"}
    assert f"{expected[missing]} is not configured." in result.stderr
    assert result.stdout == ""


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("segments", None, "saved quantities require segments"),
        ("segments", {}, "segments must be a list"),
        ("quantities", [{}], "validation error"),
        ("segments", [{"id": True, "value": "z = 0.1.", "kind": "other", "reference": [0, 8]}], "validation error"),
        ("segments", [{"id": 0, "value": "wrong", "kind": "other", "reference": [0, 8]}], "match the original body"),
        (
            "segments",
            [{"id": 0, "value": "z = 0.1.", "kind": "other", "reference": [-1, 8]}],
            "match the original body",
        ),
        (
            "segments",
            [{"id": 0, "value": "z = 0.1.", "kind": "other", "reference": [0, 99]}],
            "match the original body",
        ),
        (
            "segments",
            [
                {"id": 0, "value": "z = ", "kind": "other", "reference": [0, 4]},
                {"id": 0, "value": "0.1.", "kind": "other", "reference": [4, 8]},
            ],
            "duplicate segment ID",
        ),
        (
            "segments",
            [
                {"id": 0, "value": "0.1.", "kind": "other", "reference": [4, 8]},
                {"id": 1, "value": "z = ", "kind": "other", "reference": [0, 4]},
            ],
            "must be ordered",
        ),
        (
            "segments",
            [
                {"id": 0, "value": "z = 0.1.", "kind": "other", "reference": [0, 8]},
                {"id": 1, "value": "0.1.", "kind": "other", "reference": [4, 8]},
            ],
            "non-overlapping",
        ),
        ("quantities", [redshift(9).model_dump(mode="json")], "unknown segment IDs: [9]"),
    ],
)
def test_parse_validates_all_saved_quantities_before_model_calls(
    config_path, tmp_path, parse_stages, field, value, message
):
    paths = benchmark_paths(tmp_path, [1, 2], [circular_record(i, "z = 0.1.") for i in (1, 2)])
    path = tmp_path / "quantities.jsonl"
    invalid = saved_extraction(2)
    invalid[field] = value
    write_jsonl(path, [saved_extraction(), invalid])

    result = invoke_parse(config_path, *paths, "--quantities", path)

    assert result.exit_code != 0
    assert f"Could not read {path}:2:" in result.stderr
    assert message in result.stderr
    assert parse_stages.calls == []
    assert result.stdout == ""


def test_parse_rejects_duplicate_saved_ids(config_path, tmp_path, parse_stages):
    records = [saved_extraction(), saved_extraction()]
    paths = benchmark_paths(tmp_path, [1], [circular_record(1, "z = 0.1.")])
    path = tmp_path / "quantities.jsonl"
    write_jsonl(path, records)

    result = invoke_parse(config_path, *paths, "--quantities", path)

    assert result.exit_code != 0
    assert "duplicate circularId 1" in result.stderr
    assert parse_stages.calls == []


def test_parse_validates_saved_lines_before_model_calls(config_path, tmp_path, parse_stages):
    paths = benchmark_paths(tmp_path, [1], [circular_record(1)])
    path = tmp_path / "lines.jsonl"
    write_jsonl(path, [{"circularId": 1, "lines": []}])

    result = invoke_parse(config_path, *paths, "--lines", path)

    assert result.exit_code != 0
    assert "lines must annotate every body line" in result.stderr
    assert parse_stages.calls == []


def test_parse_accepts_empty_saved_quantities_as_present_data(config_path, tmp_path, monkeypatch, parse_stages):
    paths = benchmark_paths(tmp_path, [1], [circular_record(1, "")])
    path = tmp_path / "quantities.jsonl"
    write_jsonl(path, [{"circularId": 1, "segments": [], "quantities": []}])
    received = []

    def extract(circular, segments, quantities, **kwargs):
        received.append((segments, quantities))
        return []

    monkeypatch.setattr(circulars, "extract_claims", extract)

    result = invoke_parse(config_path, *paths, "--quantities", path)

    assert result.exit_code == 0, result.exception
    assert received == []
    assert parse_stages.calls == []
    assert json.loads(result.stdout)["data"] == {
        "circularId": 1,
        "segments": [],
        "quantities": [],
        "claims": [],
        "parsed": {"claims": []},
    }


def test_parse_retries_claims_without_repeating_earlier_stages(config_path, tmp_path, monkeypatch, parse_stages):
    configuration = json.loads(config_path.read_text())
    configuration["claims"].append(configuration["claims"][0])
    config_path.write_text(json.dumps(configuration))
    paths = benchmark_paths(tmp_path, [1], [circular_record(1)])
    attempts = []

    def extract(circular, segments, quantities, *, on_call, **kwargs):
        attempts.append((segments, quantities))
        on_call(call_summary(stage="claims", success=len(attempts) == 2))
        if len(attempts) == 1:
            raise llm.ModelOutputError("Bad claims")
        return parse_stages.extracted

    monkeypatch.setattr(circulars, "extract_claims", extract)

    result = invoke_parse(config_path, *paths)

    assert result.exit_code == 0, result.exception
    assert parse_stages.calls == ["lines", "quantities"]
    record = json.loads(result.stdout)
    assert [(call["stage"], call["success"]) for call in record["meta"]] == [
        ("lines", True),
        ("quantities", True),
        ("claims", False),
        ("claims", True),
    ]
    assert attempts[0][0] is attempts[1][0]
    assert attempts[0][1] is attempts[1][1]
    assert record["data"]["parsed"] is not None


def test_parse_bounds_concurrency_and_keeps_duplicate_jobs_separate(config_path, tmp_path, monkeypatch, parse_stages):
    """Finished jobs replenish the pool while output waits for manifest order."""
    paths = benchmark_paths(tmp_path, [1, 1, 2, 3], [circular_record(i) for i in (1, 2, 3)])
    started = []
    finished = []
    active = 0
    maximum = 0

    async def to_thread(function, circular, *, data, on_call):
        nonlocal active, maximum
        occurrence = len(started)
        started.append(occurrence)
        active += 1
        maximum = max(maximum, active)
        if occurrence == 0:
            while 2 not in finished:
                await asyncio.sleep(0)
        else:
            await asyncio.sleep(0)
        on_call("lines", call_summary(response_id=str(occurrence)))
        function(circular, data, on_call)
        active -= 1
        finished.append(occurrence)

    monkeypatch.setattr(run.asyncio, "to_thread", to_thread)

    result = invoke_parse(config_path, *paths, "--allow-duplicate", "--batch-size", 2)

    assert result.exit_code == 0, result.exception
    records = [json.loads(line) for line in result.stdout.splitlines()]
    assert maximum == 2
    assert finished.index(2) < finished.index(0)
    assert [record["data"]["circularId"] for record in records] == [1, 1, 2, 3]
    assert [record["meta"][0]["response_id"] for record in records] == ["0", "1", "2", "3"]
    assert all(record["data"]["parsed"] is not None for record in records)


def test_parse_accepts_stdin_manifest(config_path, tmp_path, parse_stages):
    path = tmp_path / "circulars.jsonl"
    write_jsonl(path, [circular_record(1), circular_record(2)])

    result = invoke_parse(config_path, "-", path, standard_input='{"circularId":2}\n{"circularId":1}\n')

    assert result.exit_code == 0, result.exception
    assert [json.loads(line)["data"]["circularId"] for line in result.stdout.splitlines()] == [2, 1]


@pytest.mark.parametrize("batch_size", ["0", "-1", "invalid"])
def test_parse_requires_positive_batch_size(config_path, tmp_path, batch_size):
    paths = benchmark_paths(tmp_path, [], [])

    result = invoke_parse(config_path, *paths, "--batch-size", batch_size)

    assert result.exit_code == 2
    assert result.stdout == ""


def test_parse_uses_default_and_explicit_batch_size(config_path, tmp_path, monkeypatch):
    paths = benchmark_paths(tmp_path, [], [])
    sizes = []

    async def parse(circulars, batch_size, **kwargs):
        sizes.append(batch_size)

    monkeypatch.setattr(run, "run_jobs", parse)

    default = invoke_parse(config_path, *paths)
    custom = invoke_parse(config_path, *paths, "--batch-size", 3)

    assert default.exit_code == custom.exit_code == 0
    assert sizes == [16, 3]


def checkpoint_records(path):
    """Read durable result envelopes from a checkpoint."""
    return [json.loads(line) for line in path.read_text().splitlines()]


@pytest.mark.parametrize("command", [invoke_run, invoke_quantities, invoke_parse])
def test_output_creates_file_and_runs_full_manifest(config_path, tmp_path, parse_stages, command):
    paths = benchmark_paths(tmp_path, [2, 1], [circular_record(i, "z = 0.1.") for i in (1, 2)])
    output = tmp_path / "results.jsonl"

    result = command(config_path, *paths, "--output", output)

    assert result.exit_code == 0, result.exception
    assert result.stdout == ""
    records = checkpoint_records(output)
    assert [record["data"]["circularId"] for record in records] == [2, 1]
    expected = {invoke_run: 2, invoke_quantities: 4, invoke_parse: 6}[command]
    assert len(parse_stages.calls) == expected
    assert "Selected 2: 0 complete, 0 partial, 2 missing." in result.stderr
    assert "Completed: 0 skipped, 2 succeeded, 0 failed." in result.stderr


@pytest.mark.parametrize(
    ("command", "data"),
    [
        (invoke_run, {"lines": []}),
        (invoke_quantities, {"segments": [], "quantities": []}),
        (invoke_parse, {"parsed": {"claims": []}}),
    ],
)
def test_output_skips_completed_empty_results_without_loading_config(
    config_path, tmp_path, monkeypatch, parse_stages, command, data
):
    paths = benchmark_paths(tmp_path, [1], [circular_record(1, "")])
    output = tmp_path / "results.jsonl"
    historical = {"stage": "previous", "unknown_historical_field": 1}
    record = {"meta": [historical], "data": {"circularId": 1, **data}}
    write_jsonl(output, [record])
    config_path.write_text("invalid config is irrelevant to completed results")
    monkeypatch.delenv("LLM_API_KEY")

    result = command(config_path, *paths, "--output", output)

    assert result.exit_code == 0, result.exception
    assert parse_stages.calls == []
    assert checkpoint_records(output) == [record]
    assert "Completed: 1 skipped, 0 succeeded, 0 failed." in result.stderr
    assert "Running 0 circulars" in result.stderr


@pytest.mark.parametrize("command", [invoke_run, invoke_quantities, invoke_parse])
def test_output_extends_manifest_and_retries_only_incomplete_results(config_path, tmp_path, parse_stages, command):
    paths = benchmark_paths(tmp_path, [1, 2], [circular_record(i, "z = 0.1.") for i in (1, 2, 3)])
    output = tmp_path / "results.jsonl"
    first = command(config_path, *paths, "--output", output)
    assert first.exit_code == 0, first.exception
    records = checkpoint_records(output)
    field = {invoke_run: "lines", invoke_quantities: "quantities", invoke_parse: "parsed"}[command]
    records[0]["data"][field] = None
    write_jsonl(output, records)
    write_jsonl(paths[0], [{"circularId": i} for i in (2, 3, 1)])
    parse_stages.calls.clear()

    result = command(config_path, *paths, "--output", output)

    assert result.exit_code == 0, result.exception
    assert [record["data"]["circularId"] for record in checkpoint_records(output)] == [2, 3, 1]
    expected = {
        invoke_run: ["lines", "lines"],
        invoke_quantities: ["lines", "quantities", "quantities"],
        invoke_parse: ["lines", "quantities", "claims"],
    }[command]
    assert sorted(parse_stages.calls) == sorted(expected)
    assert "Selected 3: 1 complete, 1 partial, 1 missing." in result.stderr
    assert "Completed: 1 skipped, 2 succeeded, 0 failed." in result.stderr


@pytest.mark.parametrize(
    ("command", "fields", "expected"),
    [
        (invoke_quantities, ["segments"], ["quantities"]),
        (invoke_parse, ["segments"], ["quantities", "claims"]),
        (invoke_parse, ["segments", "quantities"], ["claims"]),
        (invoke_parse, ["segments", "quantities", "claims"], []),
    ],
)
def test_output_resumes_at_missing_stage(config_path, tmp_path, monkeypatch, parse_stages, command, fields, expected):
    paths = benchmark_paths(tmp_path, [1], [circular_record(1, "z = 0.1.")])
    output = tmp_path / "results.jsonl"
    data = saved_extraction()
    data["claims"] = [
        claim.model_dump(mode="json") for claim in run.indexed_claims(parse_stages.extracted, parse_stages.quantities)
    ]
    write_jsonl(output, [{"circularId": 1, **{field: data[field] for field in fields}}])
    configuration = json.loads(config_path.read_text())
    for stage in ("lines", "quantities", "claims"):
        if stage not in expected:
            configuration.pop(stage)
    config_path.write_text(json.dumps(configuration))
    if not expected:
        monkeypatch.delenv("LLM_API_KEY")

    result = command(config_path, *paths, "--output", output)

    assert result.exit_code == 0, result.exception
    assert parse_stages.calls == expected
    record = checkpoint_records(output)[0]
    assert [call["stage"] for call in record["meta"]] == expected
    if command is invoke_parse:
        assert record["data"]["parsed"]["claims"][0]["quantities"][0]["value"] == "0.1"


def test_output_restores_saved_claim_association_order(config_path, tmp_path, monkeypatch, parse_stages):
    paths = benchmark_paths(tmp_path, [1], [circular_record(1, "z = 0.1 and 0.2.")])
    output = tmp_path / "results.jsonl"
    data = saved_extraction(body="z = 0.1 and 0.2.")
    data["quantities"].append(redshift(0, "0.2").model_dump(mode="json"))
    data["claims"] = [{"subject": {"id": "source"}, "propositions": [], "quantities": [1, 0, 1]}]
    write_jsonl(output, [data])
    monkeypatch.delenv("LLM_API_KEY")

    result = invoke_parse(config_path, *paths, "--output", output)

    assert result.exit_code == 0, result.exception
    quantities = checkpoint_records(output)[0]["data"]["parsed"]["claims"][0]["quantities"]
    assert [quantity["value"] for quantity in quantities] == ["0.2", "0.1", "0.2"]
    assert parse_stages.calls == []


@pytest.mark.parametrize("command", [invoke_quantities, invoke_parse])
def test_output_keeps_segments_on_quantity_failure_and_appends_retry_metadata(
    config_path, tmp_path, parse_stages, command
):
    paths = benchmark_paths(tmp_path, [1], [circular_record(1, "z = 0.1.")])
    output = tmp_path / "results.jsonl"
    parse_stages.fail_at = "quantities"

    first = command(config_path, *paths, "--output", output)

    assert first.exit_code == 1, first.exception
    record = checkpoint_records(output)[0]
    assert record["data"]["segments"] == saved_extraction()["segments"]
    assert record["data"]["quantities"] is None
    assert [(call["stage"], call["success"]) for call in record["meta"]] == [("lines", True), ("quantities", False)]
    historical = record["meta"]
    parse_stages.fail_at = None
    parse_stages.calls.clear()

    second = command(config_path, *paths, "--output", output)

    assert second.exit_code == 0, second.exception
    record = checkpoint_records(output)[0]
    assert record["meta"][:2] == historical
    expected = ["quantities", "claims"] if command is invoke_parse else ["quantities"]
    assert parse_stages.calls == expected
    assert [call["stage"] for call in record["meta"][2:]] == expected


def test_output_normalization_failure_can_be_retried_without_models(config_path, tmp_path, monkeypatch, parse_stages):
    paths = benchmark_paths(tmp_path, [1], [circular_record(1, "z = 0.1.")])
    output = tmp_path / "results.jsonl"
    normalize = normalized.normalize_claims

    def fail(*args, **kwargs):
        raise ValueError("normalization failed")

    monkeypatch.setattr(normalized, "normalize_claims", fail)
    first = invoke_parse(config_path, *paths, "--output", output)
    assert first.exit_code == 1, first.exception
    partial = checkpoint_records(output)[0]
    assert partial["data"]["claims"][0]["quantities"] == [0]
    assert partial["data"]["parsed"] is None
    monkeypatch.setattr(normalized, "normalize_claims", normalize)
    monkeypatch.delenv("LLM_API_KEY")
    parse_stages.calls.clear()

    second = invoke_parse(config_path, *paths, "--output", output)

    assert second.exit_code == 0, second.exception
    completed = checkpoint_records(output)[0]
    assert completed["data"]["parsed"] is not None
    assert completed["meta"] == partial["meta"]
    assert parse_stages.calls == []


def test_output_writes_later_completions_before_earlier_jobs_finish(config_path, tmp_path, monkeypatch, parse_stages):
    """Each durable snapshot is ordered, even when an early job is blocked."""
    monkeypatch.setattr(run, "CHECKPOINT_INTERVAL_SECONDS", 0.01)
    paths = benchmark_paths(tmp_path, [1, 2], [circular_record(i) for i in (1, 2)])
    output = tmp_path / "results.jsonl"
    snapshots = []
    write = run.write_checkpoint

    def capture(path, order, saved):
        write(path, order, saved)
        snapshots.append([record["data"]["circularId"] for record in checkpoint_records(path)])

    async def to_thread(function, circular, **kwargs):
        if circular.circularId == 1:
            while [2] not in snapshots:
                await asyncio.sleep(0)
        function(circular, **kwargs)

    monkeypatch.setattr(run, "write_checkpoint", capture)
    monkeypatch.setattr(run.asyncio, "to_thread", to_thread)

    result = invoke_run(config_path, *paths, "--output", output, "--batch-size", 2)

    assert result.exit_code == 0, result.exception
    assert snapshots == [[], [2], [1, 2]]


def test_output_does_not_publish_active_worker_mutations(config_path, tmp_path, monkeypatch, parse_stages):
    monkeypatch.setattr(run, "CHECKPOINT_INTERVAL_SECONDS", 0.01)
    paths = benchmark_paths(tmp_path, [1, 2], [circular_record(i, "z = 0.1.") for i in (1, 2)])
    output = tmp_path / "results.jsonl"
    write_jsonl(output, [{"meta": [{"stage": "old"}], "data": saved_extraction()}])
    snapshots = []
    write = run.write_checkpoint

    def capture(path, order, saved):
        write(path, order, saved)
        snapshots.append(checkpoint_records(path))

    async def to_thread(function, circular, *, data, on_call):
        if circular.circularId == 1:
            data["active_mutation"] = True
            on_call("claims", call_summary(stage="claims", response_id="active"))
            while len(snapshots) < 2:
                await asyncio.sleep(0)
        function(circular, data=data, on_call=on_call)

    monkeypatch.setattr(run, "write_checkpoint", capture)
    monkeypatch.setattr(run.asyncio, "to_thread", to_thread)

    result = invoke_parse(config_path, *paths, "--output", output, "--batch-size", 2)

    assert result.exit_code == 0, result.exception
    during = snapshots[1][0]
    assert during["meta"] == [{"stage": "old"}]
    assert "active_mutation" not in during["data"]
    assert snapshots[-1][0]["data"]["active_mutation"] is True
    assert snapshots[-1][0]["meta"][1]["response_id"] == "active"


def test_output_later_job_failure_keeps_readable_earlier_results(config_path, tmp_path, monkeypatch, parse_stages):
    paths = benchmark_paths(tmp_path, [1, 2], [circular_record(i, "z = 0.1.") for i in (1, 2)])
    output = tmp_path / "results.jsonl"
    extract = circulars.extract_quantities

    def sometimes_fail(circular, *args, **kwargs):
        if circular.circularId == 2:
            raise RuntimeError("quantity failure")
        return extract(circular, *args, **kwargs)

    monkeypatch.setattr(circulars, "extract_quantities", sometimes_fail)

    result = invoke_quantities(config_path, *paths, "--output", output, "--batch-size", 1)

    assert result.exit_code == 1, result.exception
    records = checkpoint_records(output)
    assert records[0]["data"]["quantities"] is not None
    assert records[1]["data"]["segments"] is not None
    assert records[1]["data"]["quantities"] is None
    sources = [(i, circulars.Circular.model_validate(circular_record(i, "z = 0.1."))) for i in (1, 2)]
    assert list(run.read_checkpoint(output, sources)) == [1, 2]
    assert "Completed: 0 skipped, 1 succeeded, 1 failed." in result.stderr


@pytest.mark.parametrize("command", [invoke_run, invoke_quantities, invoke_parse])
def test_output_all_complete_still_reorders_file(config_path, tmp_path, monkeypatch, parse_stages, command):
    paths = benchmark_paths(tmp_path, [2, 1], [circular_record(i, "") for i in (1, 2)])
    output = tmp_path / "results.jsonl"
    data = {
        invoke_run: {"lines": []},
        invoke_quantities: {"segments": [], "quantities": []},
        invoke_parse: {"parsed": {"claims": []}},
    }[command]
    write_jsonl(output, [{"circularId": i, **data} for i in (1, 2)])
    monkeypatch.delenv("LLM_API_KEY")

    result = command(config_path, *paths, "--output", output)

    assert result.exit_code == 0, result.exception
    assert [record["data"]["circularId"] for record in checkpoint_records(output)] == [2, 1]
    assert parse_stages.calls == []


@pytest.mark.parametrize("command", [invoke_run, invoke_quantities, invoke_parse])
def test_output_rejects_allow_duplicate_flag(config_path, tmp_path, parse_stages, command):
    paths = benchmark_paths(tmp_path, [1], [circular_record(1)])
    output = tmp_path / "results.jsonl"

    result = command(config_path, *paths, "--output", output, "--allow-duplicate")

    assert result.exit_code == 2
    assert "--allow-duplicate cannot be used with --output" in result.stderr
    assert parse_stages.calls == []
    assert not output.exists()


@pytest.mark.parametrize(
    "record",
    [
        [],
        {"data": None},
        {"meta": []},
        {"meta": None, "data": {"circularId": 1}},
        {"meta": [1], "data": {"circularId": 1}},
        {"circularId": True},
        {"circularId": 99},
        {"circularId": 1, "lines": []},
        {"circularId": 1, "segments": {}},
        {"circularId": 1, "segments": [{"id": 0, "value": "different", "kind": "other", "reference": [0, 8]}]},
        {"circularId": 1, "quantities": []},
        {"circularId": 1, "segments": [], "quantities": [redshift(0).model_dump(mode="json")]},
        {"circularId": 1, "claims": []},
        {"circularId": 1, "parsed": {}},
        {"circularId": 1, "parsed": {"claims": None}},
        {
            "circularId": 1,
            "parsed": {"claims": [{"subject": {"id": "s"}, "propositions": [], "quantities": [{"type": "unknown"}]}]},
        },
    ],
)
def test_output_rejects_invalid_checkpoints_before_calls(config_path, tmp_path, parse_stages, record):
    paths = benchmark_paths(tmp_path, [1], [circular_record(1, "z = 0.1.")])
    output = tmp_path / "results.jsonl"
    write_jsonl(output, [record])
    original = output.read_bytes()

    result = invoke_parse(config_path, *paths, "--output", output)

    assert result.exit_code != 0
    assert str(output) in result.stderr
    assert parse_stages.calls == []
    assert output.read_bytes() == original
    assert result.stdout == ""


@pytest.mark.parametrize("contents", ['{"circularId":', '{"circularId":1}\n{"circularId":1}\n'])
def test_output_rejects_truncated_json_and_duplicate_ids(config_path, tmp_path, parse_stages, contents):
    paths = benchmark_paths(tmp_path, [1], [circular_record(1)])
    output = tmp_path / "results.jsonl"
    output.write_text(contents)

    result = invoke_run(config_path, *paths, "--output", output)

    assert result.exit_code != 0
    assert parse_stages.calls == []
    assert output.read_text() == contents


@pytest.mark.parametrize("index", [-1, 1, True, "0", 0.0])
def test_output_rejects_invalid_claim_indices(config_path, tmp_path, parse_stages, index):
    paths = benchmark_paths(tmp_path, [1], [circular_record(1, "z = 0.1.")])
    output = tmp_path / "results.jsonl"
    data = saved_extraction()
    data["claims"] = [{"subject": {"id": "s"}, "propositions": [], "quantities": [index]}]
    write_jsonl(output, [data])

    result = invoke_parse(config_path, *paths, "--output", output)

    assert result.exit_code != 0
    assert parse_stages.calls == []
    assert str(output) in result.stderr


def test_output_rejects_parsed_references_outside_body(config_path, tmp_path, parse_stages):
    paths = benchmark_paths(tmp_path, [1], [circular_record(1, "z = 0.1.")])
    output = tmp_path / "results.jsonl"
    parsed = run.Parsed(normalized.normalize_claims(parse_stages.extracted)).to_json()
    data = json.loads(parsed)
    data["claims"][0]["quantities"][0]["reference"] = [[0, 99]]
    write_jsonl(output, [{"circularId": 1, "parsed": data}])

    result = invoke_parse(config_path, *paths, "--output", output)

    assert result.exit_code != 0
    assert "span outside the original body" in result.stderr
    assert parse_stages.calls == []


@pytest.mark.parametrize("checkpoint", [False, True], ids=["stdout", "file"])
@pytest.mark.parametrize("supplement", ["lines", "quantities"])
def test_saved_inputs_allow_missing_records(config_path, tmp_path, parse_stages, supplement, checkpoint):
    paths = benchmark_paths(tmp_path, [1, 2, 3], [circular_record(i, "z = 0.1.") for i in (1, 2, 3)])
    output = tmp_path / "results.jsonl"
    cached = tmp_path / "cached.jsonl"
    if supplement == "lines":
        record = {"circularId": 1, "lines": [{"id": 0, "value": "z = 0.1.", "kind": "other"}]}
    else:
        record = saved_extraction()
    write_jsonl(cached, [record, {"circularId": 3, supplement: None}])

    options = ["--output", output] if checkpoint else []
    result = invoke_parse(config_path, *paths, f"--{supplement}", cached, *options)

    assert result.exit_code == 0, result.exception
    assert parse_stages.calls.count("lines") == 2
    assert parse_stages.calls.count("quantities") == (3 if supplement == "lines" else 2)
    assert parse_stages.calls.count("claims") == 3
    records = checkpoint_records(output) if checkpoint else [json.loads(line) for line in result.stdout.splitlines()]
    assert all(record["data"]["parsed"] is not None for record in records)


def test_output_checkpoint_values_take_precedence_over_supplement(config_path, tmp_path, parse_stages):
    paths = benchmark_paths(tmp_path, [1, 2], [circular_record(i, "z = 0.1.") for i in (1, 2)])
    output = tmp_path / "results.jsonl"
    write_jsonl(output, [saved_extraction()])
    cached = tmp_path / "cached.jsonl"
    write_jsonl(cached, [{"circularId": 1, "segments": [{}], "quantities": [{}]}, saved_extraction(2)])

    result = invoke_parse(config_path, *paths, "--output", output, "--quantities", cached)

    assert result.exit_code == 0, result.exception
    assert parse_stages.calls == ["claims", "claims"]
    assert all(
        record["data"]["quantities"] == saved_extraction()["quantities"] for record in checkpoint_records(output)
    )


def test_output_rejects_supplemental_quantities_with_different_segments(config_path, tmp_path, parse_stages):
    paths = benchmark_paths(tmp_path, [1], [circular_record(1, "z = 0.1.")])
    output = tmp_path / "results.jsonl"
    data = saved_extraction()
    write_jsonl(output, [{"circularId": 1, "segments": data["segments"]}])
    data["segments"][0]["kind"] = "table"
    cached = tmp_path / "cached.jsonl"
    write_jsonl(cached, [data])

    result = invoke_parse(config_path, *paths, "--output", output, "--quantities", cached)

    assert result.exit_code != 0
    assert "conflict with checkpoint segments" in result.stderr
    assert parse_stages.calls == []


@pytest.mark.parametrize("exists", [False, True])
def test_output_initial_write_failure_is_fatal_before_calls(config_path, tmp_path, monkeypatch, parse_stages, exists):
    paths = benchmark_paths(tmp_path, [1], [circular_record(1)])
    output = tmp_path / "results.jsonl"
    if exists:
        write_jsonl(output, [{"circularId": 1, "lines": None}])
    original = output.read_bytes() if exists else None
    before = set(tmp_path.iterdir())

    def fail(*args):
        raise OSError("disk unavailable")

    monkeypatch.setattr(run.os, "replace", fail)

    result = invoke_run(config_path, *paths, "--output", output)

    assert result.exit_code != 0
    assert "Could not write checkpoint" in result.stderr
    assert parse_stages.calls == []
    assert (output.read_bytes() if output.exists() else None) == original
    assert set(tmp_path.iterdir()) == before


def test_output_write_failure_keeps_previous_snapshot_and_stops_new_jobs(
    config_path, tmp_path, monkeypatch, parse_stages
):
    monkeypatch.setattr(run, "CHECKPOINT_INTERVAL_SECONDS", 0)
    paths = benchmark_paths(tmp_path, [1, 2, 3], [circular_record(i) for i in (1, 2, 3)])
    output = tmp_path / "results.jsonl"
    replace = run.os.replace
    writes = 0

    def fail_third(source, destination):
        nonlocal writes
        writes += 1
        if writes == 3:
            raise OSError("disk full")
        replace(source, destination)

    monkeypatch.setattr(run.os, "replace", fail_third)

    result = invoke_run(config_path, *paths, "--output", output, "--batch-size", 1)

    assert result.exit_code != 0
    assert "disk full" in result.stderr
    assert parse_stages.calls == ["lines", "lines"]
    assert [record["data"]["circularId"] for record in checkpoint_records(output)] == [1]
    assert set(tmp_path.iterdir()) == {*paths, config_path, output}


@pytest.mark.parametrize("failed_attempt", [False, True])
def test_output_write_failure_stops_active_workers_before_next_stage_or_retry(
    config_path, tmp_path, monkeypatch, failed_attempt
):
    from threading import Event

    monkeypatch.setattr(run, "CHECKPOINT_INTERVAL_SECONDS", 0)
    paths = benchmark_paths(tmp_path, [1, 2], [circular_record(i) for i in (1, 2)])
    output = tmp_path / "results.jsonl"
    stop = Event()
    second_started = Event()
    calls = []
    replace = run.os.replace
    writes = 0
    configuration = json.loads(config_path.read_text())
    configuration["lines"].append(configuration["lines"][0])
    config_path.write_text(json.dumps(configuration))

    def annotate(circular, *, on_call, **kwargs):
        calls.append((circular.circularId, "lines"))
        if circular.circularId == 1:
            assert second_started.wait(2)
        else:
            second_started.set()
            assert stop.wait(2)
        on_call(call_summary(success=not failed_attempt or circular.circularId == 1))
        if failed_attempt and circular.circularId == 2:
            raise llm.ModelOutputError("bad annotation")
        return annotated(circular)

    def quantities(circular, segments, **kwargs):
        calls.append((circular.circularId, "quantities"))
        return []

    def claims(circular, segments, quantities, **kwargs):
        calls.append((circular.circularId, "claims"))
        return []

    def fail_after_initial(source, destination):
        nonlocal writes
        writes += 1
        if writes > 1:
            raise OSError("disk unavailable")
        replace(source, destination)

    monkeypatch.setattr(run, "Event", lambda: stop)
    monkeypatch.setattr(run.os, "replace", fail_after_initial)
    monkeypatch.setattr(circulars, "annotate_lines_responses", annotate)
    monkeypatch.setattr(circulars, "extract_quantities", quantities)
    monkeypatch.setattr(circulars, "extract_claims", claims)

    result = invoke_parse(config_path, *paths, "--output", output, "--batch-size", 2)

    assert result.exit_code != 0
    assert stop.is_set()
    assert calls.count((2, "lines")) == 1
    assert (2, "quantities") not in calls
    assert (2, "claims") not in calls
    assert checkpoint_records(output) == []


@pytest.mark.parametrize("checkpoint", [False, True], ids=["stdout", "file"])
@pytest.mark.parametrize("missing", ["quantities", "claims"])
def test_missing_downstream_configuration_prevents_all_calls(config_path, tmp_path, parse_stages, checkpoint, missing):
    """A run cannot spend on earlier stages before discovering missing config."""
    paths = benchmark_paths(tmp_path, [1], [circular_record(1)])
    configuration = json.loads(config_path.read_text())
    del configuration[missing]
    config_path.write_text(json.dumps(configuration))
    output = tmp_path / "results.jsonl"
    options = ["--output", output] if checkpoint else []

    result = invoke_parse(config_path, *paths, *options)

    assert result.exit_code != 0
    assert "is not configured" in result.stderr
    assert parse_stages.calls == []
    assert not output.exists()
    assert result.stdout == ""


@pytest.mark.parametrize("source", ["manifest", "circulars", "config", "lines", "quantities"])
@pytest.mark.parametrize("alias", [False, True], ids=["same-path", "symlink"])
def test_output_cannot_overwrite_input_files(config_path, tmp_path, parse_stages, source, alias):
    paths = benchmark_paths(tmp_path, [1], [circular_record(1)])
    cache = tmp_path / "cache.jsonl"
    cache.write_text("")
    inputs = {"manifest": paths[0], "circulars": paths[1], "config": config_path, "lines": cache, "quantities": cache}
    original = inputs[source].read_bytes()
    output = inputs[source]
    if alias:
        output = tmp_path / "alias.jsonl"
        output.symlink_to(inputs[source])
    options = [f"--{source}", cache] if source in ("lines", "quantities") else []

    result = invoke_parse(config_path, *paths, *options, "--output", output)

    assert result.exit_code == 2
    assert "--output must differ from input file" in result.stderr
    assert inputs[source].read_bytes() == original
    assert parse_stages.calls == []


@pytest.mark.parametrize("checkpoint", [False, True], ids=["stdout", "file"])
def test_partial_cache_checks_fallback_configuration_before_calls(config_path, tmp_path, parse_stages, checkpoint):
    """Cached rows cannot start claims while another row lacks needed config."""
    paths = benchmark_paths(tmp_path, [1, 2], [circular_record(i, "z = 0.1.") for i in (1, 2)])
    cache = tmp_path / "quantities.jsonl"
    write_jsonl(cache, [saved_extraction()])
    configuration = json.loads(config_path.read_text())
    del configuration["lines"], configuration["quantities"]
    config_path.write_text(json.dumps(configuration))
    options = ["--output", tmp_path / "results.jsonl"] if checkpoint else []

    result = invoke_parse(config_path, *paths, "--quantities", cache, *options)

    assert result.exit_code != 0
    assert parse_stages.calls == []


def test_output_batches_fast_completions_into_one_final_snapshot(config_path, tmp_path, monkeypatch, parse_stages):
    """Jobs finishing within the interval share a single final write."""
    paths = benchmark_paths(tmp_path, [3, 1, 2], [circular_record(i) for i in (1, 2, 3)])
    output = tmp_path / "results.jsonl"
    snapshots = []
    write = run.write_checkpoint

    def capture(path, order, saved):
        write(path, order, saved)
        snapshots.append([record["data"]["circularId"] for record in checkpoint_records(path)])

    monkeypatch.setattr(run, "CHECKPOINT_INTERVAL_SECONDS", 3600)
    monkeypatch.setattr(run, "write_checkpoint", capture)

    result = invoke_run(config_path, *paths, "--output", output, "--batch-size", 1)

    assert result.exit_code == 0, result.exception
    assert snapshots == [[], [3, 1, 2]]


def test_output_cancellation_flushes_completed_jobs(tmp_path, monkeypatch):
    """Ctrl+C cancellation saves buffered results, excluding active workers."""
    output = tmp_path / "results.jsonl"
    selected = [(i, circulars.Circular.model_validate(circular_record(i))) for i in (1, 2)]
    monkeypatch.setattr(run, "CHECKPOINT_INTERVAL_SECONDS", 3600)

    async def scenario():
        second_started = asyncio.Event()

        async def to_thread(worker, circular, *, data, on_call):
            data["lines"] = [line.model_dump(mode="json") for line in annotated(circular)]
            if circular.circularId == 2:
                second_started.set()
                await asyncio.Event().wait()

        monkeypatch.setattr(run.asyncio, "to_thread", to_thread)
        task = asyncio.create_task(
            run.run_jobs(
                selected,
                1,
                worker=None,
                fields=("lines",),
                label="Test",
                action="Test",
                output_path=output,
            )
        )
        await asyncio.wait_for(second_started.wait(), timeout=2)
        assert checkpoint_records(output) == []
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(scenario())

    assert [record["data"]["circularId"] for record in checkpoint_records(output)] == [1]


def test_output_final_write_failure_preserves_previous_snapshot(config_path, tmp_path, monkeypatch, parse_stages):
    """A failed final flush leaves the atomic checkpoint intact without retry."""
    paths = benchmark_paths(tmp_path, [1], [circular_record(1)])
    output = tmp_path / "results.jsonl"
    replace = run.os.replace
    writes = 0

    def fail_final(source, destination):
        nonlocal writes
        writes += 1
        if writes > 1:
            raise OSError("disk full")
        replace(source, destination)

    monkeypatch.setattr(run, "CHECKPOINT_INTERVAL_SECONDS", 3600)
    monkeypatch.setattr(run.os, "replace", fail_final)

    result = invoke_run(config_path, *paths, "--output", output)

    assert result.exit_code != 0
    assert "disk full" in result.stderr
    assert writes == 2
    assert checkpoint_records(output) == []
    assert set(tmp_path.iterdir()) == {*paths, config_path, output}


def test_runner_reports_while_no_jobs_finish(config_path, tmp_path, monkeypatch):
    """A slow request still produces heartbeats for tail -f."""
    paths = benchmark_paths(tmp_path, [1], [circular_record(1)])
    monkeypatch.setattr(_progress, "REPORT_INTERVAL_SECONDS", 0.01)
    calls = 0
    original_update = _progress.Progress.update

    def update(self, **kwargs):
        nonlocal calls
        original_update(self, **kwargs)
        calls += 1

    async def to_thread(worker, circular, *, data, on_call):
        while calls < 3:
            await asyncio.sleep(0)
        data["lines"] = [line.model_dump(mode="json") for line in annotated(circular)]

    monkeypatch.setattr(_progress.Progress, "update", update)
    monkeypatch.setattr(run.asyncio, "to_thread", to_thread)
    result = invoke_run(config_path, *paths)

    assert result.exit_code == 0
    assert result.stderr.count("Progress 0/1") >= 3
    assert "active=1" in result.stderr
    assert "Progress 1/1" in result.stderr


@pytest.mark.parametrize("verbose", [False, True])
def test_tracebacks_require_verbose(config_path, tmp_path, monkeypatch, verbose):
    """Normal failures are concise; debug mode includes their traceback."""
    paths = benchmark_paths(tmp_path, [1], [circular_record(1)])

    def fail(*args, **kwargs):
        raise RuntimeError("request timed out")

    monkeypatch.setattr(circulars, "annotate_lines_responses", fail)
    result = CliRunner().invoke(
        run.main, [*(["--verbose"] if verbose else []), "lines", "--config", str(config_path), *map(str, paths)]
    )

    assert result.exit_code == 1
    assert "Failed circular 1 [lines]: request timed out" in result.stderr
    assert ("Traceback (most recent call last)" in result.stderr) == verbose


def test_final_progress_reports_saved_jobs(config_path, tmp_path):
    """The final status follows the last successful checkpoint write."""
    paths = benchmark_paths(tmp_path, [1], [circular_record(1)])
    output = tmp_path / "results.jsonl"
    result = invoke_run(config_path, *paths, "--output", output)
    assert result.exit_code == 0
    assert "active=0 saved=1" in result.stderr
    assert str(output) in result.stderr
    assert result.stdout == ""
