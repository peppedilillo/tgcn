"""Tests for LLM requests."""

from datetime import datetime
from datetime import UTC
from types import SimpleNamespace
from unittest.mock import Mock, MagicMock

from _reported_samples import event_time
from _reported_samples import event_duration
from _reported_samples import fluence
from _reported_samples import magnitude
from _reported_samples import redshift
from pydantic import ValidationError
import pytest

from gcn_circular_parser import llm
from gcn_circular_parser import reported
from gcn_circular_parser.llm import _LineAnnotation
from gcn_circular_parser.llm import _LineAnnotations
from gcn_circular_parser.llm import _Quantities
from gcn_circular_parser.llm import annotate_lines
from gcn_circular_parser.llm import extract_quantities
from gcn_circular_parser.segmenter import AnnotatedLine
from gcn_circular_parser.segmenter import Line
from gcn_circular_parser.segmenter import Segment

QUANTITY_CONTEXT = {
    "number": 12345,
    "subject": "A test circular",
    "date": datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC),
    "submitter": "A Submitter",
}


def retry_test_quantities(segments, **kwargs):
    """Explicitly allow a second extraction with caller-supplied settings."""
    fallback = llm.RequestSettings("fallback", "", None, None, None, None)
    return llm.retry(extract_quantities, retry_settings=fallback)(
        segments,
        **QUANTITY_CONTEXT,
        **kwargs,
    )


def extract_test_quantities(segments, **kwargs):
    """Extract quantities with a representative circular header."""
    return extract_quantities(segments, **QUANTITY_CONTEXT, **kwargs)


@pytest.fixture(autouse=True)
def llm_models(monkeypatch):
    """Provide model names while tests replace live LLM requests."""
    monkeypatch.setenv("LLM_API_KEY", "test")
    monkeypatch.setenv("LLM_BASE_URL", "https://example.invalid")
    monkeypatch.setenv("LINES_LLM_MODEL", "line-model")
    monkeypatch.setenv("QUANTITIES_LLM_MODEL", "quantity-model")
    monkeypatch.delenv("REPAIR_LLM_MODEL", raising=False)
    monkeypatch.delenv("LLM_SERVICE_TIER", raising=False)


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
        reported.SexagesimalCoordinatePair,
    ],
)
def test_matches_numeric_tokens_in_unsigned_contexts(source, token_type, candidate, expected, parent):
    """Unsigned components may omit leading signs but preserve number spelling."""
    token = token_type(text=candidate, segment_id=0)

    assert llm._token_is_in_source(token, (parent,), source) is expected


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


@pytest.mark.parametrize(
    ("environment", "missing"),
    [
        ({}, "LLM_BASE_URL"),
        ({"LLM_API_KEY": "provider-key"}, "LLM_BASE_URL"),
        ({"LLM_BASE_URL": "https://llm.example/v1"}, "LLM_API_KEY"),
        ({"LLM_API_KEY": "  ", "LLM_BASE_URL": "https://llm.example/v1"}, "LLM_API_KEY"),
    ],
)
def test_get_client_rejects_missing_provider_settings(monkeypatch, environment, missing):
    """Absent or blank generic settings fail before client construction."""
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    for name, value in environment.items():
        monkeypatch.setenv(name, value)
    openai = Mock()
    monkeypatch.setattr(llm, "OpenAI", openai)

    with pytest.raises(ValueError, match=f"Missing LLM configuration: {missing}"):
        llm.default_client()

    openai.assert_not_called()


def test_default_client_reads_provider_credentials(monkeypatch):
    """Default credentials are read when requested."""
    monkeypatch.setenv("LLM_API_KEY", "provider-key")
    monkeypatch.setenv("LLM_BASE_URL", "https://llm.example/v1")

    assert llm.default_client() == llm.Client("https://llm.example/v1", "provider-key")


@pytest.mark.parametrize(
    ("operation", "input_value", "parsed"),
    [
        (annotate_lines, [Line(id=0, value="A line")], _LineAnnotations(body=[_LineAnnotation(id=0, kind="other")])),
        (extract_test_quantities, [Segment(id=0, value="A segment", kind="other")], _Quantities(quantities=[])),
    ],
)
def test_llm_operations_use_client_factory(monkeypatch, operation, input_value, parsed):
    """Each LLM operation obtains its request client through the factory."""
    install_openai(monkeypatch, parsed)
    client_factory = Mock(return_value=llm.Client("https://example.invalid", "test"))
    monkeypatch.setattr(llm, "default_client", client_factory)

    operation(input_value)

    client_factory.assert_called_once_with()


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

    annotations = annotate_lines(lines)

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
        annotate_lines([Line(id=0, value="A line")])


