"""Tests for the benchmark corpus CLI."""

import json

from click.testing import CliRunner

from gcn_circular_tools import benchmark


def write_fixture(path, circular_id, body, event_id, submitter):
    """Write a JSON fixture with the fields used to build a benchmark."""
    path.write_text(
        json.dumps(
            {
                "circularId": circular_id,
                "body": body,
                "eventId": event_id,
                "submitter": submitter,
            }
        )
    )


def test_writes_selected_full_fixtures_as_jsonl(tmp_path):
    """The CLI writes one complete selected fixture per standard-output line."""
    write_fixture(tmp_path / "001.json", 1, "one", "event-1", "submitter-1")
    write_fixture(tmp_path / "002.json", 2, "two", "event-2", "submitter-2")
    write_fixture(tmp_path / "003.json", 3, "one", "event-3", "submitter-3")

    result = CliRunner().invoke(benchmark.main, [str(tmp_path), "--min-diverse", "2"])

    assert result.exit_code == 0
    assert {record["circularId"] for record in map(json.loads, result.stdout.splitlines())} == {1, 2}
    assert "Found 3 circular fixtures." in result.stderr
    assert "Removed 1 circulars with duplicate body." in result.stderr


def test_lower_diversity_benchmark_is_a_subset(tmp_path):
    """Increasing the target adds records without replacing existing ones."""
    write_fixture(tmp_path / "001.json", 1, "one", "event-1", "submitter-1")
    write_fixture(tmp_path / "002.json", 2, "two", "event-2", "submitter-1")
    write_fixture(tmp_path / "003.json", 3, "three", "event-3", "submitter-2")
    write_fixture(tmp_path / "004.json", 4, "four", "event-4", "submitter-3")

    runner = CliRunner()
    lower = runner.invoke(benchmark.main, [str(tmp_path), "--min-diverse", "1"])
    higher = runner.invoke(benchmark.main, [str(tmp_path), "--min-diverse", "2"])

    assert lower.exit_code == 0
    assert higher.exit_code == 0
    lower_ids = {record["circularId"] for record in map(json.loads, lower.stdout.splitlines())}
    higher_ids = {record["circularId"] for record in map(json.loads, higher.stdout.splitlines())}
    assert lower_ids <= higher_ids


def test_rejects_negative_min_diverse(tmp_path):
    """The diversity target cannot be negative."""
    result = CliRunner().invoke(benchmark.main, [str(tmp_path), "--min-diverse", "-1"])

    assert result.exit_code != 0
    assert "Invalid value for '--min-diverse'" in result.output


def test_seed_defaults_to_42(tmp_path, monkeypatch):
    """The CLI uses the established seed when the option is omitted."""
    write_fixture(tmp_path / "001.json", 1, "one", "event-1", "submitter-1")
    captured_seeds = []
    original_build_benchmark = benchmark.build_benchmark

    def capture_seed(circulars, min_diverse, seed):
        captured_seeds.append(seed)
        return original_build_benchmark(circulars, min_diverse, seed)

    monkeypatch.setattr(benchmark, "build_benchmark", capture_seed)

    result = CliRunner().invoke(benchmark.main, [str(tmp_path)])

    assert result.exit_code == 0
    assert captured_seeds == [42]


def test_accepts_custom_seed(tmp_path, monkeypatch):
    """The CLI passes an explicitly supplied seed to benchmark selection."""
    write_fixture(tmp_path / "001.json", 1, "one", "event-1", "submitter-1")
    captured_seeds = []
    original_build_benchmark = benchmark.build_benchmark

    def capture_seed(circulars, min_diverse, seed):
        captured_seeds.append(seed)
        return original_build_benchmark(circulars, min_diverse, seed)

    monkeypatch.setattr(benchmark, "build_benchmark", capture_seed)

    result = CliRunner().invoke(benchmark.main, [str(tmp_path), "--seed", "7"])

    assert result.exit_code == 0
    assert captured_seeds == [7]


def test_rejects_non_integer_seed(tmp_path):
    """The random seed must be an integer."""
    result = CliRunner().invoke(benchmark.main, [str(tmp_path), "--seed", "not-a-number"])

    assert result.exit_code != 0
    assert "Invalid value for '--seed'" in result.output
