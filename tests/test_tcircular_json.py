"""JSON persistence for normalized scientific results and parser provenance."""

from datetime import timedelta
from datetime import timezone
from datetime import tzinfo
from datetime import UTC
from decimal import Decimal
import json
from uuid import UUID

from _llm_samples import COMPLETED_AT
from _reported_samples import event_duration
from _reported_samples import event_time
from _reported_samples import fluence
from _reported_samples import flux
from _reported_samples import localization
from _reported_samples import magnitude
from _reported_samples import radio_flux
from _reported_samples import redshift
from pydantic import ValidationError
import pytest

from tgcn import claims
from tgcn import normalized
from tgcn import TypedCircular
from tgcn.instruments import Instrument
from tgcn.parser import Info
from tgcn.parser import InfoCall
from tgcn.segmenter import Segment
from tgcn.units import UnitRadioFlux


def make_tcircular(claims, *, calls=(), circular_version=None):
    return TypedCircular(
        info=Info(
            id=UUID("00000000-0000-4000-8000-000000000001"),
            circularId=123,
            circular_version=circular_version,
            completed_at=COMPLETED_AT,
            version="0.0.1",
            version_parser="accordion",
            calls=calls,
        ),
        claims=claims,
    )


def tcircular_with(*quantities):
    """Wrap quantities in a claim with source identity and classification."""
    return make_tcircular(
        [
            claims.Claim[normalized.Quantity](
                subject=claims.Subject(id="source", aliases=["GRB α"], citations=[123]),
                propositions=[
                    claims.Proposition(
                        statement=claims.Not(statement=claims.Classification(name=claims.SciClass.STAR)),
                        qualifier=claims.Qualifier.UNCERTAIN,
                    ),
                ],
                quantities=quantities,
            ),
        ]
    )


@pytest.mark.parametrize(
    "source",
    [
        pytest.param(localization(0), id="localization"),
        pytest.param(event_time(0), id="detection-time"),
        pytest.param(event_duration(0), id="t90"),
        pytest.param(event_duration(0, definition="t50"), id="t50"),
        pytest.param(magnitude(0), id="magnitude"),
        pytest.param(magnitude(0, is_upper_limit=True), id="magnitude-limit"),
        pytest.param(redshift(0), id="redshift"),
        pytest.param(flux(0), id="he-flux"),
        pytest.param(flux(0, kind="upper_limit"), id="he-flux-limit"),
        pytest.param(fluence(0), id="fluence"),
        pytest.param(radio_flux(0), id="radio-flux"),
        pytest.param(radio_flux(0, kind="upper_limit"), id="radio-flux-limit"),
    ],
)
def test_every_quantity_roundtrips_with_its_type_and_provenance(source):
    """Import preserves each quantity's identity, values, and supporting spans."""
    source = source.model_copy(update={"instruments": [Instrument.SWIFT_BAT]})
    quantity = normalized.normalize(source, segments=[Segment(id=0, value="source", kind="other", reference=(4, 10))])
    original = tcircular_with(quantity)

    restored = TypedCircular.from_json(original.to_json())
    (result,) = restored.claims[0].quantities

    assert restored.claims == original.claims
    assert json.loads(restored.to_json()) == json.loads(original.to_json())
    assert type(result) is type(quantity)
    assert hash(result) == hash(quantity)
    assert result.references == ((4, 10),)
    value = result.quantity if isinstance(result, normalized.UpperLimit) else result
    assert value.instruments == (Instrument.SWIFT_BAT,)
    if isinstance(quantity, normalized.UpperLimit):
        assert type(result.quantity) is type(quantity.quantity)


@pytest.fixture(params=[magnitude, flux, radio_flux], ids=["magnitude", "he-flux", "radio-flux"])
def limit_quantity(request):
    """Return a supported upper-limit quantity with source provenance."""
    return normalized.normalize(
        request.param(0),
        segments=[Segment(id=0, value="source", kind="other", reference=(12, 30))],
    )


