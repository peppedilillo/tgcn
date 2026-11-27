"""Parser references agree with serialized requests and reviewed archives."""

from datetime import datetime
from datetime import UTC
import json
from pathlib import Path

from click.testing import CliRunner
import httpx
from openai import OpenAI
import pytest

from tgcn import __version__
from tgcn import __version_parser__
from tgcn import llm
from tgcn.config import RequestSettings
from tgcn.segmenter import Line
from tgcn.segmenter import Segment
from tgcn_tools import reference


@pytest.fixture(autouse=True)
def offline_reference(monkeypatch):
    """Generate references without credentials or a provider client."""
    monkeypatch.delenv("LLM_API_KEY", raising=False)

    def unexpected_client(*args, **kwargs):
        pytest.fail("Reference generation tried to construct a provider client")

    monkeypatch.setattr(llm, "OpenAI", unexpected_client)


@pytest.mark.parametrize(
    "stage,api",
    [("lines", "responses"), ("quantities", "responses"), ("claims", "responses"), ("lines", "decisions")],
)
def test_reference_matches_serialized_requests(monkeypatch, stage, api):
    """The real SDK sends the instructions and schemas in the reference."""
    r = reference.parser_reference()
    lines = [Line(id=0, value="Observer reports:"), Line(id=1, value=""), Line(id=2, value="We detected a source.")]
    requests = []

    def respond(request):
        payload = json.loads(request.content)
        requests.append(payload)
        if api == "decisions":
            return httpx.Response(
                200, json={"answers": {name: {"type": "choice", "choice": "other"} for name in payload["questions"]}}
            )
        output = {
            "lines": {"body": [{"id": line.id, "kind": "other"} for line in lines]},
            "quantities": {"quantities": []},
            "claims": {"claims": []},
        }[stage]
        return httpx.Response(
            200,
            json={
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
                        "content": [{"type": "output_text", "annotations": [], "text": json.dumps(output)}],
                    }
                ],
            },
        )

    def factory(**kwargs):
        return OpenAI(**kwargs, max_retries=0, http_client=httpx.Client(transport=httpx.MockTransport(respond)))

    monkeypatch.setattr(llm, "OpenAI", factory)
    connection = {
        "client": llm.Client(
            "https://example.invalid/v1" if api == "responses" else "https://example.invalid/decisions", "test"
        ),
        "settings": RequestSettings(api=api, model="test", parameters={}),
    }
    if stage == "lines":
        operation = llm.annotate_lines_responses if api == "responses" else llm.annotate_lines_decisions
        operation(lines, **connection)
    else:
        context = {
            "circularId": 1,
            "subject": "Example",
            "date": datetime(2026, 1, 1, tzinfo=UTC),
            "submitter": "Observer",
        }
        segments = [Segment(id=2, value=lines[2].value, kind="other", reference=(0, len(lines[2].value)))]
        if stage == "quantities":
            llm.extract_quantities(segments, **context, **connection)
        else:
            llm.extract_claims(segments, [], citations=[], **context, **connection)

    (payload,) = requests
    if api == "responses":
        assert payload["instructions"] == getattr(r, stage).responses.prompt
        assert payload["text"]["format"]["schema"] == getattr(r, stage).responses.schema
    else:
        assert payload["state"] == r.lines.decisions.state
        assert payload["questions"] == r.lines.decisions.questions


def file_contents(directory):
    """Read files keyed by their paths relative to a directory."""
    return {path.relative_to(directory): path.read_bytes() for path in directory.rglob("*") if path.is_file()}


def test_reference_matches_reviewed_archive(tmp_path):
    """Reference changes require explicit archive regeneration and review."""
    archive = Path(__file__).parents[1] / "parser_reference" / f"{__version__}-{__version_parser__}"
    reference.write_reference(tmp_path, reference.parser_reference())
    generated, saved = file_contents(tmp_path), file_contents(archive)
    expected = {
        Path("lines/decisions/state.json"),
        Path("lines/decisions/questions.json"),
        *(
            Path(stage) / "responses" / name
            for stage in ("lines", "quantities", "claims")
            for name in ("prompt.txt", "schema.json")
        ),
    }
    regenerate = "Review the change and parser revision, then regenerate: reference tests/parser_reference"
    assert generated.keys() == expected, f"Generated file set differs: {generated.keys() ^ expected}. {regenerate}"
    assert saved.keys() == expected, f"Archive file set differs: {saved.keys() ^ expected}. {regenerate}"
    for path, content in generated.items():
        if path.suffix == ".json":
            assert json.loads(content) == json.loads(saved[path]), f"{path} differs. {regenerate}"
        else:
            assert content == saved[path], f"{path} differs. {regenerate}"


def test_cli_writes_repeatable_versioned_archive(tmp_path):
    """Repeated generation preserves sibling releases and all output bytes."""
    root = tmp_path / "archive"
    sibling = root / f"0.0.0-{__version_parser__}" / "sentinel.txt"
    sibling.parent.mkdir(parents=True)
    sibling.write_bytes(b"previous release\n")
    destination = root / f"{__version__}-{__version_parser__}"
    runner = CliRunner()

    first = runner.invoke(reference.main, [str(root)])
    assert first.exit_code == 0, first.output
    assert first.stdout == f"{destination}\n"
    before = file_contents(destination)
    assert len(before) == 8
    second = runner.invoke(reference.main, [str(root)])
    assert second.exit_code == 0, second.output
    assert second.stdout == first.stdout
    assert file_contents(destination) == before
    assert sibling.read_bytes() == b"previous release\n"


def test_cli_reports_write_errors(tmp_path, monkeypatch):
    """Filesystem failures identify the destination through a Click error."""

    def fail(outdir, r):
        raise OSError("Cannot write reference")

    monkeypatch.setattr(reference, "write_reference", fail)
    result = CliRunner().invoke(reference.main, [str(tmp_path)])
    assert result.exit_code == 1
    assert "Could not write" in result.stderr
    assert str(tmp_path / f"{__version__}-{__version_parser__}") in result.stderr
