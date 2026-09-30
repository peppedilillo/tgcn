"""Behavior of explicit retry composition."""

from gcn_circular_parser.llm import CallSummary, RequestSettings, retry
import pytest


@pytest.fixture
def settings():
    """Supply distinct caller-owned configurations for the two attempts."""
    return (
        RequestSettings("primary", "", None, None, None, None),
        RequestSettings("fallback", "", None, None, None, None),
    )


def summary(settings, success):
    return CallSummary(success, 0.1, None, "https://example.invalid", settings, None)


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

    result = retry(operation, retry_settings=fallback)(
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

    wrapped = retry(operation, retry_settings=fallback)

    assert wrapped(settings=primary) == "done"
    assert wrapped(settings=primary) == "done"
    assert len(calls) == 4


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
        retry(operation, retry_settings=fallback)(settings=primary)

    assert caught.value is error
    assert len(calls) == 1


def test_success_without_summary_returns_unchanged(settings):
    """An operation that needs no request can return without a summary."""
    result = []
    summaries = []

    def operation(*, on_call):
        return result

    assert retry(operation, retry_settings=settings[1])(on_call=summaries.append) is result
    assert summaries == []
