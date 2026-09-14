"""Tests for the benchmark splitting CLI."""

import json

from click.testing import CliRunner

from gcn_circular_tools import bsplit


def write_jsonl(path, records):
    """Write RECORDS as a JSONL file at PATH."""
    path.write_text("".join(f"{json.dumps(record)}\n" for record in records))


def invoke_bsplit(randomized_path, curated_path, *options):
    """Run the benchmark-splitting CLI with benchmark paths and OPTIONS."""
    return CliRunner().invoke(bsplit.main, [str(randomized_path), str(curated_path), *options])


def test_annotates_records_and_keeps_event_groups_together(tmp_path):
    """Randomized event groups share an assignment and precede curated data."""
    randomized_path = tmp_path / "randomized.jsonl"
    curated_path = tmp_path / "curated.jsonl"
    write_jsonl(
        randomized_path,
        [
            {"circularId": 1, "eventId": "event-a", "field": "first"},
            {"circularId": 2, "eventId": "event-a", "field": "second"},
            {"circularId": 3, "field": "without-event"},
        ],
    )
    write_jsonl(
        curated_path,
        [
            {"circularId": 4, "eventId": "event-a"},
            {"circularId": 5, "eventId": "event-b"},
            {"circularId": 6},
        ],
    )

    result = invoke_bsplit(randomized_path, curated_path, "--devel-split", "100")

    assert result.exit_code == 0
    records = [json.loads(line) for line in result.stdout.splitlines()]
    assert [record["circularId"] for record in records] == [1, 2, 3, 4, 5, 6]
    assert records[0] == {
        "circularId": 1,
        "eventId": "event-a",
        "is_devel": True,
        "is_curated": False,
        "is_split_curated": False,
    }
    assert records[0]["is_devel"] == records[1]["is_devel"] == records[3]["is_devel"]
    assert records[2]["is_devel"] is True
    assert records[4]["is_devel"] is None
    assert records[5]["is_devel"] is None
    assert records[2]["eventId"] is None
    assert set(records[0]) == {"circularId", "eventId", "is_devel", "is_curated", "is_split_curated"}
    assert [record["is_curated"] for record in records] == [False, False, False, True, True, True]
    assert [record["is_split_curated"] for record in records] == [False, False, False, False, True, True]


def test_zero_devel_split_assigns_all_randomized_records_to_validation(tmp_path):
    """A zero development percentage assigns every randomized group to validation."""
    randomized_path = tmp_path / "randomized.jsonl"
    curated_path = tmp_path / "curated.jsonl"
    write_jsonl(randomized_path, [{"circularId": 1, "eventId": "event-a"}, {"circularId": 2}])
    write_jsonl(curated_path, [{"circularId": 3, "eventId": "event-a"}])

    result = invoke_bsplit(randomized_path, curated_path, "--devel-split", "0")

    assert result.exit_code == 0
    assert [json.loads(line)["is_devel"] for line in result.stdout.splitlines()] == [False, False, False]


def test_new_records_do_not_change_existing_assignments(tmp_path):
    """Assignments depend only on each group key and seed."""
    randomized_path = tmp_path / "randomized.jsonl"
    expanded_path = tmp_path / "expanded.jsonl"
    curated_path = tmp_path / "curated.jsonl"
    initial_records = [{"circularId": 1, "eventId": "event-a"}, {"circularId": 2, "eventId": "event-b"}]
    write_jsonl(randomized_path, initial_records)
    write_jsonl(expanded_path, [*initial_records, {"circularId": 3, "eventId": "event-c"}])
    write_jsonl(curated_path, [])

    initial = invoke_bsplit(randomized_path, curated_path, "--seed", "7")
    expanded = invoke_bsplit(expanded_path, curated_path, "--seed", "7")

    assert initial.exit_code == 0
    assert expanded.exit_code == 0
    initial_assignments = {
        record["circularId"]: record["is_devel"] for record in map(json.loads, initial.stdout.splitlines())
    }
    expanded_assignments = {
        record["circularId"]: record["is_devel"] for record in map(json.loads, expanded.stdout.splitlines())
    }
    assert initial_assignments.items() <= expanded_assignments.items()


def test_rejects_invalid_options_and_randomized_records_without_group_key(tmp_path):
    """The CLI validates option ranges and randomized fallback identifiers."""
    randomized_path = tmp_path / "randomized.jsonl"
    curated_path = tmp_path / "curated.jsonl"
    write_jsonl(randomized_path, [{}])
    write_jsonl(curated_path, [])

    invalid_split = invoke_bsplit(randomized_path, curated_path, "--devel-split", "101")
    invalid_seed = invoke_bsplit(randomized_path, curated_path, "--seed", "not-a-number")
    missing_group_key = invoke_bsplit(randomized_path, curated_path)

    assert invalid_split.exit_code != 0
    assert "Invalid value for '--devel-split'" in invalid_split.output
    assert invalid_seed.exit_code != 0
    assert "Invalid value for '--seed'" in invalid_seed.output
    assert missing_group_key.exit_code != 0
    assert "missing circularId" in missing_group_key.output
