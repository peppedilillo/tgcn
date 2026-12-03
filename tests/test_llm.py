"""Tests for LLM requests."""

from datetime import datetime
from datetime import UTC
import json
import logging
from types import SimpleNamespace
from unittest.mock import MagicMock
from unittest.mock import Mock

from _llm_samples import CLIENT
from _llm_samples import SETTINGS
from _reported_samples import event_duration
from _reported_samples import event_time
from _reported_samples import fluence
from _reported_samples import magnitude
from _reported_samples import redshift
from pydantic import ValidationError
import pytest

from tgcn import claims
from tgcn import llm
from tgcn import reported
from tgcn.config import RequestSettings
from tgcn.llm import _LineAnnotation
from tgcn.llm import _LineAnnotations
from tgcn.llm import _Quantities
from tgcn.llm import annotate_lines_responses
from tgcn.llm import extract_quantities
from tgcn.segmenter import AnnotatedLine
from tgcn.segmenter import Line
from tgcn.segmenter import Segment

QUANTITY_CONTEXT = {
    "circularId": 12345,
    "subject": "A test circular",
    "date": datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC),
    "submitter": "A Submitter",
}


@pytest.mark.parametrize("model", [_LineAnnotations, _Quantities, llm._Claims])
def test_client_schemas_do_not_contain_discriminators_or_oneof(model):
    """Persistence discriminators must not reach OpenAI response schemas."""

    def check(schema):
        if isinstance(schema, dict):
            assert "discriminator" not in schema
            assert "oneOf" not in schema
            for child in schema.values():
                check(child)
        elif isinstance(schema, list):
            for child in schema:
                check(child)

    check(model.model_json_schema())


def retry_test_quantities(segments, **kwargs):
    """Explicitly allow a second extraction with caller-supplied settings."""
    fallback = RequestSettings(api="responses", model="fallback", parameters={})
    return llm.retry(extract_quantities, retry_settings=[fallback])(
        segments,
        **QUANTITY_CONTEXT,
        **({"client": CLIENT, "settings": SETTINGS} | kwargs),
    )


def extract_test_quantities(segments, **kwargs):
    """Extract quantities with a representative circular header."""
    return extract_quantities(segments, **QUANTITY_CONTEXT, **({"client": CLIENT, "settings": SETTINGS} | kwargs))


def extract_test_claims(segments, quantities, **kwargs):
    """Extract claims with the same header context as quantities."""
    return llm.extract_claims(
        segments, quantities, **QUANTITY_CONTEXT, **({"client": CLIENT, "settings": SETTINGS, "citations": []} | kwargs)
    )


def model_claim(subject="s.id-0", *, quantities=(), propositions=(), citations=()):
    """Return a model claim containing quantity identifiers."""
    return claims.Claim[str](
        subject=claims.Subject(id=subject, citations=list(citations)),
        propositions=list(propositions),
        quantities=list(quantities),
    )


@pytest.fixture
def claim_segments():
    return [Segment(reference=(0, 0), id=7, value="A source has magnitude 20.1 and redshift 0.1.", kind="other")]


class Responses:
    """Capture structured response requests and return configured results."""

    def __init__(self, *parsed):
        self.parsed = iter(parsed)
        self.request = None
        self.requests = []
        self.with_raw_response = SimpleNamespace(parse=self.raw_parse)

    def raw_parse(self, **request):
        """Defer structured parsing until after metadata is available."""
        return SimpleNamespace(
            http_response=SimpleNamespace(json=lambda: {"id": "test", "usage": None}),
            parse=lambda: self.parse(**request),
        )

    def parse(self, **request):
        """Return the next configured parsed response."""
        self.request = request
        self.requests.append(request)
        parsed = next(self.parsed)
        if isinstance(parsed, BaseException):
            raise parsed
        return SimpleNamespace(output_parsed=parsed, status="completed")


def install_openai(monkeypatch, *parsed):
    """Install a fake LLM client factory and return its responses resource."""
    responses = Responses(*parsed)
    sdk = MagicMock()
    sdk.__enter__.return_value = sdk
    sdk.responses = responses
    monkeypatch.setattr(llm, "OpenAI", Mock(return_value=sdk))
    return responses


@pytest.fixture
def radio_observation():
    """A radio measurement whose supporting metadata spans four segments."""
    from _reported_samples import radio_flux

    from tgcn.instruments import Instrument

    def token(text, segment_id):
        return reported.UnsignedNumericToken(text=text, segment_id=segment_id)

    lines = [
        "The VLA measured an image peak of 59 uJy/beam.",
        "The frequency coverage was 4.82-5.33 GHz.",
        "Image RMS was 7 uJy/beam.",
        "The midpoint was 2.04 days after the burst.",
    ]
    segments = []
    offset = 0
    for i, line in enumerate(lines):
        segments.append(Segment(id=i, value=line, kind="other", reference=(offset, offset + len(line))))
        offset += len(line) + 1
    quantity = radio_flux(
        instruments=[Instrument.TELESCOPE_VLA],
        frequency=reported.FrequencyRange(
            start=reported.Frequency(value=token("4.82", 1), unit="gigahertz"),
            end=reported.Frequency(value=token("5.33", 1), unit="gigahertz"),
        ),
        rms=reported.ImageRMS(value=token("7", 2), unit="uJy/beam"),
        time=reported.RelativeTimeOffset(
            kind="relative",
            offset=token("2.04", 3),
            offset_unit="day",
            direction="after",
        ),
        time_role="midpoint",
    )
    return segments, quantity


@pytest.mark.parametrize("kind", ["measure", "upper_limit"])
def test_radio_extraction_reaches_parsed_claim_with_all_source_spans(monkeypatch, radio_observation, kind):
    """SDK responses pass through validation, association, and normalization."""
    from decimal import Decimal

    from _llm_samples import configuration_data

    from tgcn import Circular
    from tgcn import Configuration
    from tgcn import normalized
    from tgcn import parser as parser_module
    from tgcn import Parser
    from tgcn.instruments import Instrument

    segments, quantity = radio_observation
    quantity.kind = kind
    circular = Circular(
        circularId=12345,
        subject="Radio observation",
        submitter="Example",
        createdOn=1767225600000,
        body="\n".join(segment.value for segment in segments),
    )
    parser = Parser(
        Configuration.model_validate(
            configuration_data() | {"claims": [{"api": "responses", "model": "claims", "parameters": {}}]}
        ),
        "key",
    )
    monkeypatch.setattr(Parser, "_annotate_lines", lambda *args, **kwargs: [])
    monkeypatch.setattr(parser_module, "segment_lines", lambda *args: segments)
    install_openai(
        monkeypatch,
        _Quantities(quantities=[quantity]),
        llm._Claims(claims=[model_claim("s.radio", quantities=["{q.radio_flux_0}"])]),
    )

    parsed = parser.parse(circular).view()
    (result,) = parsed.subject("s.radio").radio_fluxes

    assert result.references == tuple(segment.reference for segment in segments)
    if kind == "upper_limit":
        assert isinstance(result, normalized.UpperLimit)
        result = result.quantity
    assert isinstance(result, normalized.RadioFlux)
    assert Instrument.TELESCOPE_VLA in result.instruments
    assert result.frequency == normalized.FrequencyRange(start=Decimal("4.82"), end=Decimal("5.33"))
    assert result.rms.value == Decimal("0.000007")
    assert result.time == normalized.TimeRelative(offset=Decimal("176256"))
    assert parsed.he_fluxes == []


