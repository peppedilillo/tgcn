"""Tests for scientific report models."""

from datetime import datetime
from datetime import timedelta
from datetime import timezone
from datetime import UTC

from pydantic import ValidationError
import pytest

from gcn_circular_parser.reports import Anchor
from gcn_circular_parser.reports import ClassificationEvent
from gcn_circular_parser.reports import ClassificationSource
from gcn_circular_parser.reports import EventClassification
from gcn_circular_parser.reports import EventTime
from gcn_circular_parser.reports import Fluence
from gcn_circular_parser.reports import Localization
from gcn_circular_parser.reports import LocalizationCircle
from gcn_circular_parser.reports import LocalizationElliptical
from gcn_circular_parser.reports import LocalizationPoint
from gcn_circular_parser.reports import LocalizationPolygon
from gcn_circular_parser.reports import LocalizationRectangular
from gcn_circular_parser.reports import Magnitude
from gcn_circular_parser.reports import PeakFlux
from gcn_circular_parser.reports import Redshift
from gcn_circular_parser.reports import SourceClassification
from gcn_circular_parser.reports import T90


def test_anchor_requires_non_empty_unique_non_negative_ids():
    """An anchor names distinct non-negative supporting segments."""
    assert Anchor(ids=[2, 0]) == Anchor(ids=[2, 0])

    with pytest.raises(ValidationError, match="at least 1 item"):
        Anchor(ids=[])
    with pytest.raises(ValidationError, match="greater than or equal to 0"):
        Anchor(ids=[-1])
    with pytest.raises(ValidationError, match="must be unique"):
        Anchor(ids=[1, 1])


def test_event_time_requires_utc():
    """Event times must already describe a UTC instant."""
    value = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)
    assert EventTime(value=value, anchor=Anchor(ids=[0])).value == value

    with pytest.raises(ValidationError, match="UTC"):
        EventTime(
            value=datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone(timedelta(hours=1))),
            anchor=Anchor(ids=[0]),
        )


def test_magnitude_requires_complete_uncertainty():
    """A magnitude uncertainty must include both directions."""
    with pytest.raises(ValidationError, match="both be set"):
        Magnitude(
            value=20.1,
            error_plus=0.1,
            error_minus=None,
            band="r",
            system="AB",
            time=None,
            anchor=Anchor(ids=[1]),
        )


def test_magnitude_normalizes_a_non_blank_band():
    """Band labels retain their content without surrounding whitespace."""
    magnitude = Magnitude(
        value=20.1,
        error_plus=None,
        error_minus=None,
        band="  VT_R ",
        system=None,
        time=None,
        anchor=Anchor(ids=[1]),
    )

    assert magnitude.band == "VT_R"
    assert magnitude.type == "magnitude"


def test_classifications_identify_their_subject_type():
    """Overlapping classification values remain unambiguous."""
    anchor = Anchor(ids=[0])

    event = EventClassification(value=ClassificationEvent.SPURIOUS, anchor=anchor)
    source = SourceClassification(value=ClassificationSource.SPURIOUS, anchor=anchor)

    assert event.subject_type == "event"
    assert source.subject_type == "source"


def test_required_report_values_cannot_be_null():
    """Event times and redshifts always carry normalized values."""
    with pytest.raises(ValidationError):
        EventTime(value=None, anchor=Anchor(ids=[0]))
    with pytest.raises(ValidationError):
        Redshift(value=None, error_plus=None, error_minus=None, anchor=Anchor(ids=[0]))


def test_redshift_requires_complete_positive_uncertainty():
    """Redshift uncertainty must be paired."""
    with pytest.raises(ValidationError, match="both be set"):
        Redshift(value=1.2, error_plus=0.1, error_minus=None, anchor=Anchor(ids=[0]))


def test_t90_requires_positive_complete_measurements():
    """T90 reports require a positive value and paired errors."""
    anchor = Anchor(ids=[0])

    with pytest.raises(ValidationError, match="greater than 0"):
        T90(value=0, error_plus=None, error_minus=None, anchor=anchor)
    with pytest.raises(ValidationError, match="both be set"):
        T90(value=1, error_plus=0.1, error_minus=None, anchor=anchor)


