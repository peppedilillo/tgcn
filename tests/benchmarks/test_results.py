"""Compatibility reading for benchmark result envelopes."""

import json

import click
import pytest

from gcn_circular_tools.benchmarks._results import read_results


@pytest.mark.parametrize("enveloped", [False, True])
def test_reads_result_data_and_preserves_line_numbers(tmp_path, enveloped):
    """Both formats expose identical data at the original physical line."""
    path = tmp_path / "results.jsonl"
    data = {"circularId": 1, "lines": []}
    record = {"meta": [], "data": data} if enveloped else data
    path.write_text("\n" + json.dumps(record) + "\n")
    (result,) = read_results(path)
    assert result.content == data
    assert result.line_number == 2


@pytest.mark.parametrize("record", [{"meta": []}, {"data": None}, {"data": []}])
def test_rejects_envelopes_without_object_data(tmp_path, record):
    """Malformed data reports the file and physical line."""
    path = tmp_path / "results.jsonl"
    path.write_text("\n" + json.dumps(record))
    with pytest.raises(click.ClickException, match=r"results.jsonl:2: data must be a JSON object"):
        read_results(path)
