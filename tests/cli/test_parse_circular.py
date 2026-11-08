"""Tests for the full-pipeline parse CLI."""

from io import BytesIO
import json
from types import SimpleNamespace
from unittest.mock import Mock, patch

from _reported_samples import event_duration, event_time, fluence, flux, magnitude, radio_flux, redshift
from click.testing import CliRunner
import pytest

from gcn_circular_parser import circulars, claims, llm, normalized, reported
from gcn_circular_parser.parser import Parser
from gcn_circular_parser.segmenter import AnnotatedLine
from gcn_circular_tools.cli import parse


@pytest.fixture
def circular():
    return circulars.Circular(
        circularId=44478,
        subject="GRB 260430B",
        createdOn=1777997199000,
        submitter="Example observer",
        body="Redshift is 0.50.",
    )


@pytest.fixture
def pipeline(circular, monkeypatch):
    quantity = redshift(0, "0.50")
    stages = SimpleNamespace(
        lines=Mock(return_value=[AnnotatedLine(id=0, value=circular.body, kind="other")]),
        quantities=Mock(return_value=[quantity]),
        claims=Mock(
            return_value=[
                claims.Claim[reported.Quantity](
                    subject=claims.Subject(id="s.burst", aliases=["GRB 260430B"]),
                    propositions=[],
                    quantities=[quantity],
                )
            ]
        ),
    )

    def emit_call(operation):
        def invoke(*args, client, settings, on_call):
            on_call(llm.Meta(success=True, elapsed_seconds=0.1, response_id=None, url=client.url, settings=settings, usage=llm.TokenUsage(input=10, output=5)))
            return operation.return_value

        return invoke

    for stage, name in (
        (stages.lines, "annotate_lines_responses"),
        (stages.quantities, "extract_quantities"),
        (stages.claims, "extract_claims"),
    ):
        stage.side_effect = emit_call(stage)
        monkeypatch.setattr(circulars, name, stage)
    return stages


def invoke(config_path, circular):
    return CliRunner().invoke(parse.main, ["--config", str(config_path), "-"], input=circular.to_json())


def claim_payload(output):
    return json.loads(output.split("CLAIMS:\n", maxsplit=1)[1].split("\n\nLLM CALLS:", maxsplit=1)[0])


def test_runs_parser_parse_once_with_mocked_model_calls(config_path, circular, pipeline):
    with patch.object(Parser, "parse", autospec=True, side_effect=Parser.parse) as parsing:
        result = invoke(config_path, circular)

    assert result.exit_code == 0, result.exception
    parsing.assert_called_once()
    assert parsing.call_args.args[1] == circular
    for stage in (pipeline.lines, pipeline.quantities, pipeline.claims):
        stage.assert_called_once()
    assert claim_payload(result.stdout)[0]["quantities"][0]["value"] == "0.50"


def test_downloads_a_circular_by_id(config_path, circular, pipeline, monkeypatch):
    download = Mock(return_value=BytesIO(circular.to_json().encode()))
    monkeypatch.setattr(circulars, "urlopen", download)

    result = CliRunner().invoke(parse.main, ["--config", str(config_path), "44478"])

    assert result.exit_code == 0, result.exception
    assert download.call_args.args[0] == "https://gcn.nasa.gov/circulars/44478.json"
    assert result.stdout.startswith(
        "TITLE:   GCN CIRCULAR\nNUMBER:  44478\nSUBJECT: GRB 260430B\n"
        "DATE:    26/05/05 16:06:39 GMT\nFROM:    Example observer\n\n"
        f"{circular.body}\n\nCLAIMS:\n"
    )


@pytest.mark.parametrize("has_claims", [False, True])
def test_prints_original_body_before_claims(config_path, circular, pipeline, has_claims):
    circular.body = "An observer reports:\n\n  Band | Magnitude\n  r    | 20.1\n"
    pipeline.lines.return_value = [
        AnnotatedLine(id=index, value=value, kind="other") for index, value in enumerate(circular.body.splitlines())
    ]
    if not has_claims:
        pipeline.claims.return_value = []

    result = invoke(config_path, circular)

    assert result.exit_code == 0, result.exception
    body = result.stdout.split("\n\n", maxsplit=1)[1].rsplit("\n\nCLAIMS:\n", maxsplit=1)[0]
    assert body == circular.body
    assert bool(claim_payload(result.stdout)) == has_claims