def test_rejects_duplicate_input_line_ids():
    """Input line IDs must identify lines unambiguously."""
    lines = [Line(id=0, value="First"), Line(id=0, value="Second")]

    with pytest.raises(ValueError, match="IDs must be unique"):
        annotate_lines(lines)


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
        annotate_lines([Line(id=0, value="First"), Line(id=1, value="Second")])


def test_requests_structured_quantities_from_segments(monkeypatch):
    """Quantity extraction sends header context and unannotated segment values."""
    quantity = event_time(1)
    responses = install_openai(monkeypatch, _Quantities(quantities=[quantity]))
    segments = [
        Segment(id=0, value="Authors report:", kind="authors"),
        Segment(id=1, value="The event triggered at 2026-01-02T03:04:05Z.", kind="other"),
    ]

    assert extract_test_quantities(segments) == [quantity]
    assert responses.request["input"] == (
        '{"number":12345,"subject":"A test circular",'
        '"date":"2026-01-02T03:04:05Z","submitter":"A Submitter",'
        '"segments":[{"id":0,"value":"Authors report:"},'
        '{"id":1,"value":"The event triggered at 2026-01-02T03:04:05Z."}]}'
    )
    assert responses.request["text_format"] is _Quantities


def test_quantity_extraction_succeeds_without_repair(monkeypatch):
    """A usable first response makes one extraction attempt."""
    responses = install_openai(monkeypatch, _Quantities(quantities=[]))

    assert retry_test_quantities([Segment(id=0, value="A segment", kind="other")]) == []
    assert len(responses.requests) == 1


def test_quantity_extraction_repairs_unusable_output(monkeypatch):
    """A repair attempt replaces unusable output with a valid extraction."""
    quantity = magnitude(0)
    responses = install_openai(
        monkeypatch,
        _Quantities(quantities=[magnitude(1)]),
        _Quantities(quantities=[quantity]),
    )

    result = retry_test_quantities([Segment(id=0, value="Magnitude 20.1", kind="other")])

    assert result == [quantity]
    assert len(responses.requests) == 2


def test_quantity_extraction_repairs_a_response_validation_error(monkeypatch):
    """A response validation error starts one repair attempt."""
    with pytest.raises(ValidationError) as caught:
        _Quantities.model_validate({"quantities": [{}]})
    responses = install_openai(monkeypatch, caught.value, _Quantities(quantities=[]))

    assert retry_test_quantities([Segment(id=0, value="A segment", kind="other")]) == []
    assert len(responses.requests) == 2


def test_quantity_extraction_propagates_unusable_output_without_repair(monkeypatch):
    """Direct extraction preserves the unusable-output error."""
    responses = install_openai(monkeypatch, _Quantities(quantities=[magnitude(1)]))

    with pytest.raises(llm.ModelOutputError):
        extract_test_quantities([Segment(id=0, value="Magnitude 20.1", kind="other")])

    assert len(responses.requests) == 1


def test_quantity_extraction_stops_after_a_failed_repair(monkeypatch):
    """A failed repair is chained to the initial unusable-output error."""
    responses = install_openai(
        monkeypatch,
        _Quantities(quantities=[magnitude(1)]),
        _Quantities(quantities=[magnitude(1)]),
    )

    with pytest.raises(llm.ModelOutputError) as caught:
        retry_test_quantities([Segment(id=0, value="Magnitude 20.1", kind="other")])

    assert isinstance(caught.value.__cause__, llm.ModelOutputError)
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
            [Segment(id=0, value="A segment", kind="other")],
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
    monkeypatch.delenv("QUANTITIES_LLM_MODEL")
    monkeypatch.setattr(llm, "default_client", lambda: pytest.fail("A client should not be created"))

    assert extract_test_quantities([]) == []


def test_rejects_duplicate_segment_ids_before_repair(monkeypatch):
    """Invalid input fails before client setup or a repair attempt."""
    monkeypatch.setattr(llm, "default_client", lambda: pytest.fail("A client should not be created"))
    segments = [Segment(id=0, value="First", kind="other"), Segment(id=0, value="Second", kind="other")]

    with pytest.raises(ValueError, match="IDs must be unique"):
        retry_test_quantities(segments)


