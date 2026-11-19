"""Decisions transport, annotation validation and configured fallbacks."""

import json
from unittest.mock import Mock

import httpx
from openai import APIConnectionError
from openai import OpenAI
import pytest

from gcn_circular_parser import llm
from gcn_circular_parser.circulars import Circular
from gcn_circular_parser.config import Configuration
from gcn_circular_parser.config import RequestSettings
from gcn_circular_parser.parser import Parser
from gcn_circular_parser.segmenter import Line


@pytest.fixture
def service(monkeypatch):
    state = {
        "body": {
            "id": "decision-1",
            "model": "resolved-model",
            "answers": {"line_7": {"type": "choice", "choice": "other"}},
            "usage": {"input_tokens": 12, "output_tokens": 4, "cost": 0.001},
        },
        "requests": [],
    }

    def respond(request):
        state["requests"].append(request)
        if state.get("error"):
            raise state["error"]
        return httpx.Response(200, json=state["body"])

    def factory(**kwargs):
        return OpenAI(**kwargs, max_retries=0, http_client=httpx.Client(transport=httpx.MockTransport(respond)))

    monkeypatch.setattr(llm, "OpenAI", factory)
    return state


def invoke(service, lines=None, callback=None, *, url="https://example.invalid/api/alpha/decisions"):
    return llm.annotate_lines_decisions(
        [Line(id=7, value="Original text")] if lines is None else lines,
        client=llm.Client(url=url, api_key="test"),
        settings=RequestSettings(api="decisions", model="test", parameters={}),
        on_call=callback,
    )


@pytest.mark.parametrize(
    "url",
    [
        "https://example.invalid/api/alpha/decisions",
        "https://example.invalid/api/alpha/decisions/",
    ],
)
def test_decisions_uses_explicit_endpoint_and_reports_usage(service, url):
    summaries = []
    result = invoke(service, callback=summaries.append, url=url)
    (request,) = service["requests"]
    assert str(request.url) == url
    assert "api" not in json.loads(request.content)
    assert result[0].value == "Original text"
    (summary,) = summaries
    assert summary.success
    assert summary.stage == "lines"
    assert summary.response_id == "decision-1"
    assert summary.url == url
    assert summary.usage == llm.TokenUsage(input=12, output=4)


def test_nonconsecutive_ids_and_blanks_use_model_choices_in_input_order(service):
    lines = [Line(id=8, value="  "), Line(id=2, value="Contributor")]
    service["body"]["answers"] = {
        "line_2": {"type": "choice", "choice": "authors"},
        "line_8": {"type": "choice", "choice": "table"},
    }
    result = invoke(service, lines)
    assert [(x.id, x.value, x.kind) for x in result] == [(8, "  ", "table"), (2, "Contributor", "authors")]
    payload = json.loads(service["requests"][0].content)
    assert payload["state"]["lines"] == {"L8": "  ", "L2": "Contributor"}
    assert set(payload["questions"]) == {"line_8", "line_2"}


@pytest.mark.parametrize(
    "answers",
    [
        None,
        {},
        {"line_7": {"type": "choice", "choice": "bad"}},
        {"line_7": {"type": "boolean", "choice": "other"}},
        {"line_7": {"type": "choice", "choice": "other"}, "line_8": {"type": "choice", "choice": "other"}},
    ],
)
def test_invalid_answers_keep_usage(service, answers):
    service["body"]["answers"] = answers
    summaries = []
    with pytest.raises(llm.ModelOutputError):
        invoke(service, callback=summaries.append)
    (summary,) = summaries
    assert not summary.success
    assert summary.usage.input == 12


def test_missing_usage_stays_unknown(service):
    del service["body"]["usage"]
    summaries = []
    invoke(service, callback=summaries.append)
    assert summaries[0].usage is None


def test_transport_failure_reports_failed_request(service):
    service["error"] = httpx.ConnectError("Unavailable")
    summaries = []
    with pytest.raises(APIConnectionError):
        invoke(service, callback=summaries.append)
    assert len(service["requests"]) == 1
    (summary,) = summaries
    assert not summary.success
    assert summary.error.phase == llm.CallPhase.REQUEST
    assert summary.usage is None