def test_unparameterized_upper_limit_roundtrip(limit_quantity):
    """A directly constructed wrapper restores its nested model from JSON."""
    original = normalized.UpperLimit(quantity=limit_quantity)

    restored = normalized.UpperLimit.model_validate_json(original.model_dump_json())

    assert type(restored.quantity) is type(limit_quantity)
    assert restored == original
    assert restored.references == ((12, 30),)
    assert hash(restored) == hash(original)


def test_explicit_upper_limit_roundtrip(limit_quantity):
    """Explicit quantity types retain the same JSON round-trip behavior."""
    wrapper = normalized.UpperLimit[type(limit_quantity)]
    original = wrapper(quantity=limit_quantity)

    restored = wrapper.model_validate_json(original.model_dump_json())

    assert type(restored.quantity) is type(limit_quantity)
    assert restored == original
    assert restored.references == ((12, 30),)


def test_default_upper_limit_validates_nested_python_data(limit_quantity):
    """Python dictionaries also become validated models with the default type."""
    restored = normalized.UpperLimit.model_validate({"quantity": limit_quantity.model_dump(mode="json")})

    assert restored.quantity == limit_quantity
    assert restored.references == ((12, 30),)


def test_default_upper_limit_rejects_invalid_nested_values(limit_quantity):
    """Known nested type tags do not bypass numeric validation."""
    quantity = limit_quantity.model_dump(mode="json")
    quantity["value"] = "not a number"

    with pytest.raises(ValidationError):
        normalized.UpperLimit.model_validate_json(json.dumps({"quantity": quantity}))


@pytest.mark.parametrize("quantity", [{}, {"type": "Unknown"}, {"type": "Redshift", "value": "0.5"}])
def test_default_upper_limit_rejects_missing_or_unsupported_quantity_tags(quantity):
    """The default generic type accepts only the supported nested quantities."""
    with pytest.raises(ValidationError):
        normalized.UpperLimit.model_validate_json(json.dumps({"quantity": quantity}))


def test_explicit_upper_limit_rejects_unsupported_payload_type():
    with pytest.raises(ValidationError, match="Upper limit requires"):
        normalized.UpperLimit[int](quantity=3)


@pytest.mark.parametrize(
    "value",
    [
        normalized.Confidence(kind="percent", value=Decimal("90")),
        normalized.EnergyBand(start=Decimal("15"), end=Decimal("150")),
        normalized.TimePoint(month=2, day=29),
        normalized.TimePoint(hour=3, minute=4),
        normalized.TimeRelative(offset=Decimal("12.30"), t0=normalized.TimePoint(hour=3, minute=4)),
        normalized.TimeInterval(start=normalized.TimeRelative(offset=Decimal("-2"))),
        normalized.TimeInterval(end=normalized.TimePoint(year=2026, month=1, day=2)),
        normalized.Frequency(value=Decimal("4.82")),
        normalized.TimeDuration(value=Decimal("0.064")),
        normalized.FrequencyRange(start=Decimal("4.82"), end=Decimal("5.33")),
        normalized.ImageRMS(value=Decimal("0.0000053"), unit=UnitRadioFlux.JANSKY_PER_BEAM),
        normalized.Point(ra=Decimal("1.20"), dec=Decimal("-2.30")),
        normalized.SystematicMixtureComponent(error=Decimal("0.1"), weight=Decimal("0.5")),
    ],
    ids=lambda value: type(value).__name__,
)
def test_nested_values_have_native_pydantic_json_roundtrips(value):
    """Helper values expose the same model API as top-level quantities."""
    restored = type(value).model_validate_json(value.model_dump_json())

    assert restored == value
    assert hash(restored) == hash(value)


RA = Decimal("12.30")
DEC = Decimal("-4.50")


