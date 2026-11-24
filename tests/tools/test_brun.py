"""Tests for selecting source circulars from a manifest."""

import json
from pathlib import Path
from unittest.mock import ANY
from unittest.mock import Mock

from _llm_samples import COMPLETED_AT
from _reported_samples import redshift
from click import ClickException
from click.testing import CliRunner
import httpx
from openai import APIError
import pytest

from gcn_circular_parser import Circular
from gcn_circular_parser import claims
from gcn_circular_parser import Parser
from gcn_circular_parser import reported
from gcn_circular_parser.config import RequestSettings
from gcn_circular_parser.llm import ErrorInfo
from gcn_circular_parser.llm import Meta
from gcn_circular_parser.llm import ModelOutputError
from gcn_circular_parser.segmenter import AnnotatedLine
from gcn_circular_parser.segmenter import Segment
from gcn_circular_tools import brun
from gcn_circular_tools.brun import claims as claims_module
from gcn_circular_tools.brun import cli as cli_module
from gcn_circular_tools.brun import lines as lines_module
from gcn_circular_tools.brun import quantities as quantities_module
from gcn_circular_tools.brun.cli import main

FIXTURES = Path(__file__).parents[1] / "fixtures"


class SampleOutput(brun.Output):
    """A concrete output with a configurable completion status."""

    id: int | None = None
    succeeded: bool

    @property
    def success(self) -> bool:
        return self.succeeded


def mock_callback(circular: Circular) -> brun.Output:
    """Return a successful sample output for one circular."""
    return SampleOutput(succeeded=True)


def saved_lines(circular: Circular) -> lines_module.LinesOutput:
    """Return a reusable line result for a circular."""
    return lines_module.LinesOutput(
        data=lines_module.LinesData(
            circularId=circular.circularId,
            lines=[
                AnnotatedLine(id=index, value=value, kind="other")
                for index, value in enumerate(circular.body.splitlines())
            ],
        )
    )


def saved_quantities(circular: Circular) -> quantities_module.QuantitiesOutput:
    """Return a reusable quantity result for a short redshift circular."""
    return quantities_module.QuantitiesOutput(
        data=quantities_module.QuantitiesData(
            circularId=circular.circularId,
            segments=[Segment(id=0, value=circular.body, kind="other", reference=(0, len(circular.body)))],
            quantities=[redshift(0)],
        )
    )


@pytest.fixture
def minimanifest():
    """Load the sample manifest records."""
    return brun.read_manifest(FIXTURES / "minimanifest.jsonl")


@pytest.fixture
def minibench1():
    """Load the first sample circular collection."""
    return brun.read_circulars(FIXTURES / "minibench1.jsonl")


@pytest.fixture
def minibench2():
    """Load the second sample circular collection."""
    return brun.read_circulars(FIXTURES / "minibench2.jsonl")


def test_selects_all_manifest_circulars(minimanifest, minibench1, minibench2):
    """A complete manifest selects every source circular."""
    circulars = minibench1 + minibench2

    assert {r.circularId for r in minimanifest} == {c.circularId for c in circulars}
    selected = brun.select_circulars(minimanifest, circulars)

    assert selected == circulars


def test_selects_only_manifest_circulars(minimanifest, minibench1, minibench2):
    """Source circulars absent from the manifest are excluded."""
    selected = brun.select_circulars(minimanifest[:1], minibench1 + minibench2)

    assert selected == [minibench1[0]]


def test_rejects_missing_manifest_circular(minimanifest, minibench1, minibench2):
    """A missing source circular is identified in the error."""
    missing_id = minimanifest[0].circularId
    circulars = [c for c in minibench1 + minibench2 if c.circularId != missing_id]

    with pytest.raises(ValueError, match=rf"\[{missing_id}\]"):
        brun.select_circulars(minimanifest, circulars)


def test_selects_in_manifest_order(minimanifest, minibench1, minibench2):
    """Manifest order takes precedence over source order."""
    circulars = minibench1 + minibench2

    selected = brun.select_circulars(minimanifest[::-1], circulars)

    assert selected == circulars[::-1]


def test_preserves_repeated_manifest_entries(minimanifest, minibench1, minibench2):
    """Repeated manifest entries select the same circular again."""
    selected = brun.select_circulars([minimanifest[0]] * 2, minibench1 + minibench2)

    assert selected == [minibench1[0], minibench1[0]]


def test_rejects_duplicate_source_ids(minimanifest, minibench1, minibench2):
    """Duplicate source IDs are rejected even when their bodies differ."""
    duplicate = minibench1[0].model_copy(update={"body": "A different body"})

    with pytest.raises(ValueError, match=f"Duplicate source circular: {duplicate.circularId}"):
        brun.select_circulars(minimanifest, minibench1 + minibench2 + [duplicate])


def test_empty_manifest_selects_nothing(minibench1, minibench2):
    """An empty manifest selects no circulars from the sources."""
    assert brun.select_circulars([], minibench1 + minibench2) == []


def test_run_concurrent_emits_successful_outputs(minibench1, minibench2):
    """The callback produces one successful output per circular."""
    circulars = minibench1 + minibench2

    outputs = []
    failures = brun.run_concurrent(circulars, mock_callback, batch_size=2, emit=outputs.append)
    assert failures == 0

    assert len(outputs) == len(circulars)
    assert all(isinstance(output, brun.Output) and output.success for output in outputs)


def test_run_concurrent_continues_after_failed_output(minibench1, minibench2):
    """A failed output is retained and processing continues."""
    circulars = minibench1 + minibench2
    processed = []

    def callback(circular: Circular) -> SampleOutput:
        processed.append(circular)
        return SampleOutput(succeeded=len(processed) > 1)

    outputs = []
    failures = brun.run_concurrent(circulars, callback, batch_size=1, emit=outputs.append)
    assert failures == 1

    assert processed == circulars
    assert len(outputs) == len(circulars)
    assert outputs[0].success is False
    assert all(output.success for output in outputs[1:])


def test_run_concurrent_propagates_other_errors(minibench1):
    """A catastrophic callback error aborts the run."""
    errors = (
        RuntimeError("Catastrophic error"),
        # this will catch `ctrl+c`
        BaseException("Even more catastrophic error"),
    )

    for error in errors:

        def callback(circular: Circular) -> brun.Output:
            raise error

        with pytest.raises(BaseException) as raised:
            brun.run_concurrent(minibench1, callback, batch_size=1, emit=lambda output: None)

    assert raised.value is error


def test_run_concurrent_respects_input_order(minibench1, minibench2):
    """Emitted outputs follow the input circular order."""
    circulars = minibench1 + minibench2

    def callback(circular: Circular):
        return SampleOutput(id=circular.circularId, succeeded=True)

    outputs = []
    failures = brun.run_concurrent(circulars, callback, batch_size=2, emit=outputs.append)
    assert failures == 0
    assert [output.id for output in outputs] == [c.circularId for c in circulars]


