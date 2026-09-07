"""Tests for the benchmark annotation runner CLI."""

import asyncio
import json
import time

from click.testing import CliRunner
import pytest
from quantity_samples import flux

from gcn_circular_parser import circulars
from gcn_circular_parser.circulars import CircularAnnotatedLine
from gcn_circular_parser.circulars import CircularQuantity
from gcn_circular_parser.quantities import TimeInterval
from gcn_circular_parser.quantities import UnitTime
from gcn_circular_parser.quantities import UnsignedNumericToken
from gcn_circular_parser.segmenter import AnnotatedLine
from gcn_circular_parser.segmenter import Segment
from scripts import brun


@pytest.fixture(autouse=True)
def llm_configuration(monkeypatch):
    """Provide generic LLM settings while tests replace annotation requests."""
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


def annotated(circular):
    """Return a deterministic line annotation for CIRCULAR."""
    return CircularAnnotatedLine(
        number=circular.number,
        subject=circular.subject,
        date=circular.date,
        submitter=circular.submitter,
        body=[
            AnnotatedLine(id=index, value=value, kind="other") for index, value in enumerate(circular.body.splitlines())
        ],
    )


def benchmark_paths(tmp_path, manifest_ids, randomized_records, curated_records=(), is_devel=None):
    """Create and return the three input paths for a brun invocation."""
    manifest = tmp_path / "manifest.jsonl"
    randomized = tmp_path / "randomized.jsonl"
    curated = tmp_path / "curated.jsonl"
    if is_devel is None:
        is_devel = [True] * len(manifest_ids)
    write_jsonl(
        manifest,
        [
            {"circularId": identifier, "is_devel": assignment}
            for identifier, assignment in zip(manifest_ids, is_devel, strict=True)
        ],
    )
    write_jsonl(randomized, randomized_records)
    write_jsonl(curated, curated_records)
    return manifest, randomized, curated


def invoke_brun(manifest, *circulars_and_options, standard_input=None):
    """Run brun lines with its manifest, circular sources, and options."""
    return CliRunner().invoke(
        brun.main,
        ["lines", str(manifest), *map(str, circulars_and_options)],
        input=standard_input,
    )