@pytest.mark.parametrize("missing_segment", [0, 1, 2, 3])
def test_radio_tokens_must_exist_in_their_source_segments(monkeypatch, radio_observation, missing_segment):
    segments, quantity = radio_observation
    segments[missing_segment] = Segment(
        id=missing_segment,
        value="No numbers here.",
        kind="other",
        reference=(0, 16),
    )
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    with pytest.raises(llm.ModelOutputError, match="absent from its source segment"):
        extract_test_quantities(segments)


def test_claim_input_contains_headers_segments_and_identified_quantities(monkeypatch, claim_segments):
    """Claims receive source context and serialized quantities in input order."""
    quantities = [magnitude(7), redshift(7)]
    responses = install_openai(monkeypatch, llm._Claims(claims=[]))

    extract_test_claims(claim_segments, quantities)

    assert json.loads(responses.request["input"]) == {
        **QUANTITY_CONTEXT,
        "date": QUANTITY_CONTEXT["date"].isoformat().replace("+00:00", "Z"),
        "segments": [{"id": segment.id, "value": segment.value} for segment in claim_segments],
        "citations": [],
        "quantities": {
            "{q.magnitude_0}": quantities[0].model_dump(mode="json"),
            "{q.redshift_1}": quantities[1].model_dump(mode="json"),
        },
    }


def test_claim_response_schema_uses_identifiers_without_quantity_definitions(monkeypatch, claim_segments):
    """The response describes references rather than new measurements."""
    responses = install_openai(monkeypatch, llm._Claims(claims=[]))

    extract_test_claims(claim_segments, [magnitude(7)])

    schema = responses.request["text_format"].model_json_schema()
    claim_ref = schema["properties"]["claims"]["items"]["$ref"].split("/")[-1]
    quantities = schema["$defs"][claim_ref]["properties"]["quantities"]
    assert quantities["type"] == "array"
    assert quantities["items"] == {"type": "string"}
    assert schema["$defs"].keys().isdisjoint(llm._Quantities.model_json_schema()["$defs"])


def test_claim_identifiers_resolve_to_original_quantities(monkeypatch, claim_segments):
    """Returned measurements preserve reference order and object identity."""
    quantities = [magnitude(7), redshift(7)]
    install_openai(monkeypatch, llm._Claims(claims=[model_claim(quantities=["{q.redshift_1}", "{q.magnitude_0}"])]))

    (claim,) = extract_test_claims(claim_segments, quantities)

    assert len(claim.quantities) == 2
    assert claim.quantities[0] is quantities[1]
    assert claim.quantities[1] is quantities[0]


@pytest.mark.parametrize(
    "reference, error_type",
    [
        pytest.param(0, "string_type", id="integer"),
        pytest.param(0.0, "string_type", id="integral-float"),
        pytest.param(0.5, "string_type", id="fractional-float"),
        pytest.param(True, "string_type", id="boolean"),
    ],
)
def test_claim_response_rejects_invalid_quantity_identifiers(monkeypatch, claim_segments, reference, error_type):
    """Invalid references fail schema validation through SDK response parsing."""
    payload = {"claims": [model_claim().model_dump() | {"quantities": [reference]}]}
    with pytest.raises(ValidationError) as invalid:
        llm._Claims.model_validate(payload)
    assert invalid.value.errors()[0]["loc"] == ("claims", 0, "quantities", 0)
    assert invalid.value.errors()[0]["type"] == error_type
    install_openai(monkeypatch, invalid.value)

    with pytest.raises(llm.ModelOutputError) as caught:
        extract_test_claims(claim_segments, [magnitude(7)])

    assert caught.value.__cause__ is invalid.value


def test_claim_response_rejects_unknown_quantity_identifier(monkeypatch, claim_segments):
    """An unknown identifier cannot resolve to a measurement."""
    install_openai(monkeypatch, llm._Claims(claims=[model_claim(quantities=["missing"])]))

    with pytest.raises(llm.ModelOutputError, match="unknown quantity: 'missing'"):
        extract_test_claims(claim_segments, [magnitude(7)])


@pytest.fixture(
    params=[
        claims.Relation(kind="counterpart", to="s.id-1"),
        claims.Relation(kind="host", to="s.id-1"),
        claims.Relation(kind="localization_compatible", to="s.id-1"),
        claims.Not(statement=claims.Relation(kind="counterpart", to="s.id-1")),
        claims.Not(statement=claims.Relation(kind="host", to="s.id-1")),
        claims.Not(statement=claims.Relation(kind="localization_compatible", to="s.id-1")),
    ],
    ids=[
        "counterpart",
        "host",
        "localization-compatible",
        "negated-counterpart",
        "negated-host",
        "negated-localization-compatible",
    ],
)
def subject_statement(request):
    return request.param


def test_claim_response_rejects_unknown_subject(monkeypatch, claim_segments, subject_statement):
    """All relations require a claim for each referenced subject."""
    proposition = claims.Proposition(statement=subject_statement)
    install_openai(monkeypatch, llm._Claims(claims=[model_claim(propositions=[proposition])]))

    with pytest.raises(llm.ModelOutputError, match=r"unknown subject: 's\.id-1'"):
        extract_test_claims(claim_segments, [])


def test_claim_response_resolves_subjects_declared_later(monkeypatch, claim_segments, subject_statement):
    """A relation can refer to a later subject without measurements."""
    proposition = claims.Proposition(statement=subject_statement)
    install_openai(
        monkeypatch,
        llm._Claims(claims=[model_claim(propositions=[proposition]), model_claim("s.id-1", citations=[123])]),
    )

    result = extract_test_claims(claim_segments, [], citations=[123])

    assert [claim.subject.id for claim in result] == ["s.id-0", "s.id-1"]
    assert result[0].propositions == (proposition,)


@pytest.mark.parametrize("has_quantities", [False, True], ids=["no-quantities", "unused-quantity"])
def test_uncited_classification_claims_are_removed(monkeypatch, claim_segments, has_quantities):
    """Unused input quantities do not make a classification eligible."""
    proposition = claims.Proposition(statement=claims.Classification(name=claims.SciClass.GALAXY))
    install_openai(monkeypatch, llm._Claims(claims=[model_claim(propositions=[proposition])]))

    assert extract_test_claims(claim_segments, [magnitude(7)] if has_quantities else []) == []


def test_quantities_can_be_shared_between_claims(monkeypatch, claim_segments):
    """Multiple claims can refer to the same original measurement object."""
    quantity = magnitude(7)
    install_openai(
        monkeypatch,
        llm._Claims(
            claims=[model_claim(quantities=["{q.magnitude_0}"]), model_claim("s.id-1", quantities=["{q.magnitude_0}"])]
        ),
    )

    first, second = extract_test_claims(claim_segments, [quantity])

    assert first.quantities[0] is second.quantities[0] is quantity


@pytest.mark.parametrize("reference", ["quantity", "subject"])
def test_claim_reference_failures_appear_in_callback_metadata(monkeypatch, claim_segments, reference):
    """Reference validation reports its failure as response processing."""
    if reference == "quantity":
        parsed = model_claim(quantities=["{q.magnitude_0}"])
    else:
        parsed = model_claim(
            propositions=[claims.Proposition(statement=claims.Relation(kind="counterpart", to="missing"))]
        )
    install_openai(monkeypatch, llm._Claims(claims=[parsed]))
    summaries = []

    with pytest.raises(llm.ModelOutputError) as caught:
        extract_test_claims(claim_segments, [], on_call=summaries.append)

    (summary,) = summaries
    assert not summary.success
    assert summary.error.phase is llm.CallPhase.PROCESSING
    assert summary.error.type == "ModelOutputError"
    assert str(caught.value) in summary.error.message