@pytest.mark.parametrize(
    "error",
    [
        APIError("Request failed", request=httpx.Request("POST", "https://example.invalid"), body=None),
        ModelOutputError("Invalid annotations"),
    ],
    ids=["api-error", "model-output-error"],
)
def test_annotate_lines_preserves_metadata_on_expected_failure(minibench1, error):
    """Failed annotation retains every attempt's metadata and null lines."""
    summaries = [
        Meta(
            completed_at=COMPLETED_AT,
            stage="lines",
            success=False,
            elapsed_seconds=0.1,
            response_id=f"attempt-{attempt}",
            url="https://example.invalid",
            settings=RequestSettings(api="responses", model="test", parameters={}),
            usage=None,
            error=ErrorInfo(phase="request", type=type(error).__name__, message=str(error)),
            version="test",
            version_parser="test",
        )
        for attempt in range(2)
    ]

    def annotate(circular, *, on_call):
        for summary in summaries:
            on_call(summary)
        raise error

    parser = Mock(spec=Parser)
    parser._annotate_lines.side_effect = annotate

    output = lines_module._annotate_lines(minibench1[0], parser)

    assert output.data.circularId == minibench1[0].circularId
    assert output.data.lines is None
    assert output.meta == summaries


@pytest.mark.parametrize("error", [AttributeError("Programming error"), ValueError("Invalid configuration")])
def test_annotate_lines_propagates_unexpected_errors(minibench1, error):
    """Unexpected errors propagate instead of becoming failed outputs."""
    parser = Mock(spec=Parser)
    parser._annotate_lines.side_effect = error

    with pytest.raises(type(error)) as raised:
        lines_module._annotate_lines(minibench1[0], parser)

    assert raised.value is error


def test_empty_annotations_count_as_success():
    """An empty annotation list represents a completed operation."""
    output = lines_module.LinesOutput(data=lines_module.LinesData(circularId=1, lines=[]))

    assert output.success is True


def test_missing_annotations_count_as_failure():
    """Null annotations represent an operation that did not complete."""
    output = lines_module.LinesOutput(data=lines_module.LinesData(circularId=1, lines=None))

    assert output.success is False


def test_extract_quantities_annotates_when_line_output_is_missing(minibench1):
    """Without saved lines, quantity extraction annotates the circular first."""
    circular = minibench1[0]
    parser = Mock(spec=Parser)
    parser._annotate_lines.return_value = [
        AnnotatedLine(id=index, value=value, kind="other") for index, value in enumerate(circular.body.splitlines())
    ]
    parser._extract_quantities.return_value = []

    output = quantities_module._extract_quantities(circular, parser, line_output=None)

    parser._annotate_lines.assert_called_once()
    assert output.success is True


def test_extract_quantities_propagates_failed_line_output(minibench1):
    """Failed saved lines produce a failed result without model calls."""
    circular = minibench1[0]
    parser = Mock(spec=Parser)
    line_output = lines_module.LinesOutput(data=lines_module.LinesData(circularId=circular.circularId))

    output = quantities_module._extract_quantities(circular, parser, line_output=line_output)

    parser._annotate_lines.assert_not_called()
    parser._extract_quantities.assert_not_called()
    assert output.success is False
    assert output.data.segments is None
    assert output.data.quantities is None


def test_extract_quantities_reports_stale_lines_without_model_calls(minibench1, caplog):
    """Stale annotations fail this circular while leaving other jobs runnable."""
    circular = minibench1[0]
    parser = Mock(spec=Parser)
    line_output = saved_lines(circular)
    line_output.data.lines[0].value = "Old text"

    output = quantities_module._extract_quantities(circular, parser, line_output=line_output)

    assert output.success is False
    assert f"Failed circular {circular.circularId} [segmentation]" in caplog.text
    parser._annotate_lines.assert_not_called()
    parser._extract_quantities.assert_not_called()


def test_extract_quantities_propagates_unexpected_value_errors(minibench1, monkeypatch):
    """Unrelated ValueErrors are not treated as segmentation failures."""
    circular = minibench1[0]
    parser = Mock(spec=Parser)
    error = ValueError("Sentence spans lost text")
    monkeypatch.setattr(quantities_module.segmenter, "segment_lines", Mock(side_effect=error))

    with pytest.raises(ValueError) as raised:
        quantities_module._extract_quantities(circular, parser, line_output=saved_lines(circular))

    assert raised.value is error


def test_extract_quantities_reuses_successful_line_output(minibench1):
    """Saved annotations avoid another line annotation call."""
    circular = minibench1[0]
    parser = Mock(spec=Parser)
    parser._extract_quantities.return_value = []
    line_output = lines_module.LinesOutput(
        data=lines_module.LinesData(
            circularId=circular.circularId,
            lines=[
                AnnotatedLine(id=index, value=value, kind="other")
                for index, value in enumerate(circular.body.splitlines())
            ],
        )
    )

    output = quantities_module._extract_quantities(circular, parser, line_output=line_output)

    parser._annotate_lines.assert_not_called()
    parser._extract_quantities.assert_called_once()
    assert output.success is True


def test_extract_quantities_excludes_saved_line_metadata(minibench1):
    """A quantity run records its calls without copying earlier line calls."""
    circular = minibench1[0]
    earlier_call = Meta(
        completed_at=COMPLETED_AT,
        stage="lines",
        success=True,
        elapsed_seconds=0.1,
        response_id=None,
        url="https://example.invalid",
        settings=RequestSettings(api="responses", model="test", parameters={}),
        usage=None,
        version="test",
        version_parser="test",
    )
    quantity_call = earlier_call.model_copy(update={"stage": "quantities"})
    line_output = lines_module.LinesOutput(
        meta=[earlier_call],
        data=lines_module.LinesData(
            circularId=circular.circularId,
            lines=[
                AnnotatedLine(id=index, value=value, kind="other")
                for index, value in enumerate(circular.body.splitlines())
            ],
        ),
    )
    parser = Mock(spec=Parser)

    def extract(circular, *, segments, on_call):
        on_call(quantity_call)
        return []

    parser._extract_quantities.side_effect = extract

    output = quantities_module._extract_quantities(circular, parser, line_output=line_output)

    assert output.meta == [quantity_call]


def test_extract_quantities_includes_line_metadata_from_current_run(minibench1):
    """A quantity run records line calls when it performs annotation itself."""
    circular = minibench1[0]
    line_call = Meta(
        completed_at=COMPLETED_AT,
        stage="lines",
        success=True,
        elapsed_seconds=0.1,
        response_id=None,
        url="https://example.invalid",
        settings=RequestSettings(api="responses", model="test", parameters={}),
        usage=None,
        version="test",
        version_parser="test",
    )
    quantity_call = line_call.model_copy(update={"stage": "quantities"})
    parser = Mock(spec=Parser)

    def annotate(circular, *, on_call):
        on_call(line_call)
        return [
            AnnotatedLine(id=index, value=value, kind="other") for index, value in enumerate(circular.body.splitlines())
        ]

    def extract(circular, *, segments, on_call):
        on_call(quantity_call)
        return []

    parser._annotate_lines.side_effect = annotate
    parser._extract_quantities.side_effect = extract

    output = quantities_module._extract_quantities(circular, parser)

    assert output.meta == [line_call, quantity_call]