@pytest.mark.parametrize(
    "geometry",
    [
        normalized.Point(ra=RA, dec=DEC),
        normalized.Circle(ra=RA, dec=DEC, radius=Decimal("0.5")),
        normalized.Rectangle(
            ra=RA,
            dec=DEC,
            ra_minus=Decimal("1"),
            ra_plus=Decimal("2"),
            dec_minus=Decimal("3"),
            dec_plus=Decimal("4"),
        ),
        normalized.Ellipse(ra=RA, dec=DEC, semi_major=Decimal("2"), semi_minor=Decimal("1"), orientation=None),
        normalized.Polygon(
            vertices=(
                normalized.Point(ra=RA, dec=DEC),
                normalized.Point(ra=Decimal("13"), dec=Decimal("-4")),
                normalized.Point(ra=Decimal("13"), dec=Decimal("-5")),
            ),
            center=normalized.Point(ra=RA, dec=DEC),
        ),
        normalized.Annulus(ra=RA, dec=DEC, inner_radius=Decimal("0.5"), outer_radius=Decimal("1")),
    ],
    ids=lambda value: type(value).__name__,
)
@pytest.mark.parametrize(
    "systematics",
    [
        None,
        normalized.RadialSystematic(error=Decimal("0.1")),
        normalized.SystematicMixture(
            components=(
                normalized.SystematicMixtureComponent(error=Decimal("0.1"), weight=Decimal("0.5")),
                normalized.SystematicMixtureComponent(error=Decimal("0.2"), weight=Decimal("0.5")),
            )
        ),
    ],
    ids=lambda value: type(value).__name__,
)
def test_localization_roundtrip_preserves_geometry_and_systematics(geometry, systematics):
    """Nested unions retain the selected geometry and systematic-error model."""
    quantity = normalized.Localization(
        geometry=geometry,
        confidence=normalized.Confidence(kind="percent", value=Decimal("90")),
        error_role="statistical",
        instruments=(),
        systematics=systematics,
    )

    restored = TypedCircular.from_json(tcircular_with(quantity).to_json()).claims[0].quantities[0]

    assert restored == quantity
    assert type(restored.geometry) is type(geometry)
    assert type(restored.systematics) is type(systematics)


def test_json_preserves_decimal_precision_and_scale():
    """Export never converts scientific values through binary floats."""
    text = "0.1234567890123456789012345678900"
    original = tcircular_with(normalized.normalize(redshift(0, text=text)))

    payload = original.to_json()
    restored = TypedCircular.from_json(payload).claims[0].quantities[0]

    assert json.loads(payload)["claims"][0]["quantities"][0]["value"] == text
    assert restored.value.as_tuple() == Decimal(text).as_tuple()


@pytest.mark.parametrize("encode", [str, str.encode], ids=["text", "bytes"])
def test_empty_results_roundtrip(encode):
    """Both JSON input forms restore a successful empty result."""
    restored = TypedCircular.from_json(encode(make_tcircular([]).to_json()))

    assert restored.claims == ()
    assert restored.info.calls == ()


def test_json_preserves_claim_order_and_duplicates():
    """Persistence preserves every claim in source order."""
    first = tcircular_with(normalized.normalize(redshift(0))).claims[0]
    second = first.model_copy(update={"subject": claims.Subject(id="other")})
    original = make_tcircular([second, first, second])

    assert TypedCircular.from_json(original.to_json()).claims == original.claims


def test_saved_tcircular_restores_provenance_and_navigation():
    source = tcircular_with(normalized.normalize(magnitude(0))).claims[0]
    host = claims.Claim[normalized.Quantity](
        subject=claims.Subject(id="host"),
        propositions=[claims.Proposition(statement=claims.Relation(kind="host", to="source"))],
    )
    call = InfoCall(
        completed_at=COMPLETED_AT,
        stage="claims",
        success=True,
        model="test",
    )
    original = make_tcircular((source, host), calls=(call,), circular_version=2)

    restored = TypedCircular.from_json(original.to_json())

    assert restored.info == original.info
    assert restored.claims == original.claims
    assert restored.view().subject("source").hosts().selected == (host,)