def test_fluence_requires_a_complete_ordered_energy_band():
    """Fluence reports require positive errors and complete, ordered bands."""
    anchor = Anchor(ids=[0])

    with pytest.raises(ValidationError, match="greater than 0"):
        Fluence(value=0, error_plus=None, error_minus=None, band_low=None, band_hi=None, anchor=anchor)
    with pytest.raises(ValidationError, match="both be set"):
        Fluence(value=1e-7, error_plus=1e-8, error_minus=None, band_low=None, band_hi=None, anchor=anchor)
    with pytest.raises(ValidationError, match="band bounds"):
        Fluence(value=1e-7, error_plus=None, error_minus=None, band_low=10, band_hi=None, anchor=anchor)
    with pytest.raises(ValidationError, match="lower bound"):
        Fluence(value=1e-7, error_plus=None, error_minus=None, band_low=120, band_hi=10, anchor=anchor)


def test_peak_flux_requires_valid_measurement_details():
    """Peak photon fluxes require paired errors, bands, and positive duration."""
    anchor = Anchor(ids=[0])

    with pytest.raises(ValidationError, match="greater than 0"):
        PeakFlux(
            value=0,
            error_plus=None,
            error_minus=None,
            band_low=None,
            band_hi=None,
            duration=None,
            anchor=anchor,
        )
    with pytest.raises(ValidationError, match="both be set"):
        PeakFlux(
            value=21,
            error_plus=1,
            error_minus=None,
            band_low=None,
            band_hi=None,
            duration=None,
            anchor=anchor,
        )
    with pytest.raises(ValidationError, match="band bounds"):
        PeakFlux(
            value=21,
            error_plus=None,
            error_minus=None,
            band_low=10,
            band_hi=None,
            duration=None,
            anchor=anchor,
        )
    with pytest.raises(ValidationError, match="greater than 0"):
        PeakFlux(
            value=21,
            error_plus=None,
            error_minus=None,
            band_low=None,
            band_hi=None,
            duration=0,
            anchor=anchor,
        )


def test_magnitude_allows_an_unknown_band():
    """A measurement can omit its band when the circular does not state one."""
    magnitude = Magnitude(
        value=20.1,
        error_plus=None,
        error_minus=None,
        band=None,
        system=None,
        time=None,
        anchor=Anchor(ids=[1]),
    )

    assert magnitude.band is None


def test_localization_geometry_rejects_invalid_shapes():
    """Ellipse axes and polygon vertices describe valid geometries."""
    with pytest.raises(ValidationError, match="semi_minor"):
        LocalizationElliptical(
            kind="elliptical",
            ra=1,
            dec=2,
            semi_major=0.1,
            semi_minor=0.2,
            position_angle=None,
            confidence_level=None,
        )
    with pytest.raises(ValidationError, match="distinct"):
        LocalizationPolygon(
            kind="polygon",
            vertices=[{"ra": 1, "dec": 2}, {"ra": 3, "dec": 4}, {"ra": 1, "dec": 2}],
            confidence_level=None,
        )


def test_localization_strings_describe_each_geometry():
    """Localizations show their shape, coordinates, and confidence."""
    anchor = Anchor(ids=[0])

    assert str(Localization(value=None, anchor=anchor)) == "Localization: not reported"
    assert str(Localization(value=LocalizationPoint(kind="point", ra=1, dec=2), anchor=anchor)) == (
        "Localization: point at RA 1°, Dec 2°"
    )
    assert (
        str(
            Localization(
                value=LocalizationCircle(kind="circle", ra=1, dec=2, radius=0.1, confidence_level=0.9),
                anchor=anchor,
            )
        )
        == "Localization: circle at RA 1°, Dec 2° (radius 0.1°; 90% confidence)"
    )
    assert (
        str(
            Localization(
                value=LocalizationRectangular(
                    kind="rectangular",
                    ra=1,
                    dec=2,
                    ra_error_plus=0.1,
                    ra_error_minus=0.2,
                    dec_error_plus=0.3,
                    dec_error_minus=0.4,
                    confidence_level=None,
                ),
                anchor=anchor,
            )
        )
        == "Localization: rectangle at RA 1°, Dec 2° (RA +0.1°/-0.2°; Dec +0.3°/-0.4°)"
    )
    assert str(
        Localization(
            value=LocalizationElliptical(
                kind="elliptical",
                ra=1,
                dec=2,
                semi_major=0.3,
                semi_minor=0.2,
                position_angle=45,
                confidence_level=0.5,
            ),
            anchor=anchor,
        )
    ) == (
        "Localization: ellipse at RA 1°, Dec 2° (semi-major 0.3°; semi-minor 0.2°; "
        "position angle 45°; 50% confidence)"
    )
    assert (
        str(
            Localization(
                value=LocalizationPolygon(
                    kind="polygon",
                    vertices=[{"ra": 1, "dec": 2}, {"ra": 3, "dec": 4}, {"ra": 5, "dec": 6}],
                    confidence_level=0.9,
                ),
                anchor=anchor,
            )
        )
        == "Localization: polygon (RA 1°, Dec 2°; RA 3°, Dec 4°; RA 5°, Dec 6°; 90% confidence)"
    )


