"""Tests for the benchmark annotation runner CLI."""

import asyncio
import json
import time

from click.testing import CliRunner
import pytest

from gcn_circular_parser.circulars import CircularAnnotatedLine
from gcn_circular_parser.llm import AnnotatedLine
from scripts import brun


@pytest.fixture(autouse=True)
def llm_configuration(monkeypatch):
    """Provide generic LLM settings while tests replace annotation requests."""
    monkeypatch.setenv("LLM_API_KEY", "test-key")
    monkeypatch.setenv("LLM_BASE_URL", "https://llm.example/v1")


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


def invoke_brun(manifest, *circulars_and_options):
    """Run brun lines with its manifest, circular sources, and options."""
    return CliRunner().invoke(brun.main, ["lines", str(manifest), *map(str, circulars_and_options)])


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


def test_lines_selects_manifest_split_in_manifest_order(tmp_path, monkeypatch):
    """Each split runs only its manifest records in their original order."""
    paths = benchmark_paths(
        tmp_path,
        [2, 1, 3],
        [circular_record(identifier) for identifier in [1, 2, 3]],
        is_devel=[False, True, False],
    )
    attempted = []

    def fake_annotation(circular):
        attempted.append(circular.number)
        return annotated(circular)

    monkeypatch.setattr(
        brun.CircularAnnotatedLine, "from_circular", classmethod(lambda cls, circular: fake_annotation(circular))
    )

    devel = invoke_brun(*paths, "--split", "devel")
    valid = invoke_brun(*paths, "--split", "valid")
    all_splits = invoke_brun(*paths, "--split", "all")

    assert devel.exit_code == valid.exit_code == all_splits.exit_code == 0
    assert [json.loads(line)["circularId"] for line in devel.stdout.splitlines()] == [1]
    assert [json.loads(line)["circularId"] for line in valid.stdout.splitlines()] == [2, 3]
    assert [json.loads(line)["circularId"] for line in all_splits.stdout.splitlines()] == [2, 1, 3]
    assert attempted == [1, 2, 3, 2, 1, 3]


def test_lines_only_emits_failed_records_from_the_selected_split(tmp_path, monkeypatch):
    """An unselected failure is neither attempted nor emitted as null output."""
    paths = benchmark_paths(
        tmp_path,
        [1, 2],
        [circular_record(1), circular_record(2)],
        is_devel=[True, False],
    )
    attempted = []

    def fake_annotation(circular):
        attempted.append(circular.number)
        if circular.number == 2:
            raise RuntimeError("request timed out")
        return annotated(circular)

    monkeypatch.setattr(
        brun.CircularAnnotatedLine, "from_circular", classmethod(lambda cls, circular: fake_annotation(circular))
    )

    devel = invoke_brun(*paths, "--split", "devel")
    valid = invoke_brun(*paths, "--split", "valid")

    assert devel.exit_code == valid.exit_code == 0
    assert [json.loads(line) for line in devel.stdout.splitlines()] == [
        {"circularId": 1, "lines": [{"id": 0, "value": "One line", "kind": "other"}]}
    ]
    assert [json.loads(line) for line in valid.stdout.splitlines()] == [{"circularId": 2, "lines": None}]
    assert attempted == [1, 2]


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


def test_lines_uses_default_and_custom_batch_size(tmp_path, monkeypatch):
    """The command passes its default and explicit concurrency to the runner."""
    paths = benchmark_paths(tmp_path, [1], [circular_record(1)])
    batch_sizes = []

    async def fake_annotate(circulars, batch_size):
        batch_sizes.append(batch_size)

    monkeypatch.setattr(brun, "annotate_circulars", fake_annotate)

    default = invoke_brun(*paths)
    custom = invoke_brun(*paths, "--batch-size", "3")

    assert default.exit_code == 0
    assert custom.exit_code == 0
    assert batch_sizes == [16, 3]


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
