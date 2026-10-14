"""Matching priority and ambiguity in benchmark quantities."""

from _reported_samples import magnitude, radio_flux
from gcn_circular_parser import reported

from gcn_circular_tools.benchmarks import match_quantities
from gcn_circular_tools.benchmarks import Quantity
from gcn_circular_parser import normalized


def quantity(identifier, source, band, circular_id=1, quantity_type="magnitude"):
    value = normalized.normalize(magnitude(0, band=band), reference_year=2026)
    return Quantity(identifier, source, circular_id, quantity_type, value)


def test_exact_matches_are_independent_of_prediction_order():
    result = match_quantities(
        [
            quantity(0, "label", "g"),
            quantity(1, "label", "r"),
            quantity(2, "prediction", "r"),
            quantity(3, "prediction", "g"),
        ]
    )
    assert result.pairs == [(0, 3, "full", False), (1, 2, "full", False)]


def test_exact_pass_resolves_remaining_pair_before_fallback():
    result = match_quantities(
        [
            quantity(0, "label", "g"),
            quantity(1, "label", "r"),
            quantity(2, "prediction", "r"),
            quantity(3, "prediction", "i"),
        ]
    )
    assert result.pairs == [(1, 2, "full", False), (0, 3, "central", False)]


def test_fallback_counts_do_not_shrink_during_matching():
    result = match_quantities(
        [
            quantity(0, "label", "g"),
            quantity(1, "label", "r"),
            quantity(2, "prediction", "i"),
            quantity(3, "prediction", "z"),
        ]
    )
    assert len(result.pairs) == 2
    assert all(pair.ambiguous for pair in result.pairs)


def test_identical_predictions_are_consumed_once():
    result = match_quantities(
        [
            quantity(0, "label", "g"),
            quantity(1, "label", "g"),
            quantity(2, "prediction", "g"),
        ]
    )
    assert result.pairs == [(0, 2, "full", False)]


def test_matching_stays_within_circular_and_type():
    assert (
        match_quantities(
            [
                quantity(0, "label", "g"),
                quantity(1, "prediction", "g", circular_id=2),
                quantity(2, "prediction", "g", quantity_type="other"),
            ]
        ).pairs
        == []
    )


def test_radio_matching_distinguishes_flux_density_from_per_beam_brightness():
    label = normalized.normalize(radio_flux(unit="uJy"))
    prediction = normalized.normalize(radio_flux(unit="uJy/beam"))

    result = match_quantities(
        [
            Quantity(0, "label", 1, "radio_flux", label),
            Quantity(1, "prediction", 1, "radio_flux", prediction),
        ]
    )

    assert result.pairs == []


def test_radio_central_match_ignores_observing_metadata():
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
            measurement="integrated",
            frequency=reported.Frequency(
                value=reported.UnsignedNumericToken(text="10", segment_id=0),
                unit="gigahertz",
            ),
        )
    )

    result = match_quantities(
        [
            Quantity(0, "label", 1, "radio_flux", label),
            Quantity(1, "prediction", 1, "radio_flux", prediction),
        ]
    )

    assert result.pairs == [(0, 1, "central", False)]


def test_candidate_group_includes_unmatched_extras():
    result = match_quantities(
        [
            quantity(0, "label", "g"),
            quantity(1, "prediction", "r"),
            quantity(2, "prediction", "i"),
        ]
    )
    assert result.ambiguous_groups == [([0], [1, 2])]
    assert len(result.pairs) == 1