def test_empty_input_skips_transport(service):
    summaries = []
    assert invoke(service, [], summaries.append) == []
    assert not service["requests"]
    assert not summaries


def test_duplicate_input_ids_fail_before_transport(service):
    with pytest.raises(ValueError):
        invoke(service, [Line(id=7, value="a"), Line(id=7, value="b")])
    assert not service["requests"]


def test_callback_failure_does_not_retry(service):
    def callback(meta):
        raise RuntimeError("Reporting failed")

    with pytest.raises(RuntimeError, match="Reporting failed"):
        llm.retry(
            llm.annotate_lines_decisions,
            retry_settings=[RequestSettings(api="decisions", model="fallback", parameters={})],
        )(
            [Line(id=7, value="Original text")],
            client=llm.Client("https://example.invalid/api/alpha/decisions", "test"),
            settings=RequestSettings(api="decisions", model="test", parameters={}),
            on_call=callback,
        )
    assert len(service["requests"]) == 1


def test_parser_falls_back_from_decisions_to_responses(service):
    service["body"]["answers"] = {}
    sdk = llm.OpenAI

    def factory(**kwargs):
        client = sdk(**kwargs)

        def responses(**request):
            raw = Mock()
            raw.http_response.json.return_value = {"status": "completed"}
            raw.parse.return_value.status = "completed"
            raw.parse.return_value.output_parsed = llm._LineAnnotations(
                body=[llm._LineAnnotation(id=0, kind="authors")]
            )
            return raw

        client.responses.with_raw_response.parse = responses
        return client

    # Both transports share the existing Parser attempt machinery.
    from unittest.mock import patch

    config = Configuration.model_validate(
        {
            "api_urls": {
                "responses": "https://example.invalid/api/v1",
                "decisions": "https://example.invalid/api/alpha/decisions",
            },
            "lines": [
                {"api": "decisions", "model": "first", "parameters": {}},
                {"api": "responses", "model": "second", "parameters": {}},
            ],
        }
    )
    circular = Circular(
        circularId=1, body="Contributor", subject="Example", submitter="Example", createdOn=1767225600000
    )
    summaries = []
    with patch.object(llm, "OpenAI", factory):
        result = Parser(config, "test")._annotate_lines(circular, summaries.append)
    assert result[0].kind == "authors"
    assert [x.success for x in summaries] == [False, True]
    assert [x.url for x in summaries] == [
        "https://example.invalid/api/alpha/decisions",
        "https://example.invalid/api/v1",
    ]
    assert all("api" not in x.settings.parameters for x in summaries)
    assert len(service["requests"]) == 1
    assert str(service["requests"][0].url) == "https://example.invalid/api/alpha/decisions"


def test_responses_uses_connection_and_provider_query(service):
    service["body"] = {
        "id": "response-1",
        "object": "response",
        "created_at": 0,
        "status": "completed",
        "model": "test",
        "parallel_tool_calls": False,
        "tools": [],
        "tool_choice": "auto",
        "output": [
            {
                "id": "message-1",
                "type": "message",
                "role": "assistant",
                "status": "completed",
                "content": [
                    {
                        "type": "output_text",
                        "annotations": [],
                        "text": json.dumps({"body": [{"id": 7, "kind": "authors"}]}),
                    }
                ],
            }
        ],
    }
    summaries = []
    url = "https://example.invalid/alternate"
    result = llm.annotate_lines_responses(
        [Line(id=7, value="Contributor")],
        client=llm.Client(url, "test"),
        settings=RequestSettings(api="responses", model="test", parameters={"extra_query": {"version": "test"}}),
        on_call=summaries.append,
    )
    (request,) = service["requests"]
    assert str(request.url) == url + "/responses?version=test"
    assert "url" not in json.loads(request.content)
    assert result[0].kind == "authors"
    assert summaries[0].url == url