def test_rejects_a_missing_segment_for_calendar_and_clock_tokens(monkeypatch):
    """Calendar and clock tokens still require a supplied source segment."""
    quantity = event_time(2)
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    with pytest.raises(llm.ModelOutputError, match="token outside"):
        extract_test_quantities([Segment(id=0, value="A segment", kind="other")])


def test_rejects_a_token_absent_from_its_source_segment(monkeypatch):
    """A token's exact text must occur in its claimed source segment."""
    quantity = magnitude(0)
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    with pytest.raises(llm.ModelOutputError, match="token absent"):
        extract_test_quantities([Segment(id=0, value="The source was not detected", kind="other")])


def test_rejects_a_sigma_token_that_only_matches_part_of_source_numbers(monkeypatch):
    """A sigma token cannot borrow digits from a magnitude or circular ID."""
    payload = magnitude(0, "23.2").model_dump()
    payload["confidence_level"] = {"kind": "sigma", "value": {"text": "3", "segment_id": 0}}
    quantity = _Quantities.model_validate({"quantities": [payload]}).quantities[0]
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    with pytest.raises(llm.ModelOutputError, match="token absent"):
        extract_test_quantities([Segment(id=0, value="Magnitude 23.2 in GCN 44903", kind="other")])


def test_rejects_a_token_copied_from_the_header(monkeypatch):
    """Header values provide context but are not valid token sources."""
    quantity = redshift(0, str(QUANTITY_CONTEXT["number"]))
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    with pytest.raises(llm.ModelOutputError, match="token absent"):
        extract_test_quantities([Segment(id=0, value="No redshift is reported", kind="other")])


def test_discards_exact_duplicate_quantities(monkeypatch):
    """Repeated identical model output becomes one quantity."""
    quantity = event_time(0)
    install_openai(monkeypatch, _Quantities(quantities=[quantity, quantity]))

    segment = Segment(id=0, value="The event triggered at 2026-01-02T03:04:05Z.", kind="other")

    assert extract_test_quantities([segment]) == [quantity]


def test_preserves_a_magnitude_without_time_or_band(monkeypatch):
    """Incomplete magnitude quantities remain available to downstream logic."""
    quantity = magnitude(0)
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    assert extract_test_quantities([Segment(id=0, value="The source has magnitude 20.1", kind="other")]) == [quantity]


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
        Segment(id=0, value="2026-01-02T03:04:05Z", kind="other"),
        Segment(id=1, value="2026-01-03T03:04:05Z", kind="other"),
        Segment(id=2, value="redshift 0.1", kind="other"),
        Segment(id=3, value="redshift 0.2", kind="other"),
    ]

    assert extract_test_quantities(segments) == quantities


def test_preserves_a_contextual_magnitude_upper_limit(monkeypatch):
    """A semantic upper limit remains a distinct magnitude kind."""
    quantity = magnitude(0, "19.37", "J", is_upper_limit=True)
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    segments = [Segment(id=0, value="5-sigma upper limit: J = 19.37", kind="other")]

    assert extract_test_quantities(segments) == [quantity]


def test_accepts_a_sigma_numeric_token_from_a_complete_source_number(monkeypatch):
    """A numeric sigma token may match the number before a hyphen."""
    quantity = magnitude_with_sigma_level({"text": "3", "segment_id": 0})
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    result = extract_test_quantities([Segment(id=0, value="A 3-sigma magnitude is 20.1", kind="other")])

    assert result == [quantity]


def test_accepts_a_calendar_year_that_is_part_of_a_source_number(monkeypatch):
    """Calendar components use substring validation within their source segment."""
    quantity = event_time(0)
    assert quantity.value.date.year is not None
    quantity.value.date.year.text = "202"
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    result = extract_test_quantities([Segment(id=0, value="2026-01-02T03:04:05Z", kind="other")])

    assert result == [quantity]


def test_rejects_an_integer_token_that_only_matches_part_of_a_non_date_number(monkeypatch):
    """A scale token cannot borrow digits from an ordinary source number."""
    quantity = fluence(0, exponent="202")
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    with pytest.raises(llm.ModelOutputError, match="token absent"):
        extract_test_quantities([Segment(id=0, value="Fluence 1.2 in 2026", kind="other")])