def test_import_accepts_tcircular_without_event_id():
    """Typed circulars saved before event IDs were recorded still load."""
    payload = json.loads(make_tcircular(()).to_json())
    del payload["info"]["eventId"]

    assert TypedCircular.from_json(json.dumps(payload)).info.eventId is None


@pytest.mark.parametrize("payload", ["bad json", "[]", "{}", '{"claims":[]}', '{"claims":[],"version":"old"}'])
def test_import_rejects_invalid_or_legacy_payloads(payload):
    """A complete typed circular requires both claims and run information."""
    with pytest.raises(ValidationError):
        TypedCircular.from_json(payload)


@pytest.mark.parametrize("field", ["id", "completed_at"])
def test_import_requires_original_provenance(field):
    """Importing an incomplete typed circular cannot generate replacement provenance."""
    payload = json.loads(make_tcircular(()).to_json())
    del payload["info"][field]

    with pytest.raises(ValidationError) as caught:
        TypedCircular.from_json(json.dumps(payload))

    assert caught.value.errors()[0]["loc"] == ("info", field)
    assert caught.value.errors()[0]["type"] == "missing"


def test_import_rejects_tcircular_id_with_wrong_uuid_version():
    """Typed circular identifiers must be version 4 UUIDs."""
    payload = json.loads(make_tcircular(()).to_json())
    payload["info"]["id"] = "00000000-0000-1000-8000-000000000001"

    with pytest.raises(ValidationError) as caught:
        TypedCircular.from_json(json.dumps(payload))

    assert caught.value.errors()[0]["type"] == "uuid_version"


def test_import_rejects_completion_without_timezone():
    """A typed circular's completion time must identify its timezone."""
    payload = json.loads(make_tcircular(()).to_json())
    payload["info"]["completed_at"] = "2026-01-01T00:00:00"

    with pytest.raises(ValidationError) as caught:
        TypedCircular.from_json(json.dumps(payload))

    assert caught.value.errors()[0]["type"] == "timezone_aware"


def test_import_rejects_extra_tcircular_fields():
    payload = json.loads(make_tcircular(()).to_json())
    payload["context"] = []
    with pytest.raises(ValidationError, match="context"):
        TypedCircular.from_json(json.dumps(payload))


@pytest.mark.parametrize("tag", [None, "Unknown", "T50"])
def test_import_rejects_missing_unknown_or_incompatible_quantity_tags(tag):
    """A quantity must identify its type and provide that type's fields."""
    payload = json.loads(tcircular_with(normalized.normalize(magnitude(0))).to_json())
    quantity = payload["claims"][0]["quantities"][0]
    if tag is None:
        del quantity["type"]
    else:
        quantity["type"] = tag

    with pytest.raises(ValidationError):
        TypedCircular.from_json(json.dumps(payload))


def test_import_runs_scientific_validation():
    """A known type tag cannot bypass geometry validation."""
    original = tcircular_with(
        normalized.Localization(
            geometry=normalized.Circle(ra=RA, dec=DEC, radius=Decimal("1")),
            confidence=None,
            error_role=None,
            instruments=(),
        )
    )
    payload = json.loads(original.to_json())
    payload["claims"][0]["quantities"][0]["geometry"]["radius"] = "0"

    with pytest.raises(ValidationError, match="Circle radius"):
        TypedCircular.from_json(json.dumps(payload))


@pytest.mark.parametrize(
    ("source", "field", "unit", "error"),
    [
        (flux, "energy_band", "kiloelectronvolt", "Energy band start"),
        (radio_flux, "frequency", "gigahertz", "Frequency range start"),
    ],
)
def test_import_rejects_reversed_spectral_endpoints(source, field, unit, error):
    payload = json.loads(tcircular_with(normalized.normalize(source(0))).to_json())
    payload["claims"][0]["quantities"][0][field] = {"start": "2", "end": "1", "unit": unit}

    with pytest.raises(ValidationError, match=error):
        TypedCircular.from_json(json.dumps(payload))