@pytest.mark.parametrize(
    "error",
    [
        APIError("Request failed", request=httpx.Request("POST", "https://example.invalid"), body=None),
        ModelOutputError("Invalid quantities"),
    ],
    ids=["api-error", "model-output-error"],
)
def test_extract_quantities_preserves_metadata_on_expected_failure(minibench1, error):
    """Failed extraction keeps its segments and every quantity call summary."""
    circular = minibench1[0].model_copy(update={"body": "z = 0.1."})
    summaries = [
        Meta(
            completed_at=COMPLETED_AT,
            stage="quantities",
            success=False,
            elapsed_seconds=0.1,
            response_id=f"attempt-{attempt}",
            url="https://example.invalid",
            settings=RequestSettings(api="responses", model="test", parameters={}),
            usage=None,
            error=ErrorInfo(phase="request", type=type(error).__name__, message=str(error)),
            version="test",
            version_parser="test",
        )
        for attempt in range(2)
    ]

    def extract(circular, *, segments, on_call):
        for summary in summaries:
            on_call(summary)
        raise error

    parser = Mock(spec=Parser)
    parser._extract_quantities.side_effect = extract

    output = quantities_module._extract_quantities(circular, parser, line_output=saved_lines(circular))

    assert output.data.circularId == circular.circularId
    assert output.data.segments is not None
    assert output.data.quantities is None
    assert output.meta == summaries
    assert output.success is False


@pytest.mark.parametrize("error", [AttributeError("Programming error"), ValueError("Invalid configuration")])
def test_extract_quantities_propagates_unexpected_errors(minibench1, error):
    """Unexpected extraction errors propagate instead of becoming failed outputs."""
    circular = minibench1[0].model_copy(update={"body": "z = 0.1."})
    parser = Mock(spec=Parser)
    parser._extract_quantities.side_effect = error

    with pytest.raises(type(error)) as raised:
        quantities_module._extract_quantities(circular, parser, line_output=saved_lines(circular))

    assert raised.value is error


def test_empty_quantities_count_as_success():
    """An empty extraction represents a completed operation."""
    output = quantities_module.QuantitiesOutput(
        data=quantities_module.QuantitiesData(
            circularId=1,
            segments=[],
            quantities=[],
        )
    )

    assert output.success is True


def test_missing_quantities_count_as_failure():
    """Null quantities represent an operation that did not complete."""
    output = quantities_module.QuantitiesOutput(
        data=quantities_module.QuantitiesData(
            circularId=1,
            segments=[],
            quantities=None,
        )
    )

    assert output.success is False


def test_extract_claims_computes_missing_quantities(minibench1):
    """Without saved quantities, claims extraction runs the earlier stages."""
    circular = minibench1[0].model_copy(update={"body": "z = 0.1."})
    saved = saved_quantities(circular)
    parser = Mock(spec=Parser)
    parser._annotate_lines.return_value = saved_lines(circular).data.lines
    parser._extract_quantities.return_value = saved.data.quantities
    parser._extract_claims.return_value = []

    output = claims_module._extract_claims(circular, parser)

    parser._annotate_lines.assert_called_once()
    parser._extract_quantities.assert_called_once()
    parser._extract_claims.assert_called_once_with(
        circular,
        segments=output.data.segments,
        quantities=saved.data.quantities,
        on_call=ANY,
    )
    assert output.data.circularId == circular.circularId
    assert output.data.segments == saved.data.segments
    assert output.data.quantities == saved.data.quantities
    assert output.data.claims == []
    assert output.success is True


def test_extract_claims_reuses_successful_quantity_output(minibench1):
    """Saved quantities avoid annotation and quantity extraction calls."""
    circular = minibench1[0].model_copy(update={"body": "z = 0.1."})
    saved = saved_quantities(circular)
    parser = Mock(spec=Parser)
    parser._extract_claims.return_value = []

    output = claims_module._extract_claims(circular, parser, quantity_output=saved)

    parser._annotate_lines.assert_not_called()
    parser._extract_quantities.assert_not_called()
    parser._extract_claims.assert_called_once_with(
        circular,
        segments=saved.data.segments,
        quantities=saved.data.quantities,
        on_call=ANY,
    )
    assert output.data.segments == saved.data.segments
    assert output.data.quantities == saved.data.quantities
    assert output.data.claims == []
    assert output.success is True


@pytest.mark.parametrize("supplied", [True, False], ids=["supplied", "computed"])
@pytest.mark.parametrize("failed_stage", ["lines", "quantities"])
def test_extract_claims_propagates_upstream_failure(minibench1, supplied, failed_stage):
    """Upstream failures skip claims and retain completed data and new calls."""
    circular = minibench1[0].model_copy(update={"body": "z = 0.1."})
    saved = saved_quantities(circular)
    error = ModelOutputError("Invalid upstream output")
    summaries = [
        Meta(
            completed_at=COMPLETED_AT,
            stage=stage,
            success=stage != failed_stage,
            elapsed_seconds=0.1,
            response_id=stage,
            url="https://example.invalid",
            settings=RequestSettings(api="responses", model="test", parameters={}),
            usage=None,
            error=(
                ErrorInfo(phase="processing", type=type(error).__name__, message=str(error))
                if stage == failed_stage
                else None
            ),
            version="test",
            version_parser="test",
        )
        for stage in (["lines"] if failed_stage == "lines" else ["lines", "quantities"])
    ]
    segments = saved.data.segments if failed_stage == "quantities" else None
    failed_output = quantities_module.QuantitiesOutput(
        meta=summaries,
        data=quantities_module.QuantitiesData(circularId=circular.circularId, segments=segments),
    )

    def annotate(circular, *, on_call):
        on_call(summaries[0])
        if failed_stage == "lines":
            raise error
        return saved_lines(circular).data.lines

    def extract(circular, *, segments, on_call):
        on_call(summaries[1])
        raise error

    parser = Mock(spec=Parser)
    parser._annotate_lines.side_effect = annotate
    parser._extract_quantities.side_effect = extract

    output = claims_module._extract_claims(
        circular,
        parser,
        quantity_output=failed_output if supplied else None,
    )

    parser._extract_claims.assert_not_called()
    if supplied:
        parser._annotate_lines.assert_not_called()
        parser._extract_quantities.assert_not_called()
    else:
        parser._annotate_lines.assert_called_once()
        if failed_stage == "lines":
            parser._extract_quantities.assert_not_called()
        else:
            parser._extract_quantities.assert_called_once()
    assert output.data.circularId == circular.circularId
    assert output.data.segments == segments
    assert output.data.quantities is None
    assert output.data.claims is None
    assert output.meta == ([] if supplied else summaries)
    assert output.success is False