def test_accepts_complete_numeric_tokens_from_an_iso_datetime(monkeypatch):
    """Date and time components may be validated from one ISO timestamp."""
    quantity = event_time(0)
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    result = extract_test_quantities([Segment(id=0, value="2026-01-02T03:04:05Z", kind="other")])

    assert result == [quantity]


def test_extracts_calendar_and_clock_components_from_a_compact_timestamp(monkeypatch):
    """Calendar and clock components may be substrings of a compact timestamp."""
    quantity = reported.DetectionTime(instruments=[], value=compact_calendar_datetime(0))
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    result = extract_test_quantities([Segment(id=0, value="20260810_001106UT", kind="other")])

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

    result = extract_test_quantities([Segment(id=0, value="08:04.35.31 UT", kind="other")])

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

    result = extract_test_quantities([Segment(id=0, value="Magnitude 20.1 on 2026 Aug 09.1158 UT", kind="other")])

    assert result == [quantity]


def test_rejects_an_absent_calendar_component(monkeypatch):
    """Calendar substring validation still requires the token text in its segment."""
    timestamp = compact_calendar_datetime(0)
    assert timestamp.date.year is not None
    timestamp.date.year.text = "2025"
    quantity = reported.DetectionTime(instruments=[], value=timestamp)
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    with pytest.raises(llm.ModelOutputError, match="token absent"):
        extract_test_quantities([Segment(id=0, value="20260810_001106UT", kind="other")])


def test_rejects_a_non_date_fragment_from_a_compact_timestamp(monkeypatch):
    """A non-date quantity value cannot borrow digits from a compact timestamp."""
    quantity = magnitude(0, "202")
    quantity.time = compact_calendar_datetime(0)
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    with pytest.raises(llm.ModelOutputError, match="token absent"):
        extract_test_quantities([Segment(id=0, value="20260810_001106UT", kind="other")])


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
        extract_test_quantities([Segment(id=0, value="Magnitude 20.1 at 20260810_001106UT", kind="other")])


def test_rejects_a_duration_fragment_from_a_compact_timestamp(monkeypatch):
    """Durations retain complete-number validation."""
    quantity = event_duration(0, text="1")
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    with pytest.raises(llm.ModelOutputError, match="token absent"):
        extract_test_quantities([Segment(id=0, value="20260810_001106UT", kind="other")])


def test_accepts_a_numeric_token_before_trailing_punctuation(monkeypatch):
    """A trailing source period does not become part of a numeric token."""
    quantity = magnitude(0, "23")
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    result = extract_test_quantities([Segment(id=0, value="The magnitude is 23.", kind="other")])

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

    result = extract_test_quantities([Segment(id=0, value="T90 = 17 +9/-5 s", kind="other")])

    assert result == [quantity]


def test_extracts_symmetric_uncertainty_from_a_signed_value(monkeypatch):
    """An unsigned symmetric magnitude may come from a signed source value."""
    quantity = magnitude(0, "1.03")
    quantity.uncertainty = reported.SymmetricUncertainty(
        kind="symmetric",
        magnitude=reported.UnsignedNumericToken(text="0.02", segment_id=0),
    )
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    result = extract_test_quantities([Segment(id=0, value="Measurement 1.03 +/-0.02", kind="other")])

    assert result == [quantity]


def test_extracts_a_spelled_sigma_confidence_level(monkeypatch):
    """A word-valued sigma level does not require a fabricated source token."""
    quantity = magnitude_with_sigma_level("three")
    install_openai(monkeypatch, _Quantities(quantities=[quantity]))

    result = extract_test_quantities([Segment(id=0, value="A three-sigma magnitude is 20.1", kind="other")])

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
        extract_test_quantities([Segment(id=0, value="A segment", kind="other")])


def test_rejects_a_response_without_parsed_quantities(monkeypatch):
    """An absent structured response cannot become public quantities."""
    install_openai(monkeypatch, None)

    with pytest.raises(llm.ModelOutputError, match="no structured output"):
        extract_test_quantities([Segment(id=0, value="A segment", kind="other")])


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
        extract_test_quantities([Segment(id=0, value=f"T90 = {sign}17 +/-2 s", kind="other")])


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
            [Segment(id=0, value="Magnitude 20.1", kind="other")],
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
            [Segment(id=0, value="A segment", kind="other")],
            on_call=on_call,
        )

    assert caught.value is callback_error
    assert len(responses.requests) == callback_attempt