@pytest.mark.parametrize(
    "operation, input_value, parsed",
    [
        (
            annotate_lines_responses,
            [Line(id=0, value="A line")],
            _LineAnnotations(body=[_LineAnnotation(id=0, kind="other")]),
        ),
        (
            extract_test_quantities,
            [Segment(reference=(0, 0), id=0, value="A segment", kind="other")],
            _Quantities(quantities=[]),
        ),
    ],
)
def test_model_calls_use_supplied_connection(monkeypatch, operation, input_value, parsed):
    """The SDK receives the connection and credentials supplied by the caller."""
    install_openai(monkeypatch, parsed)
    client = llm.Client("https://llm.example/v1", "explicit-test-key")

    operation(input_value, client=client, settings=SETTINGS)

    llm.OpenAI.assert_called_once_with(base_url=client.url, api_key=client.api_key)


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("no numbers", frozenset()),
        ("23.2", frozenset({"23.2"})),
        ("23.20", frozenset({"23.20"})),
        ("001.20", frozenset({"001.20"})),
        (".5", frozenset({".5"})),
        ("-23.2", frozenset({"-23.2"})),
        ("+23.2", frozenset({"+23.2"})),
        ("-.5", frozenset({"-.5"})),
        ("1.2e-13", frozenset({"1.2e-13"})),
        ("1.20E+03", frozenset({"1.20E+03"})),
        ("2026-06-11", frozenset({"2026", "06", "11"})),
        ("00:29:50.385", frozenset({"00", "29", "50.385"})),
        ("2026-06-11T00:29:50.385", frozenset({"2026", "06", "11", "00", "29", "50.385"})),
        ("10-20", frozenset({"10", "20"})),
        ("10+20", frozenset({"10", "20"})),
        ("10 -20", frozenset({"10", "-20"})),
        ("3-sigma", frozenset({"3"})),
        ("8x200s", frozenset({"8", "200"})),
        ("GCN 44903", frozenset({"44903"})),
        ("23.", frozenset({"23.", "23"})),
        ("-23.", frozenset({"-23.", "-23"})),
        ("1.E+3", frozenset({"1.E+3"})),
        ("23.e3", frozenset({"23.e3"})),
        ("23.2.", frozenset({"23.2"})),
        ("(23), 24; 25%", frozenset({"23", "24", "25"})),
        ("3 and 3", frozenset({"3"})),
    ],
)
def test_source_numeric_tokens_scan_complete_numbers(source, expected):
    """The source scanner preserves only complete numeric spellings."""
    assert llm._source_numeric_tokens(source) == expected


@pytest.mark.parametrize(
    ("source", "candidate"),
    [
        ("23.2", "3"),
        ("23.2", "23"),
        ("23.2", "2"),
        ("23.2", ".2"),
        ("44903", "3"),
        ("1.2e-13", "1.2"),
        ("1.2e-13", "13"),
        ("1.2e-13", "-13"),
        ("-23.2", "23.2"),
        ("+23.2", "23.2"),
        ("23.20", "23.2"),
        ("001", "1"),
        ("-23.", "23"),
        ("1.E+3", "1"),
        ("1.E+3", "+3"),
        ("1.20E+03", "1.20e+03"),
    ],
)
def test_source_numeric_tokens_reject_partial_matches(source, candidate):
    """A numeric candidate cannot match only part of a source number."""
    assert candidate not in llm._source_numeric_tokens(source)


def magnitude_with_sigma_level(value):
    """Return a magnitude validated with one sigma confidence value."""
    payload = magnitude(0).model_dump()
    payload["confidence_level"] = {"kind": "sigma", "value": value}
    return _Quantities.model_validate({"quantities": [payload]}).quantities[0]


def compact_calendar_datetime(segment_id: int) -> reported.CalendarDatetime:
    """Return the timestamp represented by 20260810_001106UT."""
    return reported.CalendarDatetime(
        kind="datetime",
        date=reported.CalendarDate(
            kind="date",
            year=reported.UnsignedIntegerToken(text="2026", segment_id=segment_id),
            month=reported.MonthToken(text="08", value=reported.Month.AUGUST, segment_id=segment_id),
            day=reported.UnsignedIntegerToken(text="10", segment_id=segment_id),
        ),
        clock=reported.ClockTime(
            kind="time",
            hour=reported.UnsignedIntegerToken(text="00", segment_id=segment_id),
            minute=reported.UnsignedIntegerToken(text="11", segment_id=segment_id),
            second=reported.UnsignedNumericToken(text="06", segment_id=segment_id),
            tz=reported.TimeZone(text="UT", is_ut=True, segment_id=segment_id),
        ),
    )


@pytest.mark.parametrize(
    ("source", "token_type", "candidate", "expected"),
    [
        ("+9/-5", reported.UnsignedNumericToken, "9", True),
        ("+9/-5", reported.UnsignedNumericToken, "5", True),
        ("+9/-5", reported.UnsignedIntegerToken, "9", True),
        ("+9/-5", reported.UnsignedIntegerToken, "5", True),
        ("+9/\u22125", reported.UnsignedNumericToken, "5", True),
        ("+/-0.02", reported.UnsignedNumericToken, "0.02", True),
        ("-23.2", reported.NumericToken, "-23.2", True),
        ("-23.2", reported.NumericToken, "23.2", False),
        ("+23.2", reported.NumericToken, "23.2", False),
        ("-9", reported.IntegerToken, "-9", True),
        ("-9", reported.IntegerToken, "9", False),
        ("-23.2", reported.UnsignedNumericToken, "23.2", True),
        ("-23.2", reported.UnsignedNumericToken, "3", False),
        ("-23.2", reported.UnsignedNumericToken, "23", False),
        ("-23.2", reported.UnsignedIntegerToken, "23", False),
        ("-1.2e-13", reported.UnsignedNumericToken, "1.2e-13", True),
        ("-1.2e-13", reported.UnsignedNumericToken, "13", False),
        ("+01.20E-03", reported.UnsignedNumericToken, "01.20E-03", True),
        ("+01.20E-03", reported.UnsignedNumericToken, "1.20E-03", False),
    ],
)
@pytest.mark.parametrize(
    "parent",
    [
        reported.SymmetricUncertainty,
        reported.AsymmetricUncertainty,
        reported.RelativeTimeOffset,
        reported.EnergyBand,
    ],
)
def test_matches_numeric_tokens_in_unsigned_contexts(source, token_type, candidate, expected, parent):
    """Unsigned components may omit leading signs but preserve number spelling."""
    token = token_type(text=candidate, segment_id=0)

    assert llm._token_is_in_source(token, (parent,), source) is expected


@pytest.mark.parametrize("candidate", ["23", "12", "45.1231"])
def test_matches_sexagesimal_components_in_dot_separated_coordinates(candidate):
    """Coordinate components may be substrings of unusual source notation."""
    token = reported.UnsignedNumericToken(text=candidate, segment_id=0)

    assert llm._token_is_in_source(token, (reported.SexagesimalCoordinatePair,), "+23.12.45.1231")


def test_sexagesimal_components_must_still_appear_in_source():
    """Loose coordinate matching does not accept absent token text."""
    token = reported.UnsignedNumericToken(text="45.1232", segment_id=0)

    assert not llm._token_is_in_source(token, (reported.SexagesimalCoordinatePair,), "+23.12.45.1231")


@pytest.mark.parametrize("source", ["T0-20 s", "T0 -20 s", "T0+20 s", "T0 +20 s"])
def test_matches_relative_offset_regardless_of_sign_spacing(source):
    """Offset direction is separate from its unsigned magnitude."""
    offset = reported.RelativeTimeOffset(
        kind="relative",
        offset=reported.UnsignedNumericToken(text="20", segment_id=0),
        offset_unit=reported.UnitTime.SECOND,
        direction="before" if "-" in source else "after",
    )

    for token, parents in reported.iter_quantity_token(offset):
        assert llm._token_is_in_source(token, parents, source)