def test_extract_claims_excludes_saved_quantity_metadata(minibench1):
    """A claims run records its calls without copying earlier calls."""
    circular = minibench1[0].model_copy(update={"body": "z = 0.1."})
    earlier_call = Meta(
        completed_at=COMPLETED_AT,
        stage="quantities",
        success=True,
        elapsed_seconds=0.1,
        response_id=None,
        url="https://example.invalid",
        settings=RequestSettings(api="responses", model="test", parameters={}),
        usage=None,
        version="test",
        version_parser="test",
    )
    claim_call = earlier_call.model_copy(update={"stage": "claims"})
    saved = saved_quantities(circular)
    saved.meta = [earlier_call]

    def extract(circular, *, segments, quantities, on_call):
        on_call(claim_call)
        return []

    parser = Mock(spec=Parser)
    parser._extract_claims.side_effect = extract

    output = claims_module._extract_claims(circular, parser, quantity_output=saved)

    assert output.meta == [claim_call]


def test_extract_claims_includes_upstream_metadata_from_current_run(minibench1):
    """A full claims run retains call summaries from all three stages in order."""
    circular = minibench1[0].model_copy(update={"body": "z = 0.1."})
    line_call = Meta(
        completed_at=COMPLETED_AT,
        stage="lines",
        success=True,
        elapsed_seconds=0.1,
        response_id=None,
        url="https://example.invalid",
        settings=RequestSettings(api="responses", model="test", parameters={}),
        usage=None,
        version="test",
        version_parser="test",
    )
    quantity_call = line_call.model_copy(update={"stage": "quantities"})
    claim_call = line_call.model_copy(update={"stage": "claims"})

    def annotate(circular, *, on_call):
        on_call(line_call)
        return saved_lines(circular).data.lines

    def extract_quantities(circular, *, segments, on_call):
        on_call(quantity_call)
        return [redshift(0)]

    def extract_claims(circular, *, segments, quantities, on_call):
        on_call(claim_call)
        return []

    parser = Mock(spec=Parser)
    parser._annotate_lines.side_effect = annotate
    parser._extract_quantities.side_effect = extract_quantities
    parser._extract_claims.side_effect = extract_claims

    output = claims_module._extract_claims(circular, parser)

    assert output.meta == [line_call, quantity_call, claim_call]


@pytest.mark.parametrize(
    "error",
    [
        APIError("Request failed", request=httpx.Request("POST", "https://example.invalid"), body=None),
        ModelOutputError("Invalid claims"),
    ],
    ids=["api-error", "model-output-error"],
)
def test_extract_claims_preserves_metadata_on_expected_failure(minibench1, error, caplog):
    """Failed claims retain upstream data and every claims attempt summary."""
    circular = minibench1[0].model_copy(update={"body": "z = 0.1."})
    saved = saved_quantities(circular)
    summaries = [
        Meta(
            completed_at=COMPLETED_AT,
            stage="claims",
            success=False,
            elapsed_seconds=0.1,
            response_id=f"attempt-{attempt}",
            url="https://example.invalid",
            settings=RequestSettings(api="responses", model="test", parameters={}),
            usage=None,
            error=ErrorInfo(
                phase="request" if isinstance(error, APIError) else "processing",
                type=type(error).__name__,
                message=str(error),
            ),
            version="test",
            version_parser="test",
        )
        for attempt in range(2)
    ]

    def extract(circular, *, segments, quantities, on_call):
        for summary in summaries:
            on_call(summary)
        raise error

    parser = Mock(spec=Parser)
    parser._extract_claims.side_effect = extract

    output = claims_module._extract_claims(circular, parser, quantity_output=saved)

    assert output.data.circularId == circular.circularId
    assert output.data.segments == saved.data.segments
    assert output.data.quantities == saved.data.quantities
    assert output.data.claims is None
    assert output.meta == summaries
    assert output.success is False
    assert f"Failed circular {circular.circularId} [claims]: {error}" in caplog.text


@pytest.mark.parametrize("error", [AttributeError("Programming error"), ValueError("Invalid configuration")])
def test_extract_claims_propagates_unexpected_errors(minibench1, error):
    """Unexpected extraction errors propagate instead of becoming failed outputs."""
    circular = minibench1[0].model_copy(update={"body": "z = 0.1."})
    parser = Mock(spec=Parser)
    parser._extract_claims.side_effect = error

    with pytest.raises(type(error)) as raised:
        claims_module._extract_claims(circular, parser, quantity_output=saved_quantities(circular))

    assert raised.value is error


def test_extract_claims_preserves_quantity_associations_as_indices(minibench1):
    """Indexing preserves shared and repeated associations and unassigned data."""
    circular = minibench1[0].model_copy(update={"body": "Redshifts: 0.1, 0.2, 0.3."})
    saved = saved_quantities(circular)
    quantities = [redshift(0, text) for text in ("0.1", "0.2", "0.3")]
    saved.data.quantities = quantities
    extracted = [
        claims.Claim[reported.Quantity](
            subject=claims.Subject(id="burst", aliases=["Example"]),
            propositions=[claims.Proposition(statement=claims.Classification(name=claims.SciClass.GRB))],
            quantities=[quantities[1], quantities[0], quantities[1]],
        ),
        claims.Claim[reported.Quantity](
            subject=claims.Subject(id="host"),
            propositions=[],
            quantities=[quantities[0]],
        ),
    ]
    parser = Mock(spec=Parser)
    parser._extract_claims.return_value = extracted

    output = claims_module._extract_claims(circular, parser, quantity_output=saved)

    assert [claim.quantities for claim in output.data.claims] == [(1, 0, 1), (0,)]
    assert [claim.subject for claim in output.data.claims] == [claim.subject for claim in extracted]
    assert [claim.propositions for claim in output.data.claims] == [claim.propositions for claim in extracted]
    assert output.data.quantities == quantities
    assert output.success is True


def test_empty_claims_count_as_success():
    """Empty completed stages represent a successful extraction."""
    output = claims_module.ClaimsOutput(
        data=claims_module.ClaimsData(
            circularId=1,
            segments=[],
            quantities=[],
            claims=[],
        )
    )

    assert output.success is True


@pytest.mark.parametrize("missing_stage", ["segments", "quantities", "claims"])
def test_missing_claim_stages_count_as_failure(missing_stage):
    """Each stage must be present for claims extraction to count as complete."""
    data = {"circularId": 1, "segments": [], "quantities": [], "claims": []}
    data[missing_stage] = None
    output = claims_module.ClaimsOutput(data=claims_module.ClaimsData(**data))

    assert output.success is False