def test_displays_aliases_uncertainty_and_negation(config_path, circular, pipeline):
    propositions = [
        claims.Proposition(statement=claims.Class(name=claims.SciClass.LONG_GRB)),
        claims.Proposition(
            statement=claims.Not(statement=claims.Class(name=claims.SciClass.SHORT_GRB)),
            qualifier=claims.Qualifier.UNCERTAIN,
        ),
    ]
    original = pipeline.claims.return_value[0]
    pipeline.claims.return_value[0] = original.model_copy(update={"propositions": tuple(propositions)})

    result = invoke(config_path, circular)

    assert result.exit_code == 0, result.exception
    claim = claim_payload(result.stdout)[0]
    assert claim["subject"]["id"] == "s.burst"
    assert claim["subject"]["aliases"] == ["GRB 260430B"]
    assert claim["propositions"] == [
        {"statement": {"kind": "class", "name": "long_grb"}, "qualifier": "asserted"},
        {
            "statement": {"kind": "not", "statement": {"kind": "class", "name": "short_grb"}},
            "qualifier": "uncertain",
        },
    ]


@pytest.mark.parametrize(
    "statement",
    [
        claims.Relation(kind="counterpart", to="s.burst"),
        claims.Relation(kind="host", to="s.burst"),
        claims.Relation(kind="localization_compatible", to="s.burst"),
        claims.Relation(kind="other", to="s.burst"),
    ],
)
@pytest.mark.parametrize("negated", [False, True])
def test_preserves_relation_targets_and_measurement_free_subjects(config_path, circular, pipeline, statement, negated):
    statement = claims.Not(statement=statement) if negated else statement
    proposition = claims.Proposition(statement=statement, qualifier=claims.Qualifier.UNCERTAIN)
    pipeline.claims.return_value.append(
        claims.Claim[reported.Quantity](subject=claims.Subject(id="s.other"), propositions=[proposition])
    )

    result = invoke(config_path, circular)

    assert result.exit_code == 0, result.exception
    burst, other = claim_payload(result.stdout)
    assert burst["subject"]["id"] == "s.burst"
    assert other == {
        "subject": {"id": "s.other", "aliases": [], "citations": []},
        "propositions": [proposition.model_dump(mode="json")],
        "quantities": [],
    }


def test_displays_normalized_precision_units_uncertainties_and_limits(config_path, circular, pipeline):
    duration = event_duration(0)
    duration.value.text = "18.00"
    duration.uncertainty = reported.SymmetricUncertainty(
        kind="symmetric", magnitude=reported.UnsignedNumericToken(text="0.20", segment_id=0)
    )
    original = pipeline.claims.return_value[0]
    pipeline.claims.return_value[0] = original.model_copy(
        update={
            "quantities": (
                duration,
                fluence(0),
                flux(0, kind="upper_limit"),
                magnitude(0, is_upper_limit=True),
            )
        }
    )

    result = invoke(config_path, circular)

    assert result.exit_code == 0, result.exception
    duration, fluence_value, flux_limit, magnitude_limit = claim_payload(result.stdout)[0]["quantities"]
    assert duration["value_seconds"] == "18.00"
    assert duration["uncertainty_seconds"] == {"type": "Uncertainty", "upper": "0.20", "lower": "0.20"}
    assert fluence_value["value_erg_per_cm2"] == "1.2E-6"
    assert flux_limit["type"] == "UpperLimit"
    assert flux_limit["quantity"]["type"] == "HEFlux"
    assert flux_limit["quantity"]["unit"] == "ph/cm2/s"
    assert magnitude_limit["type"] == "UpperLimit"
    assert magnitude_limit["quantity"]["type"] == "Magnitude"
    assert "{q." not in result.stdout
    assert "segment_id" not in result.stdout