def test_report_strings_show_human_readable_measurements():
    """Reports omit anchors while retaining their scientific values."""
    anchor = Anchor(ids=[0])

    assert str(EventClassification(value=ClassificationEvent.LONG_GRB, anchor=anchor)) == (
        "Event classification: Long GRB"
    )
    assert str(SourceClassification(value=ClassificationSource.X_RAY_SOURCE, anchor=anchor)) == (
        "Source classification: X-ray Source"
    )
    assert str(EventTime(value=datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC), anchor=anchor)) == (
        "Event time: 2026-01-02 03:04:05 UTC"
    )
    assert (
        str(
            Magnitude(
                value=20.1,
                error_plus=0.1,
                error_minus=0.1,
                band="r",
                system="AB",
                time=datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC),
                anchor=anchor,
            )
        )
        == "Magnitude: r = 20.1 ± 0.1 AB at 2026-01-02 03:04:05 UTC"
    )
    assert str(Redshift(value=1.2, error_plus=0.1, error_minus=0.2, anchor=anchor)) == "Redshift: z = 1.2 +0.1/-0.2"
    assert str(T90(value=18, error_plus=2, error_minus=2, anchor=anchor)) == "T90: 18 ± 2 s"
    assert (
        str(Fluence(value=2.9e-7, error_plus=2e-8, error_minus=2e-8, band_low=4, band_hi=120, anchor=anchor))
        == "Fluence: 2.9e-7 ± 2e-8 erg/cm² (4–120 keV)"
    )
    assert (
        str(
            PeakFlux(
                value=21,
                error_plus=1,
                error_minus=1,
                band_low=10,
                band_hi=1000,
                duration=0.064,
                anchor=anchor,
            )
        )
        == "Peak flux: 21 ± 1 ph/cm²/s (10–1000 keV; 64 ms)"
    )


def test_report_strings_limit_numbers_to_three_decimal_places():
    """Report values round to three decimal places without trailing zeroes."""
    anchor = Anchor(ids=[0])

    assert (
        str(
            Localization(
                value=LocalizationCircle(
                    kind="circle",
                    ra=123.45678,
                    dec=-0.0004,
                    radius=0.12345,
                    confidence_level=0.876543,
                ),
                anchor=anchor,
            )
        )
        == "Localization: circle at RA 123.457°, Dec 0° (radius 0.123°; 87.654% confidence)"
    )
    assert (
        str(
            Magnitude(
                value=20.12356,
                error_plus=0.00444,
                error_minus=0.00666,
                band=None,
                system=None,
                time=None,
                anchor=anchor,
            )
        )
        == "Magnitude: 20.124 +0.004/-0.007"
    )
    assert str(Redshift(value=1.23456, error_plus=None, error_minus=None, anchor=anchor)) == "Redshift: z = 1.235"
    assert str(T90(value=18.12356, error_plus=None, error_minus=None, anchor=anchor)) == "T90: 18.124 s"
    assert (
        str(Fluence(value=1.23456e-6, error_plus=None, error_minus=None, band_low=None, band_hi=None, anchor=anchor))
        == "Fluence: 1.235e-6 erg/cm²"
    )
    assert (
        str(
            PeakFlux(
                value=21.12356,
                error_plus=None,
                error_minus=None,
                band_low=None,
                band_hi=None,
                duration=1.23456,
                anchor=anchor,
            )
        )
        == "Peak flux: 21.124 ph/cm²/s (1.235 s)"
    )