def test_lines_with_manifest_selects_in_manifest_order(tmp_path, config_path, minimanifest, monkeypatch):
    """Dry output contains only manifest circulars in manifest order."""
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    manifest = tmp_path / "manifest.jsonl"
    chosen = [minimanifest[2], minimanifest[0]]
    manifest.write_text("".join(record.model_dump_json() + "\n" for record in chosen))
    output = tmp_path / "output.jsonl"

    result = CliRunner().invoke(
        main,
        [
            "lines",
            "--dry",
            "--config",
            str(config_path),
            "--manifest",
            str(manifest),
            "--output",
            str(output),
            str(FIXTURES / "minibench1.jsonl"),
            str(FIXTURES / "minibench2.jsonl"),
        ],
    )

    assert result.exit_code == 0, result.output
    rows = [json.loads(line) for line in output.read_text().splitlines()]
    assert [row["data"]["circularId"] for row in rows] == [record.circularId for record in chosen]
    assert all(row["meta"] == [] and row["data"]["lines"] is None for row in rows)


def test_lines_without_manifest_uses_source_order(tmp_path, config_path, minibench1, minibench2, monkeypatch):
    """Dry stdout contains all source circulars in source order."""
    monkeypatch.delenv("LLM_API_KEY", raising=False)

    result = CliRunner().invoke(
        main,
        [
            "lines",
            "--dry",
            "--config",
            str(config_path),
            str(FIXTURES / "minibench2.jsonl"),
            str(FIXTURES / "minibench1.jsonl"),
        ],
    )

    assert result.exit_code == 0, result.output
    rows = [json.loads(line) for line in result.stdout.splitlines()]
    assert [row["data"]["circularId"] for row in rows] == [circular.circularId for circular in minibench2 + minibench1]
    assert all(row["meta"] == [] and row["data"]["lines"] is None for row in rows)


def test_lines_without_stage_configuration_does_not_start_jobs(tmp_path, monkeypatch):
    """A missing lines stage fails before any circular callback runs."""
    config = tmp_path / "config.json"
    config.write_text(brun.Configuration(api_urls={}).model_dump_json())
    output = tmp_path / "output.jsonl"
    callback = Mock(side_effect=AssertionError("A circular was processed"))
    monkeypatch.setattr(lines_module, "_dry_lines", callback)

    result = CliRunner().invoke(
        main,
        [
            "lines",
            "--dry",
            "--config",
            str(config),
            "--output",
            str(output),
            str(FIXTURES / "minibench1.jsonl"),
        ],
    )

    assert result.exit_code != 0
    assert "Line annotation is not configured" in result.output
    callback.assert_not_called()
    assert not output.exists()


def test_quantities_without_manifest_uses_source_order(config_path, minibench1, minibench2, monkeypatch):
    """Dry quantity output contains all source circulars in source order."""
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.setattr(quantities_module, "sleep_exp", lambda: None)

    result = CliRunner().invoke(
        main,
        [
            "quantities",
            "--dry",
            "--config",
            str(config_path),
            str(FIXTURES / "minibench2.jsonl"),
            str(FIXTURES / "minibench1.jsonl"),
        ],
    )

    assert result.exit_code == 0, result.output
    rows = [json.loads(row) for row in result.stdout.splitlines()]
    assert [row["data"]["circularId"] for row in rows] == [circular.circularId for circular in minibench2 + minibench1]
    assert all(row["meta"] == [] and row["data"]["quantities"] is None for row in rows)


def test_quantities_without_stage_configuration_does_not_start_jobs(tmp_path, config_path, monkeypatch):
    """A missing quantities stage fails before any circular callback runs."""
    config = tmp_path / "config.json"
    settings = json.loads(config_path.read_text())
    settings["quantities"] = None
    config.write_text(json.dumps(settings))
    output = tmp_path / "output.jsonl"
    callback = Mock(side_effect=AssertionError("A circular was processed"))
    monkeypatch.setattr(quantities_module, "_dry_quantities", callback)

    result = CliRunner().invoke(
        main,
        [
            "quantities",
            "--dry",
            "--config",
            str(config),
            "--output",
            str(output),
            str(FIXTURES / "minibench1.jsonl"),
        ],
    )

    assert result.exit_code != 0
    assert "Quantity extraction is not configured" in result.output
    callback.assert_not_called()
    assert not output.exists()


@pytest.mark.parametrize("command", ["lines", "quantities", "claims"])
def test_missing_api_key_is_a_cli_error(command, tmp_path, config_path, monkeypatch):
    """A paid run reports missing credentials before creating an output file."""
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    output = tmp_path / "output.jsonl"

    result = CliRunner().invoke(
        main,
        [
            command,
            "--config",
            str(config_path),
            "--output",
            str(output),
            str(FIXTURES / "minibench1.jsonl"),
        ],
    )

    assert result.exit_code != 0
    assert "No API key provided" in result.output
    assert "LLM_API_KEY" in result.output
    assert not output.exists()


def test_quantities_reuses_available_lines_and_annotates_missing_ones(
    tmp_path,
    config_path,
    minibench1,
    monkeypatch,
):
    """The CLI passes saved lines by ID and leaves gaps for fresh annotation."""
    chosen = [minibench1[1], minibench1[0]]
    manifest = tmp_path / "manifest.jsonl"
    manifest.write_text("".join(json.dumps({"circularId": c.circularId, "is_curated": False}) + "\n" for c in chosen))
    lines_path = tmp_path / "lines.jsonl"
    lines_path.write_text(saved_lines(chosen[0]).model_dump_json() + "\n")
    calls = []

    def extract(circular, parser, *, line_output):
        calls.append((circular.circularId, line_output))
        return quantities_module.QuantitiesOutput(
            data=quantities_module.QuantitiesData(
                circularId=circular.circularId,
                segments=[],
                quantities=[],
            )
        )

    monkeypatch.setattr(quantities_module, "_extract_quantities", extract)
    result = CliRunner().invoke(
        main,
        [
            "quantities",
            "--config",
            str(config_path),
            "--manifest",
            str(manifest),
            "--lines-cache",
            str(lines_path),
            "--batch-size",
            "1",
            str(FIXTURES / "minibench1.jsonl"),
        ],
    )

    assert result.exit_code == 0, result.output
    assert [json.loads(row)["data"]["circularId"] for row in result.stdout.splitlines()] == [
        c.circularId for c in chosen
    ]
    assert calls[0][0] == chosen[0].circularId
    assert calls[0][1].data == saved_lines(chosen[0]).data
    assert calls[1] == (chosen[1].circularId, None)


def test_quantities_accepts_complete_saved_lines_without_line_configuration(
    tmp_path,
    config_path,
    minibench1,
    monkeypatch,
):
    """Complete saved coverage makes the line stage optional."""
    config = tmp_path / "config.json"
    settings = json.loads(config_path.read_text())
    settings["lines"] = None
    config.write_text(json.dumps(settings))
    lines_path = tmp_path / "lines.jsonl"
    lines_path.write_text("".join(saved_lines(c).model_dump_json() + "\n" for c in minibench1))
    callback = Mock(
        side_effect=lambda c, parser, *, line_output: quantities_module.QuantitiesOutput(
            data=quantities_module.QuantitiesData(circularId=c.circularId, segments=[], quantities=[]),
        )
    )
    monkeypatch.setattr(quantities_module, "_extract_quantities", callback)

    result = CliRunner().invoke(
        main,
        [
            "quantities",
            "--config",
            str(config),
            "--lines-cache",
            str(lines_path),
            str(FIXTURES / "minibench1.jsonl"),
        ],
    )

    assert result.exit_code == 0, result.output
    assert callback.call_count == len(minibench1)