@pytest.mark.parametrize(
    ("source", "token", "parent"),
    [
        ("DEC = \u221225.9045 deg", reported.NumericToken(text="\u221225.9045", segment_id=0), reported.DecimalCoordinatePair),
        ("Dec (J2000) = \u221255d17m13.2s", reported.IntegerToken(text="\u221255", segment_id=0), reported.SexagesimalCoordinatePair),
        ("2.71 x 10^\u221210 erg s^\u22121 cm^\u22122", reported.IntegerToken(text="\u221210", segment_id=0), reported.HEFlux),
    ],
)
def test_matches_tokens_copied_with_a_unicode_minus(source, token, parent):
    """Tokens may copy the Unicode minus sign that some circulars use."""
    assert llm._token_is_in_source(token, (parent,), source)


@pytest.mark.parametrize("candidate", ["-25.9045", "25.9045"])
def test_rejects_tokens_that_replace_or_drop_a_unicode_minus(candidate):
    """A Unicode minus sign must be copied as written."""
    token = reported.NumericToken(text=candidate, segment_id=0)

    assert not llm._token_is_in_source(token, (reported.DecimalCoordinatePair,), "DEC = \u221225.9045 deg")


def test_matches_sexagesimal_coordinates_with_a_positive_ra_hour():
    """An unsigned RA hour may come from explicitly positive coordinates."""
    position = reported.SexagesimalCoordinatePair(
        notation="sexagesimal",
        ra_hour=reported.UnsignedIntegerToken(text="16", segment_id=0),
        ra_minute=reported.UnsignedNumericToken(text="03", segment_id=0),
        ra_second=reported.UnsignedNumericToken(text="26.92", segment_id=0),
        dec_degree=reported.IntegerToken(text="+50", segment_id=0),
        dec_arcminute=reported.UnsignedNumericToken(text="33", segment_id=0),
        dec_arcsecond=reported.UnsignedNumericToken(text="48.05", segment_id=0),
    )
    source = "R.A. (J2000) = +16:03:26.92 Dec. (J2000) = +50:33:48.05"

    for token, parents in reported.iter_quantity_token(position):
        assert llm._token_is_in_source(token, parents, source)


@pytest.mark.parametrize("source", ["10-20 keV", "10 -20 keV", "10 - 20 keV"])
def test_matches_energy_band_regardless_of_separator_spacing(source):
    """A range separator does not become a sign on the upper energy bound."""
    band = reported.EnergyBand(
        start=reported.UnsignedNumericToken(text="10", segment_id=0),
        start_unit=reported.UnitEnergy.KILOELECTRONVOLT,
        end=reported.UnsignedNumericToken(text="20", segment_id=0),
        end_unit=reported.UnitEnergy.KILOELECTRONVOLT,
    )

    for token, parents in reported.iter_quantity_token(band):
        assert llm._token_is_in_source(token, parents, source)


def test_requests_structured_line_annotations(monkeypatch):
    """Line annotation sends each line and returns structured output."""
    parsed = _LineAnnotations(
        body=[
            _LineAnnotation(id=0, kind="other"),
            _LineAnnotation(id=1, kind="table"),
        ]
    )
    responses = install_openai(monkeypatch, parsed)
    lines = [
        Line(id=0, value="First"),
        Line(id=1, value="key | value"),
    ]

    annotations = annotate_lines_responses(lines, client=CLIENT, settings=SETTINGS)

    assert annotations == [
        AnnotatedLine(id=0, value="First", kind="other"),
        AnnotatedLine(id=1, value="key | value", kind="table"),
    ]
    assert responses.request["input"] == '{"body":[{"id":0,"value":"First"},{"id":1,"value":"key | value"}]}'
    assert responses.request["text_format"] is _LineAnnotations


def test_rejects_a_response_without_parsed_annotations(monkeypatch):
    """An absent structured response cannot be used as annotations."""
    install_openai(monkeypatch, None)

    with pytest.raises(llm.ModelOutputError, match="no structured output"):
        annotate_lines_responses([Line(id=0, value="A line")], client=CLIENT, settings=SETTINGS)


def test_rejects_duplicate_input_line_ids():
    """Input line IDs must identify lines unambiguously."""
    lines = [Line(id=0, value="First"), Line(id=0, value="Second")]

    with pytest.raises(ValueError, match="IDs must be unique"):
        annotate_lines_responses(lines, client=CLIENT, settings=SETTINGS)


@pytest.mark.parametrize(
    "annotations",
    [
        [],
        [
            _LineAnnotation(id=0, kind="other"),
            _LineAnnotation(id=0, kind="other"),
        ],
        [
            _LineAnnotation(id=0, kind="other"),
            _LineAnnotation(id=2, kind="other"),
        ],
    ],
)
def test_rejects_incomplete_or_invalid_line_annotations(
    monkeypatch,
    annotations,
):
    """Every expected line must receive exactly one annotation."""
    try:
        parsed = _LineAnnotations(body=annotations)
    except ValidationError as error:
        parsed = error
    install_openai(monkeypatch, parsed)

    with pytest.raises(ValueError, match="every circular line|expected schema"):
        annotate_lines_responses(
            [Line(id=0, value="First"), Line(id=1, value="Second")], client=CLIENT, settings=SETTINGS
        )


def test_requests_structured_quantities_from_segments(monkeypatch):
    """Quantity extraction sends header context and unannotated segment values."""
    quantity = event_time(1)
    responses = install_openai(monkeypatch, _Quantities(quantities=[quantity]))
    segments = [
        Segment(reference=(0, 0), id=0, value="Authors report:", kind="authors"),
        Segment(reference=(0, 0), id=1, value="The event triggered at 2026-01-02T03:04:05Z.", kind="other"),
    ]

    assert extract_test_quantities(segments) == [quantity]
    assert responses.request["input"] == (
        '{"circularId":12345,"subject":"A test circular",'
        '"date":"2026-01-02T03:04:05Z","submitter":"A Submitter",'
        '"segments":[{"id":0,"value":"Authors report:"},'
        '{"id":1,"value":"The event triggered at 2026-01-02T03:04:05Z."}]}'
    )
    assert responses.request["text_format"] is _Quantities


def test_quantity_extraction_succeeds_without_repair(monkeypatch):
    """A usable first response makes one extraction attempt."""
    responses = install_openai(monkeypatch, _Quantities(quantities=[]))

    assert retry_test_quantities([Segment(reference=(0, 0), id=0, value="A segment", kind="other")]) == []
    assert len(responses.requests) == 1


def test_quantity_extraction_repairs_unusable_output(monkeypatch):
    """A repair attempt replaces unusable output with a valid extraction."""
    quantity = magnitude(0)
    responses = install_openai(
        monkeypatch,
        _Quantities(quantities=[magnitude(1)]),
        _Quantities(quantities=[quantity]),
    )

    result = retry_test_quantities([Segment(reference=(0, 0), id=0, value="Magnitude 20.1", kind="other")])

    assert result == [quantity]
    assert len(responses.requests) == 2


def test_quantity_extraction_repairs_a_response_validation_error(monkeypatch):
    """A response validation error starts one repair attempt."""
    with pytest.raises(ValidationError) as caught:
        _Quantities.model_validate({"quantities": [{}]})
    responses = install_openai(monkeypatch, caught.value, _Quantities(quantities=[]))

    assert retry_test_quantities([Segment(reference=(0, 0), id=0, value="A segment", kind="other")]) == []
    assert len(responses.requests) == 2


