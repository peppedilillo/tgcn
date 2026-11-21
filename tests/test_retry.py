"""Behavior of explicit retry composition."""

import traceback

from _llm_samples import COMPLETED_AT
import pytest

from gcn_circular_parser.config import RequestSettings
from gcn_circular_parser.llm import Meta
from gcn_circular_parser.llm import retry


@pytest.fixture
def settings():
    """Supply distinct caller-owned configurations for the two attempts."""
    return (
        {"model": "primary"},
        {"model": "fallback"},
    )


def summary(settings, success):
    return Meta(
        completed_at=COMPLETED_AT,
        stage="lines",
        success=success,
        elapsed_seconds=0.1,
        response_id=None,
        url="https://example.invalid",
        settings=RequestSettings(api="responses", model=settings["model"], parameters={}),
        usage=None,
        version="test",
        version_parser="test",
    )


def test_retry_preserves_arguments_and_replaces_settings(settings):
    """Only settings change between attempts; results and summaries pass through."""
    primary, fallback = settings
    value = object()
    client = object()
    calls = []
    summaries = []

    def operation(value, *, client, settings, on_call):
        calls.append((value, client, settings))
        success = len(calls) == 2
        on_call(summary(settings, success))
        if not success:
            raise ValueError("first attempt failed")
        return value

    result = retry(operation, retry_settings=[fallback])(
        value,
        client=client,
        settings=primary,
        on_call=summaries.append,
    )

    assert result is value
    assert calls == [(value, client, primary), (value, client, fallback)]
    assert [item.success for item in summaries] == [False, True]


def test_retry_allowance_is_reset_for_each_invocation(settings):
    """Reusing a wrapper gives each invocation its own second attempt."""
    primary, fallback = settings
    calls = []

    def operation(*, settings, on_call):
        calls.append(settings)
        success = len(calls) % 2 == 0
        on_call(summary(settings, success))
        if not success:
            raise ValueError("first attempt failed")
        return "done"

    wrapped = retry(operation, retry_settings=[fallback])

    assert wrapped(settings=primary) == "done"
    assert wrapped(settings=primary) == "done"
    assert len(calls) == 4


def test_fallback_sequence_is_reset_for_each_invocation():
    """Every invocation gets the full ordered sequence of fallback settings."""
    attempts = [{"model": name} for name in ("primary", "fallback", "last-resort")]
    calls = []

    def operation(*, settings, on_call):
        calls.append(settings)
        success = settings == attempts[-1]
        on_call(summary(settings, success))
        if not success:
            raise ValueError("Invalid output")
        return "done"

    wrapped = retry(operation, retry_settings=attempts[1:])

    assert wrapped(settings=attempts[0]) == "done"
    assert wrapped(settings=attempts[0]) == "done"
    assert calls == attempts * 2


def test_empty_retry_settings_stop_after_initial_failure(settings):
    """An empty sequence allows no extra attempts after a failed call."""
    calls = []
    error = ValueError("Invalid output")

    def operation(*, settings, on_call):
        calls.append(settings)
        on_call(summary(settings, False))
        raise error

    with pytest.raises(ValueError) as caught:
        retry(operation, retry_settings=[])(settings=settings[0])

    assert caught.value is error
    assert calls == [settings[0]]


def test_settings_function_receives_the_last_failed_attempt():
    """A settings function can follow fixed settings in the same sequence."""
    attempts = [{"model": name} for name in ("primary", "fallback", "last-resort")]
    calls = []
    failed_summaries = []

    def repair(meta):
        failed_summaries.append(meta)
        return attempts[-1]

    def operation(*, settings, on_call):
        calls.append(settings)
        success = settings == attempts[-1]
        on_call(summary(settings, success))
        if not success:
            raise ValueError("Invalid output")
        return "done"

    result = retry(operation, retry_settings=[attempts[1], repair])(settings=attempts[0])

    assert result == "done"
    assert calls == attempts
    assert failed_summaries == [summary(attempts[1], False)]


@pytest.mark.parametrize("explicit_cause", [True, False], ids=["cause", "context"])
def test_exhausted_fallbacks_preserve_underlying_error_details(explicit_cause):
    """The final traceback retains validation details from every attempt."""
    attempts = [{"model": name} for name in ("primary", "fallback", "last-resort")]
    errors = []

    def operation(*, settings, on_call):
        on_call(summary(settings, False))
        try:
            raise ValueError(f"Invalid field from {settings['model']}")
        except ValueError as cause:
            error = RuntimeError(f"Invalid output from {settings['model']}")
            errors.append(error)
            if explicit_cause:
                raise error from cause
            raise error

    with pytest.raises(RuntimeError) as caught:
        retry(operation, retry_settings=attempts[1:])(settings=attempts[0])

    assert caught.value is errors[-1]
    formatted = "".join(traceback.format_exception(caught.value))
    for settings in attempts:
        assert f"ValueError: Invalid field from {settings['model']}" in formatted
        assert f"RuntimeError: Invalid output from {settings['model']}" in formatted


def test_error_after_successful_summary_does_not_retry(settings):
    """A successful summary cannot authorize retry after a later failure."""
    primary, fallback = settings
    calls = []
    error = RuntimeError("cleanup failed")

    def operation(*, settings, on_call):
        calls.append(settings)
        on_call(summary(settings, True))
        raise error

    with pytest.raises(RuntimeError) as caught:
        retry(operation, retry_settings=[fallback])(settings=primary)

    assert caught.value is error
    assert len(calls) == 1


def test_success_without_summary_returns_unchanged(settings):
    """An operation that needs no request can return without a summary."""
    result = []
    summaries = []

    def operation(*, on_call):
        return result

    assert retry(operation, retry_settings=[settings[1]])(on_call=summaries.append) is result
    assert summaries == []


def test_retry_resolves_lazy_settings_from_failed_summary(settings):
    """The factory sees the failed call and runs only once for its retry."""
    primary, fallback = settings
    failed = summary(primary, False)
    factories = []
    calls = []

    def repair(meta):
        factories.append(meta)
        return {**meta.settings.parameters, "model": fallback["model"]}

    def operation(*, settings, on_call):
        calls.append(settings)
        if len(calls) == 1:
            on_call(failed)
            raise ValueError("Invalid output")
        on_call(summary(settings, True))
        return "done"

    assert retry(operation, retry_settings=[repair])(settings=primary) == "done"
    assert factories == [failed]
    assert calls == [primary, fallback]


@pytest.mark.parametrize("outcome", ["success", "no_call", "configuration_error", "cleanup_error", "callback_error"])
def test_lazy_settings_are_not_resolved_without_eligible_failure(settings, outcome):
    """Successful calls and errors outside a failed invocation never repair."""

    def repair(meta):
        pytest.fail("The fallback factory must remain unused")

    error = RuntimeError("No repair")

    def callback(meta):
        if outcome == "callback_error":
            raise error

    def operation(*, on_call):
        if outcome == "configuration_error":
            raise error
        if outcome != "no_call":
            on_call(summary(settings[0], outcome != "callback_error"))
        if outcome in ("cleanup_error", "callback_error"):
            raise error
        return "done"

    wrapped = retry(operation, retry_settings=[repair])
    if outcome in ("configuration_error", "cleanup_error", "callback_error"):
        with pytest.raises(RuntimeError) as caught:
            wrapped(on_call=callback)
        assert caught.value is error
    else:
        assert wrapped(on_call=callback) == "done"
