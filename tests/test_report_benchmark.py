"""Tests for the report extraction benchmark."""

from pathlib import Path
from typing import Literal

from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import StrictInt
from pydantic import TypeAdapter

from gcn_circular_parser.reports import Report

REPORT_GOLD = Path(__file__).parent / "benchmarks" / "report_gold.json"


class _BenchmarkCase(BaseModel):
    model_config = ConfigDict(extra="forbid")

    number: StrictInt
    split: Literal["development", "holdout"]
    reports: list[Report]


def test_report_gold_matches_the_current_report_schema():
    """Every gold report remains valid under the production models."""
    TypeAdapter(list[_BenchmarkCase]).validate_json(REPORT_GOLD.read_bytes())