def test_quantity_extraction_propagates_unusable_output_without_repair(monkeypatch):
    """Direct extraction preserves the unusable-output error."""
    responses = install_openai(monkeypatch, _Quantities(quantities=[magnitude(1)]))

    with pytest.raises(llm.ModelOutputError):
        extract_test_quantities([Segment(reference=(0, 0), id=0, value="Magnitude 20.1", kind="other")])

    assert len(responses.requests) == 1


def test_quantity_extraction_stops_after_a_failed_repair(monkeypatch):
    """A failed repair retains its source error and the initial failure."""
    responses = install_openai(
        monkeypatch,
        _Quantities(quantities=[magnitude(1)]),
        _Quantities(quantities=[magnitude(1)]),
    )

    with pytest.raises(llm.ModelOutputError) as caught:
        retry_test_quantities([Segment(reference=(0, 0), id=0, value="Magnitude 20.1", kind="other")])

    assert isinstance(caught.value.__cause__, KeyError)
    initial_error = caught.value.__cause__.__cause__
    assert isinstance(initial_error, llm.ModelOutputError)
    assert isinstance(initial_error.__cause__, KeyError)
    assert len(responses.requests) == 2


def test_quantity_extraction_retries_request_errors(monkeypatch):
    """A failed request is eligible for one repair attempt."""
    responses = install_openai(monkeypatch, _Quantities(quantities=[]))
    raw_parse = responses.with_raw_response.parse
    requests = Mock(side_effect=[RuntimeError("connection failed"), raw_parse()])
    responses.with_raw_response.parse = requests
    summaries = []

    assert (
        retry_test_quantities(
            [Segment(reference=(0, 0), id=0, value="A segment", kind="other")],
            on_call=summaries.append,
        )
        == []
    )
    assert requests.call_count == 2
    assert [summary.success for summary in summaries] == [False, True]
    assert summaries[0].usage is None
    assert summaries[0].response_id is None


def test_empty_segments_do_not_make_a_quantity_request(monkeypatch):
    """Empty quantity input has a deterministic empty result."""
    monkeypatch.setattr(llm, "OpenAI", lambda **kwargs: pytest.fail("A client should not be created"))

    assert extract_test_quantities([]) == []


def test_rejects_duplicate_segment_ids_before_repair(monkeypatch):
    """Invalid input fails before client setup or a repair attempt."""
    monkeypatch.setattr(llm, "OpenAI", lambda **kwargs: pytest.fail("A client should not be created"))
    segments = [
        Segment(reference=(0, 0), id=0, value="First", kind="other"),
        Segment(reference=(0, 0), id=0, value="Second", kind="other"),
    ]

    with pytest.raises(ValueError, match="IDs must be unique"):
        retry_test_quantities(segments)


def test_rejects_a_missing_segment_for_calendar_and_clock_tokens(monkeypatch):
    """Calendar and clock tokens still require a supplied source segment."""
    quantity = event_time(2)
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    with pytest.raises(llm.ModelOutputError, match="token outside"):
        extract_test_quantities([Segment(reference=(0, 0), id=0, value="A segment", kind="other")])


def test_rejects_a_token_absent_from_its_source_segment(monkeypatch):
    """A token's exact text must occur in its claimed source segment."""
    quantity = magnitude(0)
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    with pytest.raises(llm.ModelOutputError, match="token absent"):
        extract_test_quantities([Segment(reference=(0, 0), id=0, value="The source was not detected", kind="other")])


def test_rejects_a_sigma_token_that_only_matches_part_of_source_numbers(monkeypatch):
    """A sigma token cannot borrow digits from a magnitude or circular ID."""
    payload = magnitude(0, "23.2").model_dump()
    payload["confidence_level"] = {"kind": "sigma", "value": {"text": "3", "segment_id": 0}}
    quantity = _Quantities.model_validate({"quantities": [payload]}).quantities[0]
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    with pytest.raises(llm.ModelOutputError, match="token absent"):
        extract_test_quantities([Segment(reference=(0, 0), id=0, value="Magnitude 23.2 in GCN 44903", kind="other")])


def test_rejects_a_token_copied_from_the_header(monkeypatch):
    """Header values provide context but are not valid token sources."""
    quantity = redshift(0, str(QUANTITY_CONTEXT["circularId"]))
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    with pytest.raises(llm.ModelOutputError, match="token absent"):
        extract_test_quantities([Segment(reference=(0, 0), id=0, value="No redshift is reported", kind="other")])


def test_rejects_a_quantity_that_cannot_be_normalized(monkeypatch):
    """Quantities that fail normalization are invalid model output, reported
    with a short reason."""
    quantity = event_time(0, day="30")
    quantity.value.date.month = reported.MonthToken(text="02", value=reported.Month.FEBRUARY, segment_id=0)
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    segment = Segment(reference=(0, 0), id=0, value="The event triggered at 2026-02-30T03:04:05Z.", kind="other")
    with pytest.raises(llm.ModelOutputError, match="cannot be normalized: Value error, day is out of range for month$"):
        extract_test_quantities([segment])


def test_discards_exact_duplicate_quantities(monkeypatch):
    """Repeated identical model output becomes one quantity."""
    quantity = event_time(0)
    install_openai(monkeypatch, _Quantities(quantities=[quantity, quantity]))

    segment = Segment(reference=(0, 0), id=0, value="The event triggered at 2026-01-02T03:04:05Z.", kind="other")

    assert extract_test_quantities([segment]) == [quantity]


def test_preserves_a_magnitude_without_time_or_band(monkeypatch):
    """Incomplete magnitude quantities remain available to downstream logic."""
    quantity = magnitude(0)
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    assert extract_test_quantities(
        [Segment(reference=(0, 0), id=0, value="The source has magnitude 20.1", kind="other")]
    ) == [quantity]


def test_preserves_distinct_event_times_and_redshifts(monkeypatch):
    """Extraction does not impose per-type quantity limits."""
    quantities = [
        event_time(0, day="02"),
        event_time(1, day="03"),
        redshift(2, "0.1"),
        redshift(3, "0.2"),
    ]
    install_openai(monkeypatch, _Quantities(quantities=quantities))
    segments = [
        Segment(reference=(0, 0), id=0, value="2026-01-02T03:04:05Z", kind="other"),
        Segment(reference=(0, 0), id=1, value="2026-01-03T03:04:05Z", kind="other"),
        Segment(reference=(0, 0), id=2, value="redshift 0.1", kind="other"),
        Segment(reference=(0, 0), id=3, value="redshift 0.2", kind="other"),
    ]

    assert extract_test_quantities(segments) == quantities


def test_preserves_a_contextual_magnitude_upper_limit(monkeypatch):
    """A semantic upper limit remains a distinct magnitude kind."""
    quantity = magnitude(0, "19.37", "J", is_upper_limit=True)
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    segments = [Segment(reference=(0, 0), id=0, value="5-sigma upper limit: J = 19.37", kind="other")]

    assert extract_test_quantities(segments) == [quantity]


def test_accepts_a_sigma_numeric_token_from_a_complete_source_number(monkeypatch):
    """A numeric sigma token may match the number before a hyphen."""
    quantity = magnitude_with_sigma_level({"text": "3", "segment_id": 0})
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    result = extract_test_quantities(
        [Segment(reference=(0, 0), id=0, value="A 3-sigma magnitude is 20.1", kind="other")]
    )

    assert result == [quantity]