def test_quantities_requires_line_configuration_for_missing_saved_lines(
    tmp_path,
    config_path,
    minibench1,
    monkeypatch,
):
    """Missing saved lines fail before starting jobs if annotation is unavailable."""
    config = tmp_path / "config.json"
    settings = json.loads(config_path.read_text())
    settings["lines"] = None
    config.write_text(json.dumps(settings))
    lines_path = tmp_path / "lines.jsonl"
    lines_path.write_text(saved_lines(minibench1[0]).model_dump_json() + "\n")
    callback = Mock(side_effect=AssertionError("A circular was processed"))
    monkeypatch.setattr(quantities_module, "_dry_quantities", callback)

    result = CliRunner().invoke(
        main,
        [
            "quantities",
            "--dry",
            "--config",
            str(config),
            "--lines-cache",
            str(lines_path),
            str(FIXTURES / "minibench1.jsonl"),
        ],
    )

    assert result.exit_code != 0
    assert "Line annotation is not configured" in result.output
    callback.assert_not_called()


def test_quantities_uses_last_line_annotation(tmp_path, config_path, minibench1, monkeypatch):
    """The last cached annotation for an ID replaces earlier results."""
    circular = minibench1[0]
    source = tmp_path / "circulars.jsonl"
    source.write_text(circular.model_dump_json() + "\n")
    lines_path = tmp_path / "lines.jsonl"
    failed = lines_module.LinesOutput(data=lines_module.LinesData(circularId=circular.circularId))
    latest = saved_lines(circular)
    lines_path.write_text(failed.model_dump_json() + "\n" + latest.model_dump_json() + "\n")
    used = []

    def extract(circular, parser, *, line_output):
        used.append(line_output)
        return quantities_module.QuantitiesOutput(
            data=quantities_module.QuantitiesData(
                circularId=circular.circularId,
                segments=[],
                quantities=[],
            )
        )

    monkeypatch.setattr(quantities_module, "_extract_quantities", extract)
    result = CliRunner().invoke(
        main,
        [
            "quantities",
            "--config",
            str(config_path),
            "--lines-cache",
            str(lines_path),
            str(source),
        ],
    )

    assert result.exit_code == 0, result.output
    assert len(used) == 1
    assert used[0].data == latest.data


def test_quantities_use_same_line_annotation_for_duplicated_circular_input(
    tmp_path,
    config_path,
    minibench1,
    monkeypatch,
):
    """Repeated manifest entries reuse the same cached annotation."""
    circular = minibench1[0]
    source = tmp_path / "circulars.jsonl"
    source.write_text(circular.model_dump_json() + "\n")
    manifest = tmp_path / "manifest.jsonl"
    record = json.dumps({"circularId": circular.circularId, "is_curated": False}) + "\n"
    manifest.write_text(record * 2)
    lines_path = tmp_path / "lines.jsonl"
    lines_path.write_text(saved_lines(circular).model_dump_json() + "\n")
    used = []

    def extract(circular, parser, *, line_output):
        used.append(line_output)
        return quantities_module.QuantitiesOutput(
            data=quantities_module.QuantitiesData(
                circularId=circular.circularId,
                segments=[],
                quantities=[],
            )
        )

    monkeypatch.setattr(quantities_module, "_extract_quantities", extract)
    result = CliRunner().invoke(
        main,
        [
            "quantities",
            "--config",
            str(config_path),
            "--manifest",
            str(manifest),
            "--lines-cache",
            str(lines_path),
            "--batch-size",
            "1",
            str(source),
        ],
    )

    assert result.exit_code == 0, result.output
    assert len(result.stdout.splitlines()) == 2
    assert len(used) == 2
    assert used[0] is used[1]


def test_quantities_does_not_overwrite_saved_lines(tmp_path, config_path, minibench1):
    """An output path cannot replace the line results used as input."""
    lines_path = tmp_path / "lines.jsonl"
    original = saved_lines(minibench1[0]).model_dump_json() + "\n"
    lines_path.write_text(original)

    result = CliRunner().invoke(
        main,
        [
            "quantities",
            "--dry",
            "--config",
            str(config_path),
            "--lines-cache",
            str(lines_path),
            "--output",
            str(lines_path),
            str(FIXTURES / "minibench1.jsonl"),
        ],
    )

    assert result.exit_code != 0
    assert "--output must differ from input files" in result.output
    assert lines_path.read_text() == original


def test_claims_without_manifest_uses_source_order(config_path, minibench1, minibench2, monkeypatch):
    """Dry claims output contains all source circulars in source order."""
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.setattr(claims_module, "sleep_exp", lambda: None)

    result = CliRunner().invoke(
        main,
        [
            "claims",
            "--dry",
            "--config",
            str(config_path),
            str(FIXTURES / "minibench2.jsonl"),
            str(FIXTURES / "minibench1.jsonl"),
        ],
    )

    assert result.exit_code == 0, result.output
    rows = [json.loads(row) for row in result.stdout.splitlines()]
    assert [row["data"]["circularId"] for row in rows] == [circular.circularId for circular in minibench2 + minibench1]
    assert all(row["meta"] == [] for row in rows)
    assert all(row["data"][stage] is None for row in rows for stage in ("segments", "quantities", "claims"))


def test_claims_without_stage_configuration_does_not_start_jobs(tmp_path, config_path, monkeypatch):
    """A missing claims stage fails before any circular callback runs."""
    config = tmp_path / "config.json"
    settings = json.loads(config_path.read_text())
    settings["claims"] = None
    config.write_text(json.dumps(settings))
    output = tmp_path / "output.jsonl"
    callback = Mock(side_effect=AssertionError("A circular was processed"))
    monkeypatch.setattr(claims_module, "_dry_claims", callback)

    result = CliRunner().invoke(
        main,
        [
            "claims",
            "--dry",
            "--config",
            str(config),
            "--output",
            str(output),
            str(FIXTURES / "minibench1.jsonl"),
        ],
    )

    assert result.exit_code != 0
    assert "Claims extraction is not configured" in result.output
    callback.assert_not_called()
    assert not output.exists()


