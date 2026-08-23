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
from gcn_circular_parser.reports import LocalizationElliptical
from gcn_circular_parser.reports import LocalizationPolygon
from gcn_circular_parser.reports import Magnitude
from gcn_circular_parser.reports import Redshift
from gcn_circular_parser.reports import SourceClassification


def test_anchor_is_an_ordered_inclusive_range():
    """An anchor cannot end before it starts."""
    assert Anchor(start=2, end=3) == Anchor(start=2, end=3)

    with pytest.raises(ValidationError, match="cannot precede"):
        Anchor(start=3, end=2)


def test_event_time_requires_utc():
    """Event times must already describe a UTC instant."""
    value = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)
    assert EventTime(value=value, anchor=Anchor(start=0, end=0)).value == value

    with pytest.raises(ValidationError, match="UTC"):
        EventTime(
            value=datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone(timedelta(hours=1))),
            anchor=Anchor(start=0, end=0),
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
            anchor=Anchor(start=1, end=1),
        )


def test_magnitude_normalizes_a_non_blank_band():
    """Band labels retain their content without surrounding whitespace."""
    magnitude = Magnitude(
        value=20.1,
        error_plus=None,
        error_minus=None,
        band="  VT_R ",
        system=None,
        anchor=Anchor(start=1, end=1),
    )

    assert magnitude.band == "VT_R"
    assert magnitude.type == "magnitude"


def test_classifications_identify_their_subject_type():
    """Overlapping classification values remain unambiguous."""
    anchor = Anchor(start=0, end=0)

    event = EventClassification(value=ClassificationEvent.SPURIOUS, anchor=anchor)
    source = SourceClassification(value=ClassificationSource.SPURIOUS, anchor=anchor)

    assert event.subject_type == "event"
    assert source.subject_type == "source"


def test_redshift_requires_complete_positive_uncertainty():
    """Redshift uncertainty must be paired and requires a value."""
    with pytest.raises(ValidationError, match="require a redshift value"):
        Redshift(value=None, error_plus=0.1, error_minus=0.1, anchor=Anchor(start=0, end=0))
    with pytest.raises(ValidationError, match="both be set"):
        Redshift(value=1.2, error_plus=0.1, error_minus=None, anchor=Anchor(start=0, end=0))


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