def test_accepts_a_calendar_year_that_is_part_of_a_source_number(monkeypatch):
    """Calendar components use substring validation within their source segment."""
    quantity = event_time(0)
    assert quantity.value.date.year is not None
    quantity.value.date.year.text = "26"
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    result = extract_test_quantities([Segment(reference=(0, 0), id=0, value="2026-01-02T03:04:05Z", kind="other")])

    assert result == [quantity]


def test_rejects_an_integer_token_that_only_matches_part_of_a_non_date_number(monkeypatch):
    """A scale token cannot borrow digits from an ordinary source number."""
    quantity = fluence(0, exponent="202")
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    with pytest.raises(llm.ModelOutputError, match="token absent"):
        extract_test_quantities([Segment(reference=(0, 0), id=0, value="Fluence 1.2 in 2026", kind="other")])


def test_accepts_complete_numeric_tokens_from_an_iso_datetime(monkeypatch):
    """Date and time components may be validated from one ISO timestamp."""
    quantity = event_time(0)
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    result = extract_test_quantities([Segment(reference=(0, 0), id=0, value="2026-01-02T03:04:05Z", kind="other")])

    assert result == [quantity]


def test_extracts_calendar_and_clock_components_from_a_compact_timestamp(monkeypatch):
    """Calendar and clock components may be substrings of a compact timestamp."""
    quantity = reported.DetectionTime(instruments=[], value=compact_calendar_datetime(0))
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    result = extract_test_quantities([Segment(reference=(0, 0), id=0, value="20260810_001106UT", kind="other")])

    assert result == [quantity]


def test_extracts_clock_components_from_unusual_clock_notation(monkeypatch):
    """Clock components may be substrings of an unusually punctuated clock."""
    quantity = reported.DetectionTime(
        instruments=[],
        value=reported.ClockTime(
            kind="time",
            hour=reported.UnsignedIntegerToken(text="08", segment_id=0),
            minute=reported.UnsignedIntegerToken(text="04", segment_id=0),
            second=reported.UnsignedNumericToken(text="35.31", segment_id=0),
            tz=reported.TimeZone(text="UT", is_ut=True, segment_id=0),
        ),
    )
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    result = extract_test_quantities([Segment(reference=(0, 0), id=0, value="08:04.35.31 UT", kind="other")])

    assert result == [quantity]


def test_extracts_a_calendar_day_from_a_fractional_date(monkeypatch):
    """A calendar day may be a substring of a fractional date representation."""
    quantity = magnitude(0)
    quantity.time = reported.CalendarDate(
        kind="date",
        year=reported.UnsignedIntegerToken(text="2026", segment_id=0),
        month=reported.MonthToken(text="Aug", value=reported.Month.AUGUST, segment_id=0),
        day=reported.UnsignedIntegerToken(text="09", segment_id=0),
    )
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    result = extract_test_quantities(
        [Segment(reference=(0, 0), id=0, value="Magnitude 20.1 on 2026 Aug 09.1158 UT", kind="other")]
    )

    assert result == [quantity]


def test_rejects_an_absent_calendar_component(monkeypatch):
    """Calendar substring validation still requires the token text in its segment."""
    timestamp = compact_calendar_datetime(0)
    assert timestamp.date.year is not None
    timestamp.date.year.text = "2025"
    quantity = reported.DetectionTime(instruments=[], value=timestamp)
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    with pytest.raises(llm.ModelOutputError, match="token absent"):
        extract_test_quantities([Segment(reference=(0, 0), id=0, value="20260810_001106UT", kind="other")])


def test_rejects_a_non_date_fragment_from_a_compact_timestamp(monkeypatch):
    """A non-date quantity value cannot borrow digits from a compact timestamp."""
    quantity = magnitude(0, "202")
    quantity.time = compact_calendar_datetime(0)
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    with pytest.raises(llm.ModelOutputError, match="token absent"):
        extract_test_quantities([Segment(reference=(0, 0), id=0, value="20260810_001106UT", kind="other")])


@pytest.mark.parametrize(
    "time",
    [
        reported.RelativeTimeOffset(
            kind="relative",
            offset=reported.UnsignedNumericToken(text="1", segment_id=0),
            offset_unit=reported.UnitTime.SECOND,
            direction="after",
        ),
        reported.MJD(kind="mjd", value=reported.UnsignedNumericToken(text="1", segment_id=0)),
        reported.SecondsOfDay(
            kind="seconds_of_day",
            value=reported.UnsignedNumericToken(text="1", segment_id=0),
            date=None,
            tz=None,
        ),
    ],
    ids=["relative offset", "MJD", "seconds of day"],
)
def test_rejects_noncalendar_time_fragments_from_a_compact_timestamp(monkeypatch, time):
    """Noncalendar time measurements retain complete-number validation."""
    quantity = magnitude(0)
    quantity.time = time
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    with pytest.raises(llm.ModelOutputError, match="token absent"):
        extract_test_quantities(
            [Segment(reference=(0, 0), id=0, value="Magnitude 20.1 at 20260810_001106UT", kind="other")]
        )


def test_rejects_a_duration_fragment_from_a_compact_timestamp(monkeypatch):
    """Durations retain complete-number validation."""
    quantity = event_duration(0, text="1")
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    with pytest.raises(llm.ModelOutputError, match="token absent"):
        extract_test_quantities([Segment(reference=(0, 0), id=0, value="20260810_001106UT", kind="other")])


def test_accepts_a_numeric_token_before_trailing_punctuation(monkeypatch):
    """A trailing source period does not become part of a numeric token."""
    quantity = magnitude(0, "23")
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    result = extract_test_quantities([Segment(reference=(0, 0), id=0, value="The magnitude is 23.", kind="other")])

    assert result == [quantity]


def test_extracts_asymmetric_uncertainty_from_signed_values(monkeypatch):
    """Unsigned asymmetric magnitudes may come from signed source values."""
    quantity = event_duration(0, text="17")
    quantity.uncertainty = reported.AsymmetricUncertainty(
        kind="asymmetric",
        upper=reported.UnsignedNumericToken(text="9", segment_id=0),
        lower=reported.UnsignedNumericToken(text="5", segment_id=0),
    )
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    result = extract_test_quantities([Segment(reference=(0, 0), id=0, value="T90 = 17 +9/-5 s", kind="other")])

    assert result == [quantity]


def test_extracts_symmetric_uncertainty_from_a_signed_value(monkeypatch):
    """An unsigned symmetric magnitude may come from a signed source value."""
    quantity = magnitude(0, "1.03")
    quantity.uncertainty = reported.SymmetricUncertainty(
        kind="symmetric",
        magnitude=reported.UnsignedNumericToken(text="0.02", segment_id=0),
    )
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    result = extract_test_quantities([Segment(reference=(0, 0), id=0, value="Measurement 1.03 +/-0.02", kind="other")])

    assert result == [quantity]


def test_extracts_a_spelled_sigma_confidence_level(monkeypatch):
    """A word-valued sigma level does not require a fabricated source token."""
    quantity = magnitude_with_sigma_level("three")
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    result = extract_test_quantities(
        [Segment(reference=(0, 0), id=0, value="A three-sigma magnitude is 20.1", kind="other")]
    )

    assert result == [quantity]


def test_rejects_an_incomplete_quantity_response(monkeypatch):
    """Incomplete structured output cannot become public quantities."""
    responses = install_openai(monkeypatch, _Quantities(quantities=[]))
    original_parse = responses.parse
    responses.parse = lambda **request: SimpleNamespace(
        output_parsed=original_parse(**request).output_parsed,
        status="incomplete",
    )

    with pytest.raises(llm.ModelOutputError, match="incomplete"):
        extract_test_quantities([Segment(reference=(0, 0), id=0, value="A segment", kind="other")])