def test_claims_reuses_available_quantities_and_extracts_missing_ones(
    tmp_path,
    config_path,
    minibench1,
    monkeypatch,
):
    """The CLI passes saved quantities by ID and leaves gaps for fresh extraction."""
    chosen = [minibench1[1], minibench1[0]]
    manifest = tmp_path / "manifest.jsonl"
    manifest.write_text("".join(json.dumps({"circularId": c.circularId, "is_curated": False}) + "\n" for c in chosen))
    quantities_path = tmp_path / "quantities.jsonl"
    quantities_path.write_text(saved_quantities(chosen[0]).model_dump_json() + "\n")
    calls = []

    def extract(circular, parser, *, quantity_output):
        calls.append((circular.circularId, quantity_output))
        return claims_module.ClaimsOutput(
            data=claims_module.ClaimsData(
                circularId=circular.circularId,
                segments=[],
                quantities=[],
                claims=[],
            )
        )

    monkeypatch.setattr(claims_module, "_extract_claims", extract)
    result = CliRunner().invoke(
        main,
        [
            "claims",
            "--config",
            str(config_path),
            "--manifest",
            str(manifest),
            "--quantities-cache",
            str(quantities_path),
            "--batch-size",
            "1",
            str(FIXTURES / "minibench1.jsonl"),
        ],
    )

    assert result.exit_code == 0, result.output
    assert [json.loads(row)["data"]["circularId"] for row in result.stdout.splitlines()] == [
        c.circularId for c in chosen
    ]
    assert calls[0][0] == chosen[0].circularId
    assert calls[0][1].data == saved_quantities(chosen[0]).data
    assert calls[1] == (chosen[1].circularId, None)


def test_claims_uses_last_quantity_output(tmp_path, config_path, minibench1, monkeypatch):
    """The last cached quantity output for an ID replaces earlier results."""
    circular = minibench1[0]
    source = tmp_path / "circulars.jsonl"
    source.write_text(circular.model_dump_json() + "\n")
    quantities_path = tmp_path / "quantities.jsonl"
    failed = quantities_module.QuantitiesOutput(data=quantities_module.QuantitiesData(circularId=circular.circularId))
    latest = saved_quantities(circular)
    quantities_path.write_text(failed.model_dump_json() + "\n" + latest.model_dump_json() + "\n")
    used = []

    def extract(circular, parser, *, quantity_output):
        used.append(quantity_output)
        return claims_module.ClaimsOutput(
            data=claims_module.ClaimsData(
                circularId=circular.circularId,
                segments=[],
                quantities=[],
                claims=[],
            )
        )

    monkeypatch.setattr(claims_module, "_extract_claims", extract)
    result = CliRunner().invoke(
        main,
        [
            "claims",
            "--config",
            str(config_path),
            "--quantities-cache",
            str(quantities_path),
            str(source),
        ],
    )

    assert result.exit_code == 0, result.output
    assert len(used) == 1
    assert used[0].data == latest.data


def test_claims_use_same_quantity_output_for_duplicated_circular_input(
    tmp_path,
    config_path,
    minibench1,
    monkeypatch,
):
    """Repeated manifest entries reuse the same cached quantity output."""
    circular = minibench1[0]
    source = tmp_path / "circulars.jsonl"
    source.write_text(circular.model_dump_json() + "\n")
    manifest = tmp_path / "manifest.jsonl"
    record = json.dumps({"circularId": circular.circularId, "is_curated": False}) + "\n"
    manifest.write_text(record * 2)
    quantities_path = tmp_path / "quantities.jsonl"
    quantities_path.write_text(saved_quantities(circular).model_dump_json() + "\n")
    used = []

    def extract(circular, parser, *, quantity_output):
        used.append(quantity_output)
        return claims_module.ClaimsOutput(
            data=claims_module.ClaimsData(
                circularId=circular.circularId,
                segments=[],
                quantities=[],
                claims=[],
            )
        )

    monkeypatch.setattr(claims_module, "_extract_claims", extract)
    result = CliRunner().invoke(
        main,
        [
            "claims",
            "--config",
            str(config_path),
            "--manifest",
            str(manifest),
            "--quantities-cache",
            str(quantities_path),
            "--batch-size",
            "1",
            str(source),
        ],
    )

    assert result.exit_code == 0, result.output
    assert len(result.stdout.splitlines()) == 2
    assert len(used) == 2
    assert used[0] is used[1]


def test_claims_does_not_overwrite_saved_quantities(tmp_path, config_path, minibench1):
    """An output path cannot replace the quantity results used as input."""
    quantities_path = tmp_path / "quantities.jsonl"
    original = saved_quantities(minibench1[0]).model_dump_json() + "\n"
    quantities_path.write_text(original)

    result = CliRunner().invoke(
        main,
        [
            "claims",
            "--dry",
            "--config",
            str(config_path),
            "--quantities-cache",
            str(quantities_path),
            "--output",
            str(quantities_path),
            str(FIXTURES / "minibench1.jsonl"),
        ],
    )

    assert result.exit_code != 0
    assert "--output must differ from input files" in result.output
    assert quantities_path.read_text() == original


def test_claims_accepts_complete_saved_quantities_without_upstream_configuration(
    tmp_path,
    config_path,
    minibench1,
    monkeypatch,
):
    """Complete selected coverage makes both upstream stages optional."""
    circular = minibench1[0]
    config = tmp_path / "config.json"
    settings = json.loads(config_path.read_text())
    settings["lines"] = None
    settings["quantities"] = None
    config.write_text(json.dumps(settings))
    manifest = tmp_path / "manifest.jsonl"
    manifest.write_text(json.dumps({"circularId": circular.circularId, "is_curated": False}) + "\n")
    quantities_path = tmp_path / "quantities.jsonl"
    quantities_path.write_text(saved_quantities(circular).model_dump_json() + "\n")
    callback = Mock(
        side_effect=lambda c, parser, *, quantity_output: claims_module.ClaimsOutput(
            data=claims_module.ClaimsData(circularId=c.circularId, segments=[], quantities=[], claims=[]),
        )
    )
    monkeypatch.setattr(claims_module, "_extract_claims", callback)

    result = CliRunner().invoke(
        main,
        [
            "claims",
            "--config",
            str(config),
            "--manifest",
            str(manifest),
            "--quantities-cache",
            str(quantities_path),
            str(FIXTURES / "minibench1.jsonl"),
        ],
    )

    assert result.exit_code == 0, result.output
    callback.assert_called_once()
    assert callback.call_args.args[0].circularId == circular.circularId
    assert callback.call_args.kwargs["quantity_output"].data == saved_quantities(circular).data
    assert [json.loads(row)["data"]["circularId"] for row in result.stdout.splitlines()] == [circular.circularId]


@pytest.mark.parametrize(
    "stage, message",
    [
        ("lines", "Line annotation is not configured"),
        ("quantities", "Quantity extraction is not configured"),
    ],
)
def test_claims_requires_upstream_configuration_for_missing_saved_quantities(
    tmp_path,
    config_path,
    minibench1,
    monkeypatch,
    stage,
    message,
):
    """Missing cached quantities require both upstream stages before jobs start."""
    config = tmp_path / "config.json"
    settings = json.loads(config_path.read_text())
    settings[stage] = None
    config.write_text(json.dumps(settings))
    quantities_path = tmp_path / "quantities.jsonl"
    quantities_path.write_text(saved_quantities(minibench1[0]).model_dump_json() + "\n")
    output = tmp_path / "output.jsonl"
    callback = Mock(side_effect=AssertionError("A circular was processed"))
    monkeypatch.setattr(claims_module, "_dry_claims", callback)

    result = CliRunner().invoke(
        main,
        [
            "claims",
            "--dry",
            "--config",
            str(config),
            "--quantities-cache",
            str(quantities_path),
            "--output",
            str(output),
            str(FIXTURES / "minibench1.jsonl"),
        ],
    )

    missing = sorted(c.circularId for c in minibench1[1:])
    assert result.exit_code != 0
    assert f"{message} for circulars {missing}." in result.output
    callback.assert_not_called()
    assert not output.exists()


