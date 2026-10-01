"""Shared extraction pipeline and repair boundaries."""

from dataclasses import replace
from datetime import datetime, UTC

import pytest

from gcn_circular_parser import circulars, llm
from gcn_circular_parser.segmenter import AnnotatedLine
from gcn_circular_tools import _pipeline


@pytest.fixture
def circular():
    return circulars.Circular(
        number=1,
        subject="Example",
        date=datetime(2026, 1, 1, tzinfo=UTC),
        submitter="Example",
        body="A measurement.",
    )


@pytest.fixture
def stages(monkeypatch):
    """Record synthetic stage calls and allow each attempt to fail separately."""
    monkeypatch.setenv("REPAIR_LLM_MODEL", "repair")
    outcomes = {"lines": [], "quantities": []}
    calls = []

    def invoke(stage, values, settings, on_call):
        settings = settings or llm.RequestSettings(stage, None, 123, "low", "low")
        calls.append((stage, values, settings))
        error = outcomes[stage].pop(0) if outcomes[stage] else None
        meta = llm.Meta(error is None, 1.0, str(len(calls)), "https://example.invalid", settings, None)
        if on_call is not None:
            on_call(meta)
        if error is not None:
            raise error

    def annotate(circular, *, settings=None, on_call=None):
        invoke("lines", circular, settings, on_call)
        return [AnnotatedLine(id=0, value=circular.body, kind="other")]

    def extract(circular, segments, *, settings=None, on_call=None):
        invoke("quantities", segments, settings, on_call)
        return []

    monkeypatch.setattr(circulars, "annotate_lines", annotate)
    monkeypatch.setattr(circulars, "extract_quantities", extract)
    return outcomes, calls


def collect(summaries):
    """Collect stage-tagged callbacks in order."""
    return lambda stage, meta: summaries.append((stage, meta))


@pytest.mark.parametrize("stage", ["lines", "quantities"])
def test_successful_stage_does_not_use_repair(circular, stages, stage):
    """Configuring a fallback does not add an attempt to a successful stage."""
    _, calls = stages
    if stage == "lines":
        _pipeline.annotate_lines(circular)
    else:
        lines = [AnnotatedLine(id=0, value=circular.body, kind="other")]
        _pipeline.extract_quantities(circular, lines=lines)
    assert len(calls) == 1
    assert calls[0][0] == stage


@pytest.mark.parametrize("stage", ["lines", "quantities"])
def test_failed_stage_uses_repair_model_once(circular, stages, stage):
    """A fallback preserves the failed call's settings and input."""
    outcomes, calls = stages
    outcomes[stage] = [RuntimeError("API failure")]
    summaries = []
    if stage == "lines":
        _pipeline.annotate_lines(circular, on_call=collect(summaries))
    else:
        lines = [AnnotatedLine(id=0, value=circular.body, kind="other")]
        _pipeline.extract_quantities(circular, lines=lines, on_call=collect(summaries))
    assert [meta.success for _, meta in summaries] == [False, True]
    assert [name for name, _ in summaries] == [stage, stage]
    assert len(calls) == 2
    assert calls[1][1] is calls[0][1]
    assert calls[1][2] == replace(calls[0][2], model="repair")


def test_pipeline_has_independent_retry_allowances(circular, stages):
    """Each stage can repair without repeating a previously completed stage."""
    outcomes, calls = stages
    outcomes["lines"] = [llm.ModelOutputError("Bad annotation")]
    outcomes["quantities"] = [llm.ModelOutputError("Bad quantity")]
    summaries = []
    segments, quantities = _pipeline.extract_quantities(circular, on_call=collect(summaries))
    assert [stage for stage, _, _ in calls] == ["lines", "lines", "quantities", "quantities"]
    assert calls[2][1] is calls[3][1] is segments
    assert quantities == []
    assert [meta.success for _, meta in summaries] == [False, True, False, True]


@pytest.mark.parametrize("stage", ["lines", "quantities"])
def test_failed_repair_stops_and_chains_original_error(circular, stages, stage):
    """Two failed attempts exhaust the stage's allowance."""
    outcomes, calls = stages
    first, second = RuntimeError("Primary failed"), RuntimeError("Repair failed")
    outcomes[stage] = [first, second]
    summaries = []
    with pytest.raises(RuntimeError) as caught:
        _pipeline.extract_quantities(circular, on_call=collect(summaries))
    assert caught.value is second
    assert caught.value.__cause__ is first
    assert sum(name == stage for name, _, _ in calls) == 2
    assert [meta.success for name, meta in summaries if name == stage] == [False, False]


@pytest.mark.parametrize("repair_model", [None, "", "   "])
def test_absent_repair_model_keeps_single_attempt(monkeypatch, circular, stages, repair_model):
    """Unconfigured tools propagate the first call failure."""
    if repair_model is None:
        monkeypatch.delenv("REPAIR_LLM_MODEL")
    else:
        monkeypatch.setenv("REPAIR_LLM_MODEL", repair_model)
    outcomes, calls = stages
    error = RuntimeError("Failed")
    outcomes["lines"] = [error]
    with pytest.raises(RuntimeError) as caught:
        _pipeline.annotate_lines(circular)
    assert caught.value is error
    assert len(calls) == 1


@pytest.mark.parametrize("success", [False, True])
def test_callback_failure_does_not_repair(monkeypatch, circular, stages, success):
    """A reporting failure must not cause another model invocation."""
    outcomes, calls = stages
    if not success:
        outcomes["lines"] = [RuntimeError("Call failed")]
    error = RuntimeError("Callback failed")

    def callback(stage, meta):
        raise error

    with pytest.raises(RuntimeError) as caught:
        _pipeline.annotate_lines(circular, on_call=callback)
    assert caught.value is error
    assert len(calls) == 1


def test_configuration_failure_does_not_repair(monkeypatch, circular, stages):
    """An error before a call summary does not consume a repair attempt."""
    calls = []
    error = ValueError("Missing configuration")

    def annotate(circular, **kwargs):
        calls.append(circular)
        raise error

    monkeypatch.setattr(circulars, "annotate_lines", annotate)
    with pytest.raises(ValueError) as caught:
        _pipeline.annotate_lines(circular)
    assert caught.value is error
    assert len(calls) == 1


@pytest.mark.parametrize("filtered_table", [False, True])
def test_no_model_input_needs_no_configuration(monkeypatch, circular, filtered_table):
    """Empty inputs and excluded tables do not resolve model settings."""
    monkeypatch.setenv("REPAIR_LLM_MODEL", "repair")
    for name in ("LLM_API_KEY", "LLM_BASE_URL", "LINES_LLM_MODEL", "QUANTITIES_LLM_MODEL"):
        monkeypatch.delenv(name, raising=False)
    summaries = []
    if filtered_table:
        lines = [AnnotatedLine(id=index, value="row", kind="table") for index in range(12)]
        segments, quantities = _pipeline.extract_quantities(circular, lines=lines, on_call=collect(summaries))
        assert len(segments) == 1
    else:
        empty = circular.model_copy(update={"body": ""})
        segments, quantities = _pipeline.extract_quantities(empty, on_call=collect(summaries))
        assert segments == []
    assert quantities == []
    assert summaries == []


def test_empty_saved_lines_skip_annotation(circular, stages):
    """An empty saved list is provided data rather than a request to annotate."""
    _, calls = stages
    _pipeline.extract_quantities(circular, lines=[])
    assert [stage for stage, _, _ in calls] == ["quantities"]
