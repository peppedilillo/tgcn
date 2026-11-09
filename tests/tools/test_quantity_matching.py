"""Exact quantity matching in the benchmark notebook."""

from pathlib import Path
import runpy

from _reported_samples import magnitude
from _reported_samples import radio_flux
import pytest

from gcn_circular_parser import normalized
from gcn_circular_parser import reported


@pytest.fixture(scope="module")
def notebook():
    """Load the notebook's matching code with the committed benchmark data."""
    root = Path(__file__).resolve().parents[2]
    with pytest.MonkeyPatch.context() as patch:
        patch.chdir(root)
        return runpy.run_path(str(root / "benchmarks/notebooks/quantities.py"))


@pytest.fixture
def match_quantities(notebook):
    return notebook["match_quantities"]


@pytest.fixture
def quantity(notebook):
    def make(identifier, source, band, circular_id=1, quantity_type="magnitude"):
        value = normalized.normalize(magnitude(0, band=band), reference_year=2026)
        return notebook["Quantity"](identifier, source, circular_id, quantity_type, value)

    return make


def test_exact_matches_are_independent_of_prediction_order(match_quantities, quantity):
    result = match_quantities(
        [
            quantity(0, "label", "g"),
            quantity(1, "label", "r"),
            quantity(2, "prediction", "r"),
            quantity(3, "prediction", "g"),
        ]
    )
    assert result == [(0, 3), (1, 2)]


def test_equal_central_values_with_different_attributes_do_not_match(match_quantities, quantity):
    result = match_quantities([quantity(0, "label", "g"), quantity(1, "prediction", "r")])

    assert result == []


@pytest.mark.parametrize("sources", [("label", "label", "prediction"), ("label", "prediction", "prediction")])
def test_each_quantity_is_matched_at_most_once(match_quantities, quantity, sources):
    result = match_quantities([quantity(i, source, "g") for i, source in enumerate(sources)])

    assert result == [(0, sources.index("prediction"))]


@pytest.mark.parametrize("other_group", [{"circular_id": 2}, {"quantity_type": "other"}])
def test_matching_stays_within_circular_and_type(match_quantities, quantity, other_group):
    result = match_quantities([quantity(0, "label", "g"), quantity(1, "prediction", "g", **other_group)])

    assert result == []


def test_radio_matching_distinguishes_flux_density_from_per_beam_brightness(notebook, match_quantities):
    Quantity = notebook["Quantity"]
    label = normalized.normalize(radio_flux(unit="uJy"))
    prediction = normalized.normalize(radio_flux(unit="uJy/beam"))

    result = match_quantities(
        [Quantity(0, "label", 1, "radio_flux", label), Quantity(1, "prediction", 1, "radio_flux", prediction)]
    )

    assert result == []


def test_radio_matching_requires_equal_observing_metadata(notebook, match_quantities):
    Quantity = notebook["Quantity"]
    label = normalized.normalize(
        radio_flux(
            frequency=reported.Frequency(
                value=reported.UnsignedNumericToken(text="6", segment_id=0),
                unit="gigahertz",
            )
        )
    )
    prediction = normalized.normalize(
        radio_flux(
            frequency=reported.Frequency(
                value=reported.UnsignedNumericToken(text="10", segment_id=0),
                unit="gigahertz",
            )
        )
    )

    result = match_quantities(
        [Quantity(0, "label", 1, "radio_flux", label), Quantity(1, "prediction", 1, "radio_flux", prediction)]
    )

    assert result == []