def test_rejects_a_response_without_parsed_quantities(monkeypatch):
    """An absent structured response cannot become public quantities."""
    install_openai(monkeypatch, None)

    with pytest.raises(llm.ModelOutputError, match="no structured output"):
        extract_test_quantities([Segment(reference=(0, 0), id=0, value="A segment", kind="other")])


@pytest.mark.parametrize("sign", ["+", "-"])
def test_rejects_a_sign_discarded_from_an_ordinary_measurement(monkeypatch, sign):
    """An uncertainty does not relax sign matching for a sibling measurement."""
    quantity = event_duration(0, text="17")
    quantity.uncertainty = reported.SymmetricUncertainty(
        kind="symmetric",
        magnitude=reported.UnsignedNumericToken(
            text="2",
            segment_id=0,
        ),
    )
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    with pytest.raises(llm.ModelOutputError, match="token absent"):
        extract_test_quantities([Segment(reference=(0, 0), id=0, value=f"T90 = {sign}17 +/-2 s", kind="other")])


@pytest.mark.parametrize("failure_kind", ["parsing", "source"])
def test_quantity_failure_preserves_usage(monkeypatch, failure_kind):
    """Failed parsing and source validation retain the response's usage."""
    if failure_kind == "parsing":
        with pytest.raises(ValidationError) as caught:
            _Quantities.model_validate({"quantities": [{}]})
        output = caught.value
    else:
        output = _Quantities(quantities=[magnitude(9)])
    responses = install_openai(monkeypatch, output)
    responses.with_raw_response.parse = lambda **request: SimpleNamespace(
        http_response=SimpleNamespace(
            json=lambda: {
                "id": "response-1",
                "usage": {"input_tokens": 10, "output_tokens": 5},
            }
        ),
        parse=lambda: responses.parse(**request),
    )
    summaries = []
    times = iter([10.0, 12.0])
    monkeypatch.setattr(llm, "perf_counter", lambda: next(times))

    with pytest.raises(ValueError) as caught:
        extract_test_quantities(
            [Segment(reference=(0, 0), id=0, value="Magnitude 20.1", kind="other")],
            on_call=summaries.append,
        )

    if failure_kind == "parsing":
        assert isinstance(caught.value, llm.ModelOutputError)
        assert caught.value.__cause__ is output
    (summary,) = summaries
    assert not summary.success
    assert summary.response_id == "response-1"
    assert summary.usage == llm.TokenUsage(input=10, output=5)
    assert summary.elapsed_seconds == 2.0


@pytest.mark.parametrize("callback_attempt", [1, 2])
@pytest.mark.parametrize("succeeds", [False, True])
def test_quantity_callback_errors_do_not_retry(monkeypatch, callback_attempt, succeeds):
    """Caller callback failures never initiate another extraction."""
    failure = RuntimeError("request failed")
    last_output = _Quantities(quantities=[]) if succeeds else failure
    outputs = [failure] * (callback_attempt - 1) + [last_output]
    responses = install_openai(monkeypatch, *outputs)
    callback_error = llm.ModelOutputError("callback failed")
    summaries = []

    def on_call(summary):
        summaries.append(summary)
        if len(summaries) == callback_attempt:
            raise callback_error

    with pytest.raises(llm.ModelOutputError) as caught:
        retry_test_quantities(
            [Segment(reference=(0, 0), id=0, value="A segment", kind="other")],
            on_call=on_call,
        )

    assert caught.value is callback_error
    assert len(responses.requests) == callback_attempt


def test_quantity_configuration_diagnostic_does_not_retry(monkeypatch):
    """Failure before a call summary does not trigger repair."""
    error = ValueError("configuration unavailable")
    factory = Mock(side_effect=error)
    monkeypatch.setattr(llm, "OpenAI", factory)
    summaries = []

    with pytest.raises(ValueError) as caught:
        retry_test_quantities(
            [Segment(reference=(0, 0), id=0, value="A segment", kind="other")],
            on_call=summaries.append,
        )

    assert caught.value is error
    factory.assert_called_once_with(api_key=CLIENT.api_key, base_url=CLIENT.url)
    assert summaries == []


def test_quantity_core_does_not_retry(monkeypatch):
    """A low-level extraction performs one model attempt."""
    error = RuntimeError("request failed")
    responses = install_openai(monkeypatch, error)
    summaries = []

    with pytest.raises(RuntimeError) as caught:
        llm.extract_quantities(
            [Segment(reference=(0, 0), id=0, value="A segment", kind="other")],
            **QUANTITY_CONTEXT,
            on_call=summaries.append,
            client=CLIENT,
            settings=SETTINGS,
        )

    assert caught.value is error
    assert len(responses.requests) == 1
    (summary,) = summaries
    assert not summary.success


def test_quantity_cancellation_is_not_retried(monkeypatch):
    """Cancellation propagates after forwarding the failed summary."""
    responses = install_openai(monkeypatch, KeyboardInterrupt())
    summaries = []

    with pytest.raises(KeyboardInterrupt):
        retry_test_quantities(
            [Segment(reference=(0, 0), id=0, value="A segment", kind="other")],
            on_call=summaries.append,
        )

    assert len(responses.requests) == 1
    (summary,) = summaries
    assert not summary.success


def test_retry_composes_with_line_annotation(monkeypatch):
    """The same wrapper can retry a failed line annotation call."""
    parsed = _LineAnnotations(body=[_LineAnnotation(id=0, kind="other")])
    responses = install_openai(monkeypatch, None, parsed)
    fallback = RequestSettings(api="responses", model="fallback", parameters={})
    summaries = []

    result = llm.retry(annotate_lines_responses, retry_settings=[fallback])(
        [Line(id=0, value="A line")],
        on_call=summaries.append,
        client=CLIENT,
        settings=SETTINGS,
    )

    assert result == [AnnotatedLine(id=0, value="A line", kind="other")]
    assert len(responses.requests) == 2
    assert [summary.success for summary in summaries] == [False, True]


@pytest.mark.parametrize(
    ("operation", "input_value", "schema"),
    [
        (annotate_lines_responses, [Line(id=0, value="A line")], _LineAnnotations),
        (extract_test_quantities, [Segment(reference=(0, 0), id=0, value="A segment", kind="other")], _Quantities),
    ],
)
def test_output_schema_errors_share_a_public_type(monkeypatch, operation, input_value, schema):
    """Both operations translate schema failures and preserve their cause."""
    with pytest.raises(ValidationError) as original:
        schema.model_validate({})
    install_openai(monkeypatch, original.value)
    summaries = []

    with pytest.raises(llm.ModelOutputError) as caught:
        operation(input_value, on_call=summaries.append, client=CLIENT, settings=SETTINGS)

    assert caught.value.__cause__ is original.value
    (summary,) = summaries
    assert not summary.success


@pytest.mark.parametrize(
    ("operation", "input_value"),
    [
        (annotate_lines_responses, [Line(id=0, value="A line")]),
        (extract_test_quantities, [Segment(reference=(0, 0), id=0, value="A segment", kind="other")]),
    ],
)
def test_unexpected_parsing_errors_are_not_reclassified(monkeypatch, operation, input_value):
    """Unexpected parser failures retain their original exception identity."""
    error = RuntimeError("unexpected parser failure")
    install_openai(monkeypatch, error)

    with pytest.raises(RuntimeError) as caught:
        operation(input_value, client=CLIENT, settings=SETTINGS)

    assert caught.value is error