def test_displays_radio_measurements_and_limits_alongside_high_energy_quantities(config_path, circular, pipeline):
    token = reported.UnsignedNumericToken(text="6", segment_id=0)
    frequency = reported.Frequency(value=token, unit="gigahertz")
    original = pipeline.claims.return_value[0]
    pipeline.claims.return_value[0] = original.model_copy(
        update={
            "quantities": (
                radio_flux(0, frequency=frequency),
                radio_flux(0, kind="upper_limit", frequency=frequency),
                flux(0),
                fluence(0),
            )
        }
    )

    result = invoke(config_path, circular)

    assert result.exit_code == 0, result.exception
    radio, radio_limit, he_flux, he_fluence = claim_payload(result.stdout)[0]["quantities"]
    assert radio["type"] == "RadioFlux"
    assert radio["frequency_ghz"] == "6"
    assert radio["unit"] == "Jy/beam"
    assert radio_limit["type"] == "UpperLimit"
    assert radio_limit["quantity"]["type"] == "RadioFlux"
    assert he_flux["type"] == "HEFlux"
    assert he_fluence["type"] == "HEFluence"


def test_displays_calendar_and_relative_times(config_path, circular, pipeline):
    time = event_time(0)
    time.value.date.year.text = "26"
    photometry = magnitude(0)
    photometry.time = reported.RelativeTimeOffset(
        kind="relative",
        offset=reported.UnsignedNumericToken(text="1.20", segment_id=0),
        offset_unit="minute",
        direction="before",
    )
    original = pipeline.claims.return_value[0]
    pipeline.claims.return_value[0] = original.model_copy(update={"quantities": (time, photometry)})

    result = invoke(config_path, circular)

    assert result.exit_code == 0, result.exception
    detection, magnitude_value = claim_payload(result.stdout)[0]["quantities"]
    assert detection["value"]["year"] == 2026
    assert detection["value"]["timezone"] == "UTC"
    assert magnitude_value["time"] == {"type": "RelativeTime", "offset_seconds": "-72.0", "t0": None}


def test_appends_ordered_call_metadata(config_path, circular, pipeline):
    result = invoke(config_path, circular)

    assert result.exit_code == 0, result.exception
    content, summary = result.stdout.split("\n\nLLM CALLS:\n")
    assert "CLAIMS:" in content
    rows = [row.split() for row in summary.splitlines()[1:]]
    assert [row[:3] for row in rows] == [
        ["parse", "line-model", "OK"],
        ["parse", "quantity-model", "OK"],
        ["parse", "claim-model", "OK"],
    ]
    assert all(row[3:] == ["0.1s", "10", "5", "—", "—"] for row in rows)
    assert "\x1b" not in result.stdout
    assert result.stderr == ""


@pytest.mark.parametrize("stage", ["lines", "quantities", "claims"])
def test_failed_model_stage_preserves_metadata_and_exception(config_path, circular, pipeline, stage):
    error = RuntimeError("Model call failed")

    def fail(*args, client, settings, on_call):
        on_call(llm.Meta(success=False, elapsed_seconds=0.1, response_id=None, url=client.url, settings=settings, usage=None))
        raise error

    getattr(pipeline, stage).side_effect = fail

    result = invoke(config_path, circular)

    assert result.exit_code != 0
    assert result.exception is error
    assert "CLAIMS:" not in result.stdout
    rows = result.stdout.split("LLM CALLS:\n")[1].splitlines()[1:]
    expected_count = ["lines", "quantities", "claims"].index(stage) + 1
    assert len(rows) == expected_count
    assert rows[-1].split()[:3] == [
        "parse",
        {"lines": "line-model", "quantities": "quantity-model", "claims": "claim-model"}[stage],
        "FAILED",
    ]