def invoke_quantities(manifest, *circulars_and_options, standard_input=None):
    """Run brun quantities with its manifest, circular sources, and options."""
    return CliRunner().invoke(
        brun.main,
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
    monkeypatch.setattr(
        brun.CircularAnnotatedLine, "from_circular", classmethod(lambda cls, circular: annotated(circular))
    )

    result = invoke_brun(*paths)

    assert result.exit_code == 0
    assert [json.loads(line) for line in result.stdout.splitlines()] == [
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
    monkeypatch.setattr(
        brun.CircularAnnotatedLine, "from_circular", classmethod(lambda cls, circular: annotated(circular))
    )

    result = invoke_brun(manifest, randomized)

    assert result.exit_code == 0
    assert [json.loads(line)["circularId"] for line in result.stdout.splitlines()] == [1]


def test_lines_emits_every_manifest_record_in_order(tmp_path, monkeypatch):
    """Mixed split assignments do not exclude supplied manifest records."""
    paths = benchmark_paths(
        tmp_path,
        [2, 1, 3],
        [circular_record(identifier) for identifier in [1, 2, 3]],
        is_devel=[False, True, False],
    )
    monkeypatch.setattr(
        brun.CircularAnnotatedLine, "from_circular", classmethod(lambda cls, circular: annotated(circular))
    )

    result = invoke_brun(*paths)

    assert result.exit_code == 0
    assert [json.loads(line)["circularId"] for line in result.stdout.splitlines()] == [2, 1, 3]


def test_lines_allows_duplicate_manifest_records_when_requested(tmp_path, monkeypatch):
    """Repeated manifest records run independently only with the opt-in flag."""
    manifest, randomized, _ = benchmark_paths(tmp_path, [1, 1], [circular_record(1)])
    calls = []

    def fake_annotation(circular):
        calls.append(circular.number)
        return annotated(circular)

    monkeypatch.setattr(
        brun.CircularAnnotatedLine,
        "from_circular",
        classmethod(lambda cls, circular: fake_annotation(circular)),
    )

    rejected = invoke_brun(manifest, randomized)
    accepted = invoke_brun(manifest, randomized, "--allow-duplicate")

    assert rejected.exit_code != 0
    assert "duplicate circularId 1" in rejected.output
    assert accepted.exit_code == 0
    assert calls == [1, 1]
    assert [json.loads(line)["circularId"] for line in accepted.stdout.splitlines()] == [1, 1]


def test_lines_reads_a_filtered_manifest_from_standard_input(tmp_path, monkeypatch):
    """Standard-input manifests process only their supplied records in order."""
    circulars = tmp_path / "circulars.jsonl"
    write_jsonl(circulars, [circular_record(identifier) for identifier in [1, 2, 3]])
    manifest = "\n".join(
        json.dumps(record)
        for record in [
            {"circularId": 3, "is_devel": True},
            {"circularId": 1, "is_devel": True},
        ]
    )
    attempted = []

    def fake_annotation(circular):
        attempted.append(circular.number)
        return annotated(circular)

    monkeypatch.setattr(
        brun.CircularAnnotatedLine, "from_circular", classmethod(lambda cls, circular: fake_annotation(circular))
    )

    result = invoke_brun("-", circulars, standard_input=manifest)

    assert result.exit_code == 0
    assert [json.loads(line)["circularId"] for line in result.stdout.splitlines()] == [3, 1]
    assert attempted == [3, 1]


def test_lines_requires_at_least_one_circular_source(tmp_path):
    """The variadic circular-source argument cannot be empty."""
    manifest, _, _ = benchmark_paths(tmp_path, [], [])

    result = CliRunner().invoke(brun.main, ["lines", str(manifest)])

    assert result.exit_code != 0
    assert "Missing argument 'CIRCULARS...'" in result.output


@pytest.mark.parametrize("name", ["LLM_API_KEY", "LLM_BASE_URL"])
def test_lines_fails_before_reading_inputs_without_llm_configuration(tmp_path, monkeypatch, name):
    """A missing LLM setting is reported before the command reads its inputs."""
    manifest, randomized, _ = benchmark_paths(tmp_path, [1], [circular_record(1)])
    monkeypatch.delenv(name)
    monkeypatch.setattr(brun, "load_circulars", lambda paths: pytest.fail("sources should not be loaded"))

    result = invoke_brun(manifest, randomized)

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

    monkeypatch.setattr(
        brun.CircularAnnotatedLine, "from_circular", classmethod(lambda cls, circular: fake_annotation(circular))
    )

    result = invoke_brun(*paths, "--batch-size", "2")

    assert result.exit_code == 0
    assert completion_order == [2, 1]
    assert [json.loads(line)["circularId"] for line in result.stdout.splitlines()] == [1, 2]


def test_lines_replenishes_the_pool_without_exceeding_batch_size(tmp_path, monkeypatch):
    """A completed request starts the next job while older work is still running."""
    paths = benchmark_paths(tmp_path, [1, 2, 3, 4], [circular_record(identifier) for identifier in range(1, 5)])
    active = 0
    maximum_active = 0
    first_finished = False
    third_started_before_first_finished = False
    started = []

    async def fake_to_thread(function, circular):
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

    monkeypatch.setattr(brun.asyncio, "to_thread", fake_to_thread)

    result = invoke_brun(*paths, "--batch-size", "2")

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

    monkeypatch.setattr(brun, "annotate_circulars", fake_annotate)

    default = invoke_brun(*paths)
    custom = invoke_brun(*paths, "--batch-size", "3")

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

    monkeypatch.setattr(
        brun.CircularAnnotatedLine, "from_circular", classmethod(lambda cls, circular: fake_annotation(circular))
    )

    result = invoke_brun(*paths)

    assert result.exit_code == 0
    assert [json.loads(line) for line in result.stdout.splitlines()] == [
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

    result = invoke_brun(*paths, "--batch-size", batch_size)

    assert result.exit_code != 0
    assert "Invalid value for '--batch-size'" in result.output


def test_lines_rejects_malformed_duplicate_and_missing_input_records(tmp_path):
    """Input validation matches the existing benchmark JSONL commands."""
    manifest, randomized, curated = benchmark_paths(tmp_path, [1], [circular_record(1)])

    manifest.write_text("not json\n")
    malformed = invoke_brun(manifest, randomized, curated)

    write_jsonl(manifest, [{}])
    missing_manifest_id = invoke_brun(manifest, randomized, curated)

    write_jsonl(manifest, [{"circularId": 1, "is_devel": True}])
    write_jsonl(randomized, [{"circularId": 1}])
    missing_body = invoke_brun(manifest, randomized, curated)

    write_jsonl(randomized, [{"circularId": 1, "body": "Missing fields"}])
    incomplete = invoke_brun(manifest, randomized, curated)

    write_jsonl(randomized, [circular_record(1)])
    write_jsonl(curated, [circular_record(1)])
    duplicate = invoke_brun(manifest, randomized, curated)

    write_jsonl(curated, [])
    write_jsonl(randomized, [circular_record(2)])
    missing = invoke_brun(manifest, randomized, curated)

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


@pytest.mark.parametrize("is_devel", [None, "true", 1])
def test_lines_rejects_non_boolean_manifest_assignments(tmp_path, is_devel):
    """Every manifest split assignment must be a real boolean."""
    manifest, randomized, curated = benchmark_paths(tmp_path, [1], [circular_record(1)])
    write_jsonl(manifest, [{"circularId": 1, "is_devel": is_devel}])

    result = invoke_brun(manifest, randomized, curated)

    assert result.exit_code != 0
    assert "is_devel must be a boolean" in result.output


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
        brun.CircularAnnotatedLine,
        "from_circular",
        classmethod(lambda cls, circular: pytest.fail("precomputed lines should be used")),
    )
    monkeypatch.setattr(circulars, "extract_quantities", lambda segments, **_context: captured.append(segments) or [])

    result = invoke_quantities(manifest, randomized, "--lines", lines_path)

    assert result.exit_code == 0
    assert [json.loads(line) for line in result.stdout.splitlines()] == [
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

    monkeypatch.setattr(
        brun.CircularAnnotatedLine, "from_circular", classmethod(lambda cls, circular: fake_annotation(circular))
    )
    monkeypatch.setattr(circulars, "extract_quantities", lambda segments, **_context: [])

    result = invoke_quantities(manifest, randomized)

    assert result.exit_code == 0
    assert attempted == [1]
    assert [json.loads(line) for line in result.stdout.splitlines()] == [
        {
            "circularId": 1,
            "segments": [{"id": 0, "value": "One line", "kind": "other"}],
            "quantities": [],
        }
    ]


def test_quantities_serialize_flux_integration_windows(tmp_path, monkeypatch):
    """Benchmark quantity JSONL uses the current flux timing schema."""
    manifest, randomized, _ = benchmark_paths(tmp_path, [1], [circular_record(1, "A 10-second bin.")])
    interval = TimeInterval(
        start=None,
        end=None,
        duration=UnsignedNumericToken(text="10", segment_id=0),
        duration_unit=UnitTime.SECOND,
    )
    extracted = flux(0, integration_window=interval)
    monkeypatch.setattr(
        brun.CircularAnnotatedLine, "from_circular", classmethod(lambda cls, circular: annotated(circular))
    )
    monkeypatch.setattr(circulars, "extract_quantities", lambda segments, **_context: [extracted])

    result = invoke_quantities(manifest, randomized)

    assert result.exit_code == 0
    quantity = json.loads(result.stdout)["quantities"][0]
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
    monkeypatch.setattr(brun, "extract_circular_quantities", lambda *args: pytest.fail("requests should not start"))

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
    monkeypatch.setattr(circulars, "extract_quantities", lambda segments, **_context: [])

    accepted = invoke_quantities(manifest, randomized, "--lines", lines_path)

    write_jsonl(lines_path, [{"circularId": 1, "lines": []}, {"circularId": 1, "lines": []}])
    duplicate = invoke_quantities(manifest, randomized, "--lines", lines_path)

    write_jsonl(lines_path, [{"circularId": 1, "lines": []}])
    missing = invoke_quantities(manifest, randomized, "--lines", lines_path)

    assert accepted.exit_code == 0
    assert [json.loads(line)["circularId"] for line in accepted.stdout.splitlines()] == [2]
    assert duplicate.exit_code != 0
    assert "duplicate circularId 1" in duplicate.output
    assert missing.exit_code != 0
    assert "missing lines for manifest circularId 2" in missing.output


def test_quantities_process_every_manifest_record_in_order(tmp_path, monkeypatch):
    """Mixed split assignments do not exclude supplied manifest records."""
    paths = benchmark_paths(
        tmp_path,
        [2, 1, 3],
        [circular_record(identifier) for identifier in [1, 2, 3]],
        is_devel=[False, True, False],
    )
    monkeypatch.setattr(circulars, "extract_quantities", lambda segments, **_context: [])

    result = invoke_quantities(*paths)

    assert result.exit_code == 0
    assert [json.loads(line)["circularId"] for line in result.stdout.splitlines()] == [2, 1, 3]


def test_quantities_allow_duplicate_manifest_records_when_requested(tmp_path, monkeypatch):
    """Repeated manifest records reuse annotations but extract quantities independently."""
    manifest, randomized, _ = benchmark_paths(tmp_path, [1, 1], [circular_record(1)])
    lines_path = tmp_path / "lines.jsonl"
    write_jsonl(lines_path, [{"circularId": 1, "lines": [{"id": 0, "value": "One line", "kind": "other"}]}])
    calls = []
    monkeypatch.setattr(circulars, "extract_quantities", lambda segments, **_context: calls.append(segments) or [])

    rejected = invoke_quantities(manifest, randomized, "--lines", lines_path)
    accepted = invoke_quantities(manifest, randomized, "--lines", lines_path, "--allow-duplicate")

    assert rejected.exit_code != 0
    assert "duplicate circularId 1" in rejected.output
    assert accepted.exit_code == 0
    assert len(calls) == 2
    assert [json.loads(line)["circularId"] for line in accepted.stdout.splitlines()] == [1, 1]


def test_quantities_read_a_filtered_manifest_from_standard_input(tmp_path, monkeypatch):
    """Standard-input manifests process only their supplied records in order."""
    circulars_path = tmp_path / "circulars.jsonl"
    write_jsonl(circulars_path, [circular_record(identifier) for identifier in [1, 2, 3]])
    manifest = "\n".join(
        json.dumps(record)
        for record in [
            {"circularId": 3, "is_devel": False},
            {"circularId": 1, "is_devel": False},
        ]
    )
    monkeypatch.setattr(circulars, "extract_quantities", lambda segments, **_context: [])

    result = invoke_quantities("-", circulars_path, standard_input=manifest)

    assert result.exit_code == 0
    assert [json.loads(line)["circularId"] for line in result.stdout.splitlines()] == [3, 1]


def test_quantities_replenish_the_pool_without_exceeding_batch_size(tmp_path, monkeypatch):
    """A finished quantity request starts replacement work immediately."""
    manifest, randomized, _ = benchmark_paths(tmp_path, [1, 2, 3, 4], [circular_record(i) for i in range(1, 5)])
    active = 0
    maximum_active = 0
    first_finished = False
    third_started_before_first_finished = False
    started = []

    async def fake_to_thread(function, circular, lines):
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
        return CircularQuantity(
            number=circular.number,
            subject=circular.subject,
            date=circular.date,
            submitter=circular.submitter,
            body=[Segment(id=0, value="One line", kind="other")],
            quantities=[],
        )

    monkeypatch.setattr(brun.asyncio, "to_thread", fake_to_thread)

    result = invoke_quantities(manifest, randomized, "--batch-size", "2")

    assert result.exit_code == 0
    assert started == [1, 2, 3, 4]
    assert third_started_before_first_finished
    assert maximum_active == 2
    assert [json.loads(line)["circularId"] for line in result.stdout.splitlines()] == [1, 2, 3, 4]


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

    def fake_extract(segments, **_context):
        if any(segment.value == "Quantity failure" for segment in segments):
            raise RuntimeError("quantity timed out")
        return []

    monkeypatch.setattr(
        brun.CircularAnnotatedLine, "from_circular", classmethod(lambda cls, circular: fake_annotation(circular))
    )
    monkeypatch.setattr(circulars, "extract_quantities", fake_extract)

    result = invoke_quantities(manifest, randomized)

    assert result.exit_code == 0
    assert [json.loads(line) for line in result.stdout.splitlines()] == [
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