def test_quantity_configuration_failure_does_not_retry(monkeypatch):
    """Failure before a call summary does not trigger repair."""
    error = ValueError("configuration unavailable")
    factory = Mock(side_effect=error)
    monkeypatch.setattr(llm, "default_client", factory)
    summaries = []

    with pytest.raises(ValueError) as caught:
        retry_test_quantities(
            [Segment(id=0, value="A segment", kind="other")],
            on_call=summaries.append,
        )

    assert caught.value is error
    factory.assert_called_once_with()
    assert summaries == []


def test_quantity_core_does_not_retry(monkeypatch):
    """The core performs one attempt even when repair is configured."""
    monkeypatch.setenv("REPAIR_LLM_MODEL", "repair-model")
    error = RuntimeError("request failed")
    responses = install_openai(monkeypatch, error)
    summaries = []

    with pytest.raises(RuntimeError) as caught:
        llm.extract_quantities(
            [Segment(id=0, value="A segment", kind="other")],
            **QUANTITY_CONTEXT,
            on_call=summaries.append,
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
            [Segment(id=0, value="A segment", kind="other")],
            on_call=summaries.append,
        )

    assert len(responses.requests) == 1
    (summary,) = summaries
    assert not summary.success


def test_retry_composes_with_line_annotation(monkeypatch):
    """The same wrapper can retry a failed line annotation call."""
    parsed = _LineAnnotations(body=[_LineAnnotation(id=0, kind="other")])
    responses = install_openai(monkeypatch, None, parsed)
    fallback = llm.RequestSettings("fallback", "", None, None, None, None)
    summaries = []

    result = llm.retry(annotate_lines, retry_settings=fallback)(
        [Line(id=0, value="A line")],
        on_call=summaries.append,
    )

    assert result == [AnnotatedLine(id=0, value="A line", kind="other")]
    assert len(responses.requests) == 2
    assert [summary.success for summary in summaries] == [False, True]


@pytest.mark.parametrize(
    ("operation", "input_value", "schema"),
    [
        (annotate_lines, [Line(id=0, value="A line")], _LineAnnotations),
        (extract_test_quantities, [Segment(id=0, value="A segment", kind="other")], _Quantities),
    ],
)
def test_output_schema_errors_share_a_public_type(monkeypatch, operation, input_value, schema):
    """Both operations translate schema failures and preserve their cause."""
    with pytest.raises(ValidationError) as original:
        schema.model_validate({})
    install_openai(monkeypatch, original.value)
    summaries = []

    with pytest.raises(llm.ModelOutputError) as caught:
        operation(input_value, on_call=summaries.append)

    assert caught.value.__cause__ is original.value
    (summary,) = summaries
    assert not summary.success


@pytest.mark.parametrize(
    ("operation", "input_value"),
    [
        (annotate_lines, [Line(id=0, value="A line")]),
        (extract_test_quantities, [Segment(id=0, value="A segment", kind="other")]),
    ],
)
def test_unexpected_parsing_errors_are_not_reclassified(monkeypatch, operation, input_value):
    """Unexpected parser failures retain their original exception identity."""
    error = RuntimeError("unexpected parser failure")
    install_openai(monkeypatch, error)

    with pytest.raises(RuntimeError) as caught:
        operation(input_value)

    assert caught.value is error


@pytest.mark.parametrize(
    ("operation", "item"),
    [
        (annotate_lines, Line(id=0, value="A line")),
        (extract_test_quantities, Segment(id=0, value="A segment", kind="other")),
    ],
)
def test_input_validation_is_not_a_model_output_error(operation, item):
    """Caller input retains Pydantic's validation error type."""
    with pytest.raises(ValidationError) as caught:
        operation([item, item])

    assert not isinstance(caught.value, llm.ModelOutputError)


def test_empty_lines_skip_configuration_and_call_reporting(monkeypatch):
    """Empty annotation input needs neither credentials nor a model call."""
    monkeypatch.setattr(llm, "default_client", lambda: pytest.fail("No client needed"))
    summaries = []

    assert annotate_lines([], on_call=summaries.append) == []
    assert summaries == []