@pytest.mark.parametrize(
    ("operation", "item"),
    [
        (annotate_lines_responses, Line(id=0, value="A line")),
        (extract_test_quantities, Segment(reference=(0, 0), id=0, value="A segment", kind="other")),
    ],
)
def test_input_validation_is_not_a_model_output_error(operation, item):
    """Caller input retains Pydantic's validation error type."""
    with pytest.raises(ValidationError) as caught:
        operation([item, item], client=CLIENT, settings=SETTINGS)

    assert not isinstance(caught.value, llm.ModelOutputError)


def test_empty_lines_skip_model_calls_and_reporting(monkeypatch):
    """Empty annotation input returns without a model call or summary."""
    monkeypatch.setattr(llm, "OpenAI", lambda **kwargs: pytest.fail("No client needed"))
    summaries = []

    assert annotate_lines_responses([], on_call=summaries.append, client=CLIENT, settings=SETTINGS) == []
    assert summaries == []


def test_cited_classification_is_retained_and_citations_deduplicated(monkeypatch, claim_segments):
    proposition = claims.Proposition(statement=claims.Classification(name=claims.SciClass.STAR))
    install_openai(
        monkeypatch, llm._Claims(claims=[model_claim(propositions=[proposition], citations=[456, 123, 456])])
    )

    (claim,) = extract_test_claims(claim_segments, [], citations=[123, 456])

    assert claim.subject.citations == (456, 123)
    assert claim.propositions == (proposition,)
    assert claim.quantities == ()


@pytest.mark.parametrize("citation", [0, -1, True, "123", 123.0])
def test_citation_ids_must_be_positive_integers(citation):
    with pytest.raises(ValidationError):
        model_claim(citations=[citation])


def test_duplicate_subject_ids_are_rejected_before_filtering(monkeypatch, claim_segments):
    install_openai(monkeypatch, llm._Claims(claims=[model_claim(), model_claim()]))

    with pytest.raises(llm.ModelOutputError, match="duplicate subject"):
        extract_test_claims(claim_segments, [])


def test_unlisted_citations_are_removed_from_retained_claims(monkeypatch, claim_segments):
    install_openai(monkeypatch, llm._Claims(claims=[model_claim(citations=[999, 123])]))

    (claim,) = extract_test_claims(claim_segments, [], citations=[123])

    assert claim.subject.citations == (123,)


def test_unlisted_citations_do_not_keep_an_isolated_claim(monkeypatch, claim_segments):
    install_openai(monkeypatch, llm._Claims(claims=[model_claim(citations=[999])]))

    assert extract_test_claims(claim_segments, [], citations=[123]) == []


def test_unlisted_citations_emit_a_warning(monkeypatch, claim_segments, caplog):
    install_openai(monkeypatch, llm._Claims(claims=[model_claim(citations=[999, 123])]))
    caplog.set_level(logging.WARNING, logger=llm.__name__)

    extract_test_claims(claim_segments, [], citations=[123])

    (record,) = [record for record in caplog.records if record.name == llm.__name__]
    assert record.levelno == logging.WARNING
    assert f"Circular {QUANTITY_CONTEXT['circularId']}:" in record.getMessage()
    assert "[999]" in record.getMessage()


@pytest.mark.parametrize("root_kind", ["measurement", "citation"])
def test_connected_subjects_follow_multiple_edges_in_both_directions(monkeypatch, claim_segments, root_kind):
    def relation(target):
        return claims.Proposition(
            statement=claims.Relation(kind="counterpart", to=target), qualifier=claims.Qualifier.UNCERTAIN
        )

    root = model_claim(
        "s.root",
        propositions=[relation("s.middle")],
        quantities=["{q.magnitude_0}"] if root_kind == "measurement" else [],
        citations=[123] if root_kind == "citation" else [],
    )
    extracted = [
        model_claim("s.last", propositions=[relation("s.middle")]),
        model_claim("s.middle"),
        model_claim("s.unrelated"),
        root,
    ]
    install_openai(monkeypatch, llm._Claims(claims=extracted))

    result = extract_test_claims(claim_segments, [magnitude(7)], citations=[123])

    assert [claim.subject.id for claim in result] == ["s.last", "s.middle", "s.root"]


def test_extraction_retains_uncertain_negated_relation_by_default(monkeypatch, claim_segments):
    """Extraction keeps the subject of a referenced rejected relation."""
    relation = claims.Proposition(
        statement=claims.Not(statement=claims.Relation(kind="counterpart", to="s.target")),
        qualifier=claims.Qualifier.UNCERTAIN,
    )
    root = model_claim("s.root", propositions=[relation], citations=[123])
    target = model_claim("s.target")
    install_openai(monkeypatch, llm._Claims(claims=[target, root]))

    result = extract_test_claims(claim_segments, [], citations=[123])

    assert [claim.subject.id for claim in result] == ["s.target", "s.root"]
    assert result[1].propositions == (relation,)


def test_rootless_relation_cycle_is_removed(monkeypatch, claim_segments):
    extracted = [
        model_claim("s.a", propositions=[claims.Proposition(statement=claims.Relation(kind="counterpart", to="s.b"))]),
        model_claim("s.b", propositions=[claims.Proposition(statement=claims.Relation(kind="counterpart", to="s.a"))]),
    ]
    install_openai(monkeypatch, llm._Claims(claims=extracted))

    assert extract_test_claims(claim_segments, []) == []


def test_pruned_claims_log_debug_messages_in_order(monkeypatch, claim_segments, caplog):
    """Pruning logs circular and subject IDs in model order."""
    relation = claims.Proposition(statement=claims.Relation(kind="counterpart", to="s.second"))
    first = model_claim("s.first", propositions=[relation])
    root = model_claim("s.root", citations=[123])
    second = model_claim("s.second")
    install_openai(monkeypatch, llm._Claims(claims=[first, root, second]))
    caplog.set_level(logging.DEBUG, logger=llm.__name__)

    result = extract_test_claims(claim_segments, [], citations=[123])

    assert [claim.subject.id for claim in result] == ["s.root"]
    records = [record for record in caplog.records if record.name == llm.__name__]
    assert [record.levelno for record in records] == [logging.DEBUG, logging.DEBUG]
    circular_id = QUANTITY_CONTEXT["circularId"]
    for record, claim in zip(records, (first, second), strict=True):
        assert record.getMessage().startswith(f"Circular {circular_id}: pruned claim {claim.subject.id} ")


def test_connected_and_root_claims_emit_no_pruning_logs(monkeypatch, claim_segments, caplog):
    """Measured and related subjects are retained without notifications."""
    relation = claims.Proposition(statement=claims.Relation(kind="counterpart", to="s.root"))
    connected = model_claim("s.connected", propositions=[relation])
    root = model_claim("s.root", quantities=["{q.magnitude_0}"])
    install_openai(monkeypatch, llm._Claims(claims=[connected, root]))
    caplog.set_level(logging.DEBUG, logger=llm.__name__)

    result = extract_test_claims(claim_segments, [magnitude(7)])

    assert [claim.subject.id for claim in result] == ["s.connected", "s.root"]
    assert not [record for record in caplog.records if record.name == llm.__name__]


def test_invalid_claim_reference_raises_before_pruning_logs(monkeypatch, claim_segments, caplog):
    """An invalid later claim prevents notifications for earlier prune candidates."""
    install_openai(
        monkeypatch,
        llm._Claims(claims=[model_claim("s.prunable"), model_claim("s.invalid", quantities=["{q.unknown}"])]),
    )
    caplog.set_level(logging.DEBUG, logger=llm.__name__)
    summaries = []

    with pytest.raises(llm.ModelOutputError, match="unknown quantity"):
        extract_test_claims(claim_segments, [], on_call=summaries.append)

    assert not [record for record in caplog.records if record.name == llm.__name__]
    assert len(summaries) == 1
    assert not summaries[0].success