def test_claim_retries_are_reported_without_repeating_earlier_stages(config_path, circular, pipeline):
    configuration = json.loads(config_path.read_text())
    configuration["claims"].append({"api": "responses", "model": "fallback-model", "parameters": {}})
    config_path.write_text(json.dumps(configuration))

    def attempt(*args, client, settings, on_call):
        success = pipeline.claims.call_count == 2
        on_call(llm.Meta(success=success, elapsed_seconds=0.1, response_id=None, url=client.url, settings=settings, usage=None))
        if not success:
            raise llm.ModelOutputError("Invalid claims")
        return pipeline.claims.return_value

    pipeline.claims.side_effect = attempt

    result = invoke(config_path, circular)

    assert result.exit_code == 0, result.exception
    pipeline.lines.assert_called_once()
    pipeline.quantities.assert_called_once()
    assert pipeline.claims.call_count == 2
    rows = result.stdout.split("LLM CALLS:\n")[1].splitlines()[1:]
    assert [row.split()[:3] for row in rows[-2:]] == [
        ["parse", "claim-model", "FAILED"],
        ["parse", "fallback-model", "OK"],
    ]


@pytest.mark.parametrize("error", [ValueError("broken quantity"), NotImplementedError("unsupported quantity")])
def test_normalization_diagnostic_preserves_collected_calls(config_path, circular, pipeline, monkeypatch, error):
    monkeypatch.setattr(normalized, "normalize", Mock(side_effect=error))

    result = invoke(config_path, circular)

    assert result.exception is error
    assert "CLAIMS:" not in result.stdout
    assert "LLM CALLS:" in result.stdout
    assert len(result.stdout.split("LLM CALLS:\n")[1].splitlines()[1:]) == 3


@pytest.mark.parametrize("stage", ["lines", "quantities", "claims"])
@pytest.mark.parametrize("missing", [None, "omit"])
def test_requires_each_stage_before_reading_input(config_path, monkeypatch, stage, missing):
    configuration = json.loads(config_path.read_text())
    if missing == "omit":
        del configuration[stage]
    else:
        configuration[stage] = None
    config_path.write_text(json.dumps(configuration))
    read = Mock(side_effect=AssertionError("Inputs must not be read"))
    model = Mock(side_effect=AssertionError("Models must not be called"))
    monkeypatch.setattr(parse, "read_circular_source", read)
    monkeypatch.setattr(llm, "OpenAI", model)

    result = CliRunner().invoke(parse.main, ["--config", str(config_path), "-"])

    assert result.exit_code != 0
    assert "is not configured" in result.stderr
    assert result.stdout == ""
    read.assert_not_called()
    model.assert_not_called()


@pytest.mark.parametrize("payload", ["not json", "[]", '{"circularId": 1}'])
def test_reports_invalid_stdin_as_a_command_error(config_path, monkeypatch, payload):
    parsing = Mock(side_effect=AssertionError("Parsing must not start"))
    monkeypatch.setattr(Parser, "parse", parsing)

    result = CliRunner().invoke(parse.main, ["--config", str(config_path), "-"], input=payload)

    assert result.exit_code != 0
    assert "Error: Could not read circular:" in result.stderr
    assert "Traceback" not in result.output
    parsing.assert_not_called()


def test_empty_circular_displays_empty_claims_without_calls(config_path, circular, monkeypatch):
    circular.body = ""
    model = Mock(side_effect=AssertionError("Models must not be called"))
    monkeypatch.setattr(llm, "OpenAI", model)

    result = invoke(config_path, circular)

    assert result.exit_code == 0, result.exception
    assert claim_payload(result.stdout) == []
    assert "LLM CALLS:" not in result.stdout
    model.assert_not_called()


def test_displays_citations(config_path, circular, pipeline):
    original = pipeline.claims.return_value[0]
    pipeline.claims.return_value[0] = original.model_copy(
        update={"subject": original.subject.model_copy(update={"citations": (12345, 12346)})}
    )

    result = invoke(config_path, circular)

    assert result.exit_code == 0, result.exception
    assert claim_payload(result.stdout)[0]["subject"]["citations"] == [12345, 12346]