def test_import_accepts_omitted_redshift_method():
    quantity = {"type": "Redshift", "value": "0.3", "instruments": []}
    payload = {
        "info": make_tcircular(()).info.model_dump(mode="json"),
        "claims": [{"subject": {"id": "source"}, "propositions": [], "quantities": [quantity]}],
    }

    omitted = TypedCircular.from_json(json.dumps(payload))
    quantity["method"] = None
    explicit_null = TypedCircular.from_json(json.dumps(payload))

    assert omitted.claims == explicit_null.claims
    assert omitted.to_json() == explicit_null.to_json()


def test_import_rejects_extra_quantity_fields():
    """Unknown fields inside a quantity are not silently discarded."""
    payload = json.loads(tcircular_with(normalized.normalize(redshift(0))).to_json())
    payload["claims"][0]["quantities"][0]["unexpected"] = "value"

    with pytest.raises(ValidationError, match="unexpected"):
        TypedCircular.from_json(json.dumps(payload))


def test_normalized_models_validate_python_input():
    """The public model API coerces typed values and freezes collections."""
    value = normalized.Redshift.model_validate(
        {
            "value": "0.50",
            "err_lower": "0.01",
            "err_upper": "0.02",
            "method": None,
            "instruments": ["SWIFT_BAT"],
        }
    )

    assert value.value == Decimal("0.50")
    assert (value.err_lower, value.err_upper) == (Decimal("0.01"), Decimal("0.02"))
    assert value.instruments == (Instrument.SWIFT_BAT,)
    assert normalized.Redshift.model_validate_json(value.model_dump_json()) == value


@pytest.mark.parametrize("offset", [None, 0, 19800, -12600])
def test_timezone_roundtrip_preserves_fixed_offsets_and_unresolved_zones(offset):
    """A zone is stored as UTC-offset seconds, with null remaining unresolved."""
    zone = None if offset is None else timezone(timedelta(seconds=offset))
    value = normalized.TimePoint(hour=3, minute=4, second=Decimal("5.123456789"), timezone=zone)

    payload = value.model_dump_json()
    restored = normalized.TimePoint.model_validate_json(payload)

    assert json.loads(payload)["timezone"] == offset
    assert restored == value
    if offset == 0:
        assert restored.timezone is UTC


@pytest.mark.parametrize("offset", [True, "UTC", 0.5, 86400, -86400, 10**30])
def test_timezone_import_requires_a_valid_integer_offset(offset):
    """Invalid offsets are rejected rather than rounded or guessed."""
    with pytest.raises(ValidationError):
        normalized.TimePoint.model_validate_json(json.dumps({"hour": 3, "minute": 4, "timezone": offset}))


class DateDependentZone(tzinfo):
    def utcoffset(self, dt):
        if dt is None:
            return None
        return timedelta(hours=1 if dt.month < 7 else 2)


@pytest.mark.parametrize("zone", [timezone(timedelta(microseconds=1)), DateDependentZone()])
def test_timepoint_rejects_timezones_it_cannot_serialize(zone):
    with pytest.raises(ValidationError, match="fixed whole-second"):
        normalized.TimePoint(hour=3, minute=4, timezone=zone)


def test_normalized_claims_expose_a_json_schema():
    """Arbitrary Python time zones do not prevent model schema generation."""
    schema = claims.Claim[normalized.Quantity].model_json_schema()

    assert schema["type"] == "object"


def test_normalized_redshift_schema_allows_omitted_method():
    schema = claims.Claim[normalized.Quantity].model_json_schema()["$defs"]["Redshift"]

    assert schema["properties"]["method"]["default"] is None
    assert "method" not in schema["required"]
    assert "instruments" in schema["required"]