def test_claims_propagates_failed_cached_quantities_and_continues(
    tmp_path,
    config_path,
    minibench1,
    monkeypatch,
):
    """A cached failure is passed through, emitted, and reflected in exit status."""
    chosen = minibench1[:2]
    source = tmp_path / "circulars.jsonl"
    source.write_text("".join(c.model_dump_json() + "\n" for c in chosen))
    config = tmp_path / "config.json"
    settings = json.loads(config_path.read_text())
    settings["lines"] = None
    settings["quantities"] = None
    config.write_text(json.dumps(settings))
    failed = quantities_module.QuantitiesOutput(
        data=quantities_module.QuantitiesData(
            circularId=chosen[0].circularId,
        )
    )
    saved = saved_quantities(chosen[1])
    quantities_path = tmp_path / "quantities.jsonl"
    quantities_path.write_text(failed.model_dump_json() + "\n" + saved.model_dump_json() + "\n")
    used = []

    def extract(circular, parser, *, quantity_output):
        used.append(quantity_output)
        return claims_module.ClaimsOutput(
            data=claims_module.ClaimsData(
                circularId=circular.circularId,
                segments=quantity_output.data.segments,
                quantities=quantity_output.data.quantities,
                claims=[] if quantity_output.success else None,
            )
        )

    monkeypatch.setattr(claims_module, "_extract_claims", extract)
    result = CliRunner().invoke(
        main,
        [
            "claims",
            "--config",
            str(config),
            "--quantities-cache",
            str(quantities_path),
            "--batch-size",
            "1",
            str(source),
        ],
    )

    assert result.exit_code == 1, result.output
    assert [entry.data for entry in used] == [failed.data, saved.data]
    rows = [json.loads(row) for row in result.stdout.splitlines()]
    assert [row["data"]["circularId"] for row in rows] == [c.circularId for c in chosen]
    assert rows[0]["data"]["claims"] is None
    assert rows[1]["data"]["claims"] == []


@pytest.mark.parametrize("command", ["quantities", "claims"])
def test_dry_emits_same_cache_data_as_live(command, tmp_path, config_path, minibench1, monkeypatch):
    """Dry output retains the same upstream data as a normal run."""
    circular = minibench1[0]
    source = tmp_path / "circulars.jsonl"
    source.write_text(circular.model_dump_json() + "\n")
    cache = tmp_path / "cache.jsonl"
    if command == "quantities":
        module = quantities_module
        saved = saved_lines(circular)
        flag = "--lines-cache"
        fields = ("segments",)
    else:
        module = claims_module
        saved = saved_quantities(circular)
        flag = "--quantities-cache"
        fields = ("segments", "quantities")
    cache.write_text(saved.model_dump_json() + "\n")
    args = ["--config", str(config_path), flag, str(cache), str(source)]

    parser = Mock(spec=Parser)
    parser._extract_quantities.return_value = []
    parser._extract_claims.return_value = []
    monkeypatch.setattr(cli_module, "Parser", Mock(return_value=parser))
    runner = CliRunner()
    live = runner.invoke(main, [command, *args])
    assert live.exit_code == 0, live.output

    constructor = Mock(side_effect=AssertionError("Dry run constructed a parser"))
    monkeypatch.setattr(cli_module, "Parser", constructor)
    monkeypatch.setattr(module, "sleep_exp", lambda: None)
    monkeypatch.delenv("LLM_API_KEY")
    dry = runner.invoke(main, [command, "--dry", *args])

    assert dry.exit_code == 0, dry.output
    constructor.assert_not_called()
    expected = json.loads(live.stdout)["data"]
    actual = json.loads(dry.stdout)
    for field in fields:
        assert actual["data"][field] is not None
        assert actual["data"][field] == expected[field]
    assert actual["data"][command] is None
    assert actual["meta"] == []


@pytest.mark.parametrize("failure", ["failed lines", "stale lines", "failed quantities"])
def test_dry_reports_invalid_cached_input(failure, tmp_path, config_path, minibench1, monkeypatch):
    """A cached failure is counted and any completed data is retained."""
    circular = minibench1[0]
    source = tmp_path / "circulars.jsonl"
    source.write_text(circular.model_dump_json() + "\n")
    cache = tmp_path / "cache.jsonl"
    if failure == "failed quantities":
        command = "claims"
        flag = "--quantities-cache"
        saved = saved_quantities(circular)
        saved.data.quantities = None
        expected_segments = saved.model_dump(mode="json")["data"]["segments"]
    else:
        command = "quantities"
        flag = "--lines-cache"
        saved = saved_lines(circular)
        if failure == "failed lines":
            saved.data.lines = None
        else:
            saved.data.lines[0].value = "Stale annotation"
        expected_segments = None
    cache.write_text(saved.model_dump_json() + "\n")

    monkeypatch.delenv("LLM_API_KEY")
    result = CliRunner().invoke(main, [command, "--dry", "--config", str(config_path), flag, str(cache), str(source)])

    assert result.exit_code == 1, result.output
    row = json.loads(result.stdout)
    assert row["data"]["segments"] == expected_segments
    assert row["data"][command] is None
    assert row["meta"] == []


def test_emits_contiguous_prefix_before_next_completion(minibench1, minibench2, monkeypatch):
    """Later results wait for a gap, then emit before more work is collected."""
    circulars = (minibench1 + minibench2)[:3]
    emitted = []

    def completions(futures):
        futures = list(futures)
        yield futures[1]
        assert emitted == []
        yield futures[0]
        assert [output.id for output in emitted] == [c.circularId for c in circulars[:2]]
        yield futures[2]

    monkeypatch.setattr(brun, "as_completed", completions)
    brun.run_concurrent(
        circulars,
        lambda c: SampleOutput(id=c.circularId, succeeded=True),
        batch_size=2,
        emit=emitted.append,
    )
    assert [output.id for output in emitted] == [c.circularId for c in circulars]


def test_emitted_prefix_survives_exception(minibench1, minibench2, monkeypatch):
    """An unexpected failure does not discard already emitted results."""
    circulars = minibench1 + minibench2
    emitted = []
    monkeypatch.setattr(brun, "as_completed", lambda futures: iter(futures))

    def callback(circular):
        if circular is circulars[1]:
            raise RuntimeError("broken")
        return SampleOutput(id=circular.circularId, succeeded=True)

    with pytest.raises(RuntimeError, match="broken"):
        brun.run_concurrent(circulars, callback, batch_size=1, emit=emitted.append)
    assert [output.id for output in emitted] == [circulars[0].circularId]
