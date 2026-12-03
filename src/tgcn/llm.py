"""Routines for model calls, and response processing and validation."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from datetime import UTC
from enum import StrEnum
from functools import wraps
import logging
import re
from time import perf_counter
from typing import Annotated, Any, Callable, Literal, Self

from openai import OpenAI
from pydantic import AwareDatetime
from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field
from pydantic import model_validator
from pydantic import StrictInt
from pydantic import ValidationError

from . import __version__
from . import __version_parser__
from . import reported
from .claims import as_graph
from .claims import Claim
from .claims import connected_subject_ids
from .config import RequestSettings
from .normalized import normalize
from .prompts import _line_blank_question
from .prompts import _line_question
from .prompts import ANNOTATE_LINES_PROMPT
from .prompts import CLAIMS_PROMPT
from .prompts import LINE_BLANK_RULES
from .prompts import LINE_EXAMPLES
from .prompts import LINE_RULES
from .prompts import QUANTITIES_PROMPT
from .segmenter import AnnotatedLine
from .segmenter import Line
from .segmenter import LineKind
from .segmenter import Segment

logger = logging.getLogger(__name__)


class ModelOutputError(ValueError):
    """The model response is invalid."""


class TokenUsage(BaseModel):
    """Token counts for one API call.

    Unknown counts are `None`.
    """

    model_config = ConfigDict(frozen=True)

    input: int | None = None
    """Total input tokens."""

    output: int | None = None
    """Total output tokens."""

    cached_input: int | None = None
    """Input tokens read from the cache."""

    cache_writes: int | None = None
    """Tokens written to the cache."""

    reasoning: int | None = None
    """Tokens used for reasoning."""


class CallPhase(StrEnum):
    """Steps in a model call."""

    REQUEST = "request"
    """Sending the request and waiting for a response."""

    RESPONSE = "response"
    """Reading and parsing the response."""

    PROCESSING = "processing"
    """Checking the parsed output and preparing the result."""


class ErrorInfo(BaseModel):
    """Details of a failed model call."""

    model_config = ConfigDict(frozen=True)

    phase: CallPhase
    """Step where the call failed."""

    type: str
    """Exception class name."""

    message: str
    """Error message and any errors it was raised from."""


type Stage = Literal["lines", "quantities", "claims"]


class Meta(BaseModel):
    """Metadata for one model call.

    SDK retries share one record. Meta reports call request parameter as reported
    in configuration and should be considered *unsafe for export*.
    """

    model_config = ConfigDict(frozen=True)

    stage: Stage
    """Parsing stage that made the call."""

    success: bool
    """Whether the response was parsed and processed successfully."""

    elapsed_seconds: float
    """Elapsed seconds including SDK retries, waits, parsing, and validation."""

    completed_at: AwareDatetime
    """A datetime ISO 8601 timestamp for when the call completed."""

    response_id: str | None
    """ID of the final response, when available."""

    url: str
    """Provider URL used for the call."""

    settings: RequestSettings
    """Request settings used for the call."""

    usage: TokenUsage | None
    """Token usage from the final response, when available."""

    error: ErrorInfo | None = None
    """Details of the failure, when available."""

    version: str
    """Package version that executed the call."""

    version_parser: str
    """Parser version that executed the call."""


@dataclass(frozen=True)
class Client:
    """Connection details for a model provider.

    Attributes:
        url: API root for Responses or full endpoint URL for Decisions.
        api_key: API key for the provider.
    """

    url: str
    api_key: str


def retry[**P, T, Settings](
    f: Callable[P, T],
    *,
    retry_settings: Sequence[Settings | Callable[[Meta], Settings]],
) -> Callable[P, T]:
    """Wrap an operation with optional fallback attempts.

    The operation must accept keyword arguments `settings` and `on_call`, and
    emit one Meta per attempted call, including failures. The wrapper passes
    settings through as supplied. Only exceptions accompanied by a failed
    summary trigger a retry.

    Args:
        f: Operation following the call-summary contract.
        retry_settings: Ordered settings for extra attempts. Each item is
            a complete replacement value or a function that receives the
            last failed call's summary and returns settings when needed. An empty
            sequence allows only the initial attempt.

    Returns:
        A callable with the same interface and return type as f.

    Example:
        Annotate lines with caller-provided primary and fallback settings,
        collecting a summary for each attempted call::

            summaries = []
            annotations = retry(
                annotate_lines_responses,
                retry_settings=[fallback_settings],
            )(
                lines,
                client=client,
                settings=primary_settings,
                on_call=summaries.append,
            )
    """

    def _chain_failure(error: Exception, previous: Exception) -> None:
        """Append an earlier failure without replacing existing error details."""
        seen = set()
        tail = error
        while tail not in seen:
            if tail is previous:
                return
            seen.add(tail)
            cause = tail.__cause__
            if cause is None and not tail.__suppress_context__:
                cause = tail.__context__
            if cause is None:
                tail.__cause__ = previous
                return
            tail = cause

    @wraps(f)
    def wrapped(*args: P.args, **kwargs: P.kwargs) -> T:
        call_kwargs = dict(kwargs)
        on_call = call_kwargs.pop("on_call", None)
        # Each call starts with all retry settings available again.
        fallbacks = iter(retry_settings)
        previous_error: Exception | None = None

        while True:
            # Save call summaries here and report them separately below.
            summaries: list[Meta] = []
            try:
                return f(*args, **call_kwargs, on_call=summaries.append)
            except Exception as error:
                failure = error
            finally:
                # If reporting fails, stop without trying the model again.
                if on_call is not None:
                    for summary in summaries:
                        on_call(summary)

            # Errors before a call or after a successful call should not retry.
            if not summaries or summaries[-1].success:
                raise failure
            if previous_error is not None:
                # Keep the details of model failures from both attempts.
                _chain_failure(failure, previous_error)

            fallback = next(fallbacks, None)
            if fallback is None:
                raise failure
            previous_error = failure
            # Ask for new settings only when another attempt is needed.
            # Replace all settings instead of combining them with the old ones.
            call_kwargs["settings"] = fallback(summaries[-1]) if callable(fallback) else fallback

    return wrapped


def _token_usage(data: dict | None) -> TokenUsage | None:
    """Convert raw usage metadata, preserving unknown counts as None."""
    if data is None:
        return None

    input_details = data.get("input_tokens_details") or {}
    output_details = data.get("output_tokens_details") or {}
    return TokenUsage(
        input=data.get("input_tokens"),
        output=data.get("output_tokens"),
        cached_input=input_details.get("cached_tokens"),
        reasoning=output_details.get("reasoning_tokens"),
    )


def _require_parsed_output(raw, metadata: dict):
    """Parse and require structured output from a completed response.

    Raises:
        ModelOutputError: The output violates the schema, is absent, or
            belongs to a response that did not complete.
    """
    # Check completion before parsing potentially truncated structured output.
    status = metadata.get("status")
    if status is not None and status != "completed":
        details = metadata.get("incomplete_details") or metadata.get("error")
        message = f"The model response has status {status!r}"
        if details:
            message += f": {details}"
        raise ModelOutputError(message)

    try:
        response = raw.parse()
    except ValidationError as error:
        raise ModelOutputError("The model output does not match the expected schema") from error

    if response.status != "completed":
        raise ModelOutputError(f"The model response has status {response.status!r}")

    parsed = response.output_parsed
    if parsed is None:
        refusals = [
            content["refusal"]
            for item in metadata.get("output", [])
            if item.get("type") == "message"
            for content in item.get("content", [])
            if content.get("type") == "refusal" and content.get("refusal")
        ]
        if refusals:
            raise ModelOutputError(f"The model refused the request: {'; '.join(refusals)}")
        raise ModelOutputError("The model returned no structured output")

    return parsed


def _error_message(error: BaseException) -> str:
    """Format an exception and its explicit causes without traceback frames."""
    messages = []
    seen: set[int] = set()
    current: BaseException | None = error
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        message = str(current)
        name = type(current).__name__
        messages.append(f"{name}: {message}" if message else name)
        current = current.__cause__
    return "\nCaused by ".join(messages)


def _call_model[Raw, Parsed, Result](
    *,
    stage: Stage,
    client: Client,
    settings: RequestSettings,
    request: Callable[[OpenAI], Raw],
    read_metadata: Callable[[Raw], dict],
    parse_output: Callable[[Raw, dict], Parsed],
    process_output: Callable[[Parsed], Result],
    on_call: Callable[[Meta], None] | None,
) -> Result:
    """Run one model call and report how it ended.

    If a call fails, its summary keeps any response ID and token counts
    already read.

    Args:
        stage: Parsing stage to record in the summary.
        client: Provider URL and API key.
        settings: Request settings to record in the summary.
        request: Send the request using the SDK client.
        read_metadata: Read the response details before parsing the output.
        parse_output: Parse the model output from the raw response.
        process_output: Check the parsed output and prepare the result.
        on_call: Optional callback for the call summary. Exceptions from
            the callback propagate.

    Returns:
        The result from `process_output`.

    Raises:
        ModelOutputError: The response metadata has an invalid type.
    """
    response_id = None
    usage = None
    success = False
    error_info = None
    phase = CallPhase.REQUEST
    with OpenAI(api_key=client.api_key, base_url=client.url) as sdk:
        started = perf_counter()
        try:
            raw = request(sdk)

            phase = CallPhase.RESPONSE
            metadata = read_metadata(raw)
            if not isinstance(metadata, dict):
                raise ModelOutputError("The model returned a non-object response")
            response_id = metadata.get("id")
            usage = _token_usage(metadata.get("usage"))
            parsed = parse_output(raw, metadata)

            phase = CallPhase.PROCESSING
            result = process_output(parsed)
            success = True
            return result
        except Exception as exc:
            error_info = ErrorInfo(
                phase=phase,
                type=type(exc).__name__,
                message=_error_message(exc),
            )
            raise
        finally:
            # Deliver one summary for every attempted call.
            elapsed = perf_counter() - started
            if on_call is not None:
                on_call(
                    Meta(
                        stage=stage,
                        success=success,
                        elapsed_seconds=elapsed,
                        completed_at=datetime.now(UTC),
                        response_id=response_id,
                        url=client.url,
                        settings=settings,
                        usage=usage,
                        error=error_info,
                        version=__version__,
                        version_parser=__version_parser__,
                    )
                )


def _call_responses[Parsed: BaseModel, Result](
    *,
    stage: Stage,
    instructions: str,
    input_json: str,
    output_type: type[Parsed],
    client: Client,
    settings: RequestSettings,
    process_output: Callable[[Parsed], Result],
    on_call: Callable[[Meta], None] | None,
) -> Result:
    """Call the Responses API and process its output.

    Args:
        stage: Parsing stage to record in the summary.
        instructions: Prompt for this operation.
        input_json: JSON input for the model.
        output_type: Pydantic model for the expected output.
        client: Provider URL and API key.
        settings: Model and request parameters for the call.
        process_output: Check the parsed output and prepare the result.
        on_call: Optional callback for the call summary. Exceptions from
            the callback propagate.

    Returns:
        The result from `process_output`.

    Raises:
        openai.APIError: The API request fails.
        ModelOutputError: The response is incomplete or invalid, or its
            output is missing or fails validation.
    """
    request = {
        **settings.parameters,
        "model": settings.model,
        "instructions": instructions,
        "input": input_json,
        "text_format": output_type,
    }
    return _call_model(
        stage=stage,
        client=client,
        settings=settings,
        request=lambda sdk: sdk.responses.with_raw_response.parse(**request),
        read_metadata=lambda raw: raw.http_response.json(),
        parse_output=_require_parsed_output,
        process_output=process_output,
        on_call=on_call,
    )


def _call_decisions[Parsed: BaseModel, Result](
    *,
    stage: Stage,
    state: dict,
    questions: dict,
    output_type: type[Parsed],
    client: Client,
    settings: RequestSettings,
    process_output: Callable[[Parsed], Result],
    on_call: Callable[[Meta], None] | None,
) -> Result:
    """Call the Decisions API and process its output.

    Args:
        stage: Parsing stage to record in the summary.
        state: Prompt and input data shared by all questions.
        questions: Questions for the model, keyed by name.
        output_type: Pydantic model for the expected output.
        client: Decisions endpoint URL and API key.
        settings: Model and request parameters for the call.
        process_output: Check the parsed output and prepare the result.
        on_call: Optional callback for the call summary. Exceptions from
            the callback propagate.

    Returns:
        The result from `process_output`.

    Raises:
        openai.APIError: The API request fails.
        ModelOutputError: The response is invalid or its output fails
            validation.
    """
    request = {
        **settings.parameters,
        "model": settings.model,
        "state": state,
        "questions": questions,
    }

    # `metadata` is unused yet still needed as `_call_model` expects it
    def parse_output(raw: dict, metadata: dict) -> Parsed:
        try:
            return output_type.model_validate(raw)
        except ValidationError as error:
            raise ModelOutputError("The model returned invalid decisions") from error

    return _call_model(
        stage=stage,
        client=client,
        settings=settings,
        request=lambda sdk: sdk.post(client.url, cast_to=dict[str, Any], body=request),
        read_metadata=lambda raw: raw,
        parse_output=parse_output,
        process_output=process_output,
        on_call=on_call,
    )


class _Lines(BaseModel):
    body: list[Line]
    """Original body lines sent for annotation."""

    @model_validator(mode="after")
    def validate_unique_ids(self) -> Self:
        """Require each input line to have a distinct ID."""
        if len({line.id for line in self.body}) != len(self.body):
            raise ValueError("Circular line IDs must be unique")
        return self


class _LineAnnotation(BaseModel):
    id: Annotated[StrictInt, Field(ge=0)]
    """ID of the original body line."""

    kind: LineKind
    """Label assigned to the line."""


class _LineAnnotations(BaseModel):
    body: list[_LineAnnotation]
    """Line annotations returned by the Responses API."""

    @model_validator(mode="after")
    def validate_unique_ids(self) -> Self:
        """Require at most one annotation per line ID."""
        if len({line.id for line in self.body}) != len(self.body):
            raise ValueError("Line annotation IDs must be unique")
        return self


def _process_lines(
    lines: _Lines,
    annotations: _LineAnnotations,
) -> list[AnnotatedLine]:
    """Attach annotations after validating that they cover exactly the input."""
    kinds = {line.id: line.kind for line in annotations.body}
    if kinds.keys() != {line.id for line in lines.body}:
        raise ModelOutputError("The line annotation model did not annotate every " "circular line exactly once")
    return [AnnotatedLine(id=line.id, value=line.value, kind=kinds[line.id]) for line in lines.body]


class _LineChoice(BaseModel):
    type: Literal["choice"]
    choice: LineKind
    """Label selected for one line."""


class _LineDecisions(BaseModel):
    answers: dict[str, _LineChoice]
    """Line labels keyed by question name."""


def _line_decision_request(lines: list[Line]) -> dict:
    """Build one question per original line, including blank lines."""
    questions = {}
    for position, line in enumerate(lines):
        if not line.value.strip():
            before = next((f"L{x.id}" for x in reversed(lines[:position]) if x.value.strip()), "none")
            after = next((f"L{x.id}" for x in lines[position + 1 :] if x.value.strip()), "none")
            instructions = _line_blank_question(line.id, before=before, after=after)
        else:
            instructions = _line_question(line.id)
        questions[f"line_{line.id}"] = {
            "type": "choice",
            "instructions": instructions,
            "criteria": {"authors": None, "table": None, "other": None},
        }
    return {
        "state": {
            "rules": LINE_RULES,
            "examples": LINE_EXAMPLES,
            "lines": {f"L{x.id}": x.value for x in lines},
            "blank_rules": LINE_BLANK_RULES,
        },
        "questions": questions,
    }


def _process_line_decisions(lines: _Lines, response: _LineDecisions) -> list[AnnotatedLine]:
    """Attach labels after checking that answers match the line questions."""
    if response.answers.keys() != {f"line_{x.id}" for x in lines.body}:
        raise ModelOutputError("The model did not answer exactly the requested line questions")
    annotations = _LineAnnotations(
        body=[_LineAnnotation(id=x.id, kind=response.answers[f"line_{x.id}"].choice) for x in lines.body]
    )
    return _process_lines(lines, annotations)


def annotate_lines_decisions(
    lines: list[Line],
    *,
    client: Client,
    settings: RequestSettings,
    on_call: Callable[[Meta], None] | None = None,
) -> list[AnnotatedLine]:
    """Annotate circular body lines using the Decisions API.

    Args:
        lines: Numbered lines from the circular body.
        client: Decisions endpoint URL and API key.
        settings: Model and request parameters for the call.
        on_call: Optional callback for the call summary. Exceptions from
            the callback propagate.

    Returns:
        Annotated lines with their original order, IDs, and text.
        An empty input returns `[]` immediately.

    Raises:
        pydantic.ValidationError: The input lines are invalid or have
            duplicate IDs.
        openai.APIError: The API request fails.
        ModelOutputError: The response is invalid or has missing or
            unexpected answers.
    """
    if not lines:
        return []
    validated = _Lines(body=lines)
    request = _line_decision_request(validated.body)
    return _call_decisions(
        stage="lines",
        **request,
        output_type=_LineDecisions,
        client=client,
        settings=settings,
        process_output=lambda parsed: _process_line_decisions(validated, parsed),
        on_call=on_call,
    )


def annotate_lines_responses(
    lines: list[Line],
    *,
    client: Client,
    settings: RequestSettings,
    on_call: Callable[[Meta], None] | None = None,
) -> list[AnnotatedLine]:
    """Annotate circular body lines using the Responses API.

    Args:
        lines: Numbered lines from the circular body.
        client: Provider URL and API key.
        settings: Model and request parameters for the call.
        on_call: Optional callback for the call summary. Exceptions from
            the callback propagate.

    Returns:
        Annotated lines with their original order, IDs, and text.
        An empty input returns `[]` immediately.

    Raises:
        pydantic.ValidationError: The input lines are invalid or have
            duplicate IDs.
        openai.APIError: The API request fails.
        ModelOutputError: The response is incomplete or has missing or
            invalid annotations.
    """
    if not lines:
        return []

    _lines = _Lines(body=lines)
    return _call_responses(
        stage="lines",
        instructions=ANNOTATE_LINES_PROMPT,
        input_json=_lines.model_dump_json(),
        output_type=_LineAnnotations,
        client=client,
        settings=settings,
        process_output=lambda parsed: _process_lines(_lines, parsed),
        on_call=on_call,
    )


# The model used for lines works here too.
class _Segment(Line):
    pass


class _QuantityInput(BaseModel):
    circularId: Annotated[StrictInt, Field(ge=0)]
    subject: str
    date: AwareDatetime
    """Publication time with a time zone."""

    submitter: str
    segments: list[_Segment]
    """Source segments sent for extraction."""

    @model_validator(mode="after")
    def validate_unique_ids(self) -> Self:
        """Require each source segment to have a distinct ID."""
        if len({segment.id for segment in self.segments}) != len(self.segments):
            raise ValueError("Circular segment IDs must be unique")
        return self


class _Quantities(BaseModel):
    quantities: list[reported.Quantity]
    """Quantities returned by the model."""


_UNSIGNED_NUMERIC_TYPES = (
    reported.UnsignedNumericToken,
    reported.UnsignedIntegerToken,
)
_NUMERIC_TYPES = (
    reported.NumericToken,
    reported.IntegerToken,
    *_UNSIGNED_NUMERIC_TYPES,
)

_SOURCE_NUMBERS = re.compile(rf"(?:(?<!\d){reported._SIGN})?{reported._NUMBER}")
_LEADING_SIGN = re.compile(rf"^{reported._SIGN}")


# Rescanning source text for each token keeps validation simple. This remains
# reasonable while token counts are small; revisit with caching if they grow.
def _source_numeric_tokens(source: str) -> frozenset[str]:
    """Return numeric spellings, allowing an ambiguous trailing period."""
    spellings: set[str] = set()
    for match in _SOURCE_NUMBERS.finditer(source):
        text = match.group()
        spellings.add(text)
        if text.endswith("."):
            # The final period may be sentence punctuation.
            spellings.add(text[:-1])
    return frozenset(spellings)


def _unsigned_source_numbers(source: str) -> frozenset[str]:
    """Return numeric spellings without their leading signs."""
    return frozenset(_LEADING_SIGN.sub("", text) for text in _source_numeric_tokens(source))


def _token_is_in_source(
    token: reported._Token,
    parents: tuple[type[BaseModel], ...],
    source: str,
) -> bool:
    """Check source spelling using validation rules customized for the token's
    context."""
    # Dates, sexagesimal and time formats are wild: we loosen the test in this case
    if (
        reported.CalendarDate in parents
        or reported.ClockTime in parents
        or reported.SexagesimalCoordinatePair in parents
    ):
        return token.text in source

    token_type = type(token)
    if token_type not in _NUMERIC_TYPES:
        return token.text in source

    # Uncertainties (+/-x), relative time offset (T-8s), energy bands (x-y keV) and
    # ra commonly use hyphens. extracting tokens with leading signs we may end up
    # misunderstanding these notations and raising an error just because an hyphen
    # ends up attached to an otherwise fine token and interpreted as a minus.
    allows_unsigned_source = (
        reported.SymmetricUncertainty in parents
        or reported.AsymmetricUncertainty in parents
        or reported.RelativeTimeOffset in parents
        or reported.EnergyBand in parents
        or reported.FrequencyRange in parents
    )
    if allows_unsigned_source and token_type in _UNSIGNED_NUMERIC_TYPES:
        return token.text in _unsigned_source_numbers(source)

    return token.text in _source_numeric_tokens(source)


def _process_quantities(
    source: _QuantityInput,
    parsed: _Quantities,
) -> list[reported.Quantity]:
    """Validate token sources and normalization, and remove exact duplicate
    quantities."""
    sources = {segment.id: segment.value for segment in source.segments}
    quantities: list[reported.Quantity] = []
    seen: set[str] = set()
    for quantity in parsed.quantities:
        for token, parents in reported.iter_quantity_token(quantity):
            try:
                text = sources[token.segment_id]
            except KeyError as error:
                raise ModelOutputError(
                    f"The quantity model returned a token outside the circular segments: "
                    f"{token.text!r} references segment {token.segment_id}"
                ) from error
            if not _token_is_in_source(token, parents, text):
                raise ModelOutputError(
                    f"The quantity model returned a token absent from its source segment: "
                    f"{token.text!r} is not in segment {token.segment_id}"
                )
        try:
            normalize(quantity, reference_year=source.date.year)
        except ValueError as error:
            # Pydantic errors are verbose, so we keep just the first message.
            reason = error.errors()[0]["msg"] if isinstance(error, ValidationError) else str(error)
            raise ModelOutputError(
                f"The quantity model returned a {type(quantity).__name__} that cannot be normalized: {reason}"
            ) from error
        key = quantity.model_dump_json()
        if key not in seen:
            quantities.append(quantity)
            seen.add(key)
    return quantities


def extract_quantities(
    segments: list[Segment],
    *,
    circularId: int,
    subject: str,
    date: datetime,
    submitter: str,
    client: Client,
    settings: RequestSettings,
    on_call: Callable[[Meta], None] | None = None,
) -> list[reported.Quantity]:
    """Extract quantities from circular segments using the Responses API.

    Args:
        segments: Ordered segments from the circular body.
        circularId: GCN circular number.
        subject: Circular subject line.
        date: Circular publication time with a time zone.
        submitter: Person or team who submitted the circular.
        client: Provider URL and API key.
        settings: Model and request parameters for the call.
        on_call: Optional callback for the call summary. Exceptions from
            the callback propagate.

    Returns:
        Validated quantities with exact duplicates removed.

    Raises:
        pydantic.ValidationError: The input is invalid, such as when segment
            IDs repeat.
        openai.APIError: The API request fails.
        ModelOutputError: The response is incomplete or invalid, a returned
            token fails to match its source segment, or a quantity cannot be
            normalized.
    """
    if not segments:
        return []

    # Validate input before resolving configuration or making a request.
    source = _QuantityInput(
        circularId=circularId,
        subject=subject,
        date=date,
        submitter=submitter,
        segments=[_Segment(id=segment.id, value=segment.value) for segment in segments],
    )
    return _call_responses(
        stage="quantities",
        instructions=QUANTITIES_PROMPT,
        input_json=source.model_dump_json(),
        output_type=_Quantities,
        client=client,
        settings=settings,
        process_output=lambda parsed: _process_quantities(source, parsed),
        on_call=on_call,
    )


class _ClaimInput(_QuantityInput):
    quantities: dict[str, reported.Quantity]
    """Extracted quantities keyed by the references the model can use."""

    citations: list[int]
    """GCN circular IDs the model may cite."""


class _Claims(BaseModel):
    claims: list[Claim[str]]
    """Claims returned by the model, with quantities given by reference."""


def _process_claims(
    source: _ClaimInput,
    parsed: _Claims,
    circularId: int,
) -> tuple[list[Claim[reported.Quantity]], list[Claim[str]]]:
    """Validate references, retain eligible subjects, and resolve measurements."""
    # Validate every reference before pruning can hide an invalid claim.
    subjects = {claim.subject.id for claim in parsed.claims}
    if len(subjects) != len(parsed.claims):
        raise ModelOutputError("The claims model returned duplicate subject IDs.")

    allowed_citations = set(source.citations)
    validated_claims: list[Claim[str]] = []
    for claim in parsed.claims:
        for reference in claim.quantities:
            if reference not in source.quantities:
                raise ModelOutputError(f"The claims model referenced an unknown quantity: {reference!r}")
        unknown = set(claim.subject.citations) - allowed_citations
        if unknown:
            logger.warning(
                f"Circular {circularId}: the claims model referenced a circular "
                f"{sorted(unknown)} not in those parsed by `Circular.citations()`.",
            )
            citations = tuple(citation for citation in claim.subject.citations if citation in allowed_citations)
            subject = claim.subject.model_copy(update={"citations": citations})
            claim = claim.model_copy(update={"subject": subject})
        validated_claims.append(claim)

    edges = as_graph(validated_claims)
    for edge in edges:
        if edge.target not in subjects:
            raise ModelOutputError(f"The claims model referenced an unknown subject: {edge.target!r}")

    # Keep subjects with quantities or citations, plus every subject connected to them.
    roots = {claim.subject.id for claim in validated_claims if claim.quantities or claim.subject.citations}
    retained = connected_subject_ids(edges, roots)

    # Preserve extraction order in both the results and the pruning logs.
    resolved: list[Claim[reported.Quantity]] = []
    pruned: list[Claim[str]] = []
    for claim in validated_claims:
        if claim.subject.id not in retained:
            pruned.append(claim)
            continue
        resolved.append(
            Claim[reported.Quantity](
                subject=claim.subject,
                propositions=claim.propositions,
                quantities=[source.quantities[reference] for reference in claim.quantities],
            )
        )
    return resolved, pruned


def extract_claims(
    segments: list[Segment],
    quantities: list[reported.Quantity],
    *,
    citations: list[int],
    circularId: int,
    subject: str,
    date: datetime,
    submitter: str,
    client: Client,
    settings: RequestSettings,
    on_call: Callable[[Meta], None] | None = None,
) -> list[Claim[reported.Quantity]]:
    """Extract claims from circular segments using the Responses API.

    Args:
        segments: Ordered segments from the circular body.
        quantities: Quantities extracted from the circular.
        citations: GCN circular IDs the model may cite.
        circularId: GCN circular number.
        subject: Circular subject line.
        date: Circular publication time with a time zone.
        submitter: Person or team who submitted the circular.
        client: Provider URL and API key.
        settings: Model and request parameters for the call.
        on_call: Optional callback for the call summary. Exceptions from
            the callback propagate.

    Returns:
        Claims with quantities or allowed citations, plus any claims
        connected to them. Unlisted citations are discarded. Quantity
        references are replaced with the supplied quantities.

    Raises:
        pydantic.ValidationError: The input is invalid, such as when segment
            IDs repeat.
        openai.APIError: The API request fails.
        ModelOutputError: The response is incomplete or invalid, or it
            refers to an unknown subject or quantity.
    """
    if not segments:
        return []

    source = _ClaimInput(
        citations=citations,
        circularId=circularId,
        subject=subject,
        date=date,
        submitter=submitter,
        segments=[_Segment(id=segment.id, value=segment.value) for segment in segments],
        quantities={f"{{q.{quantity.type}_{index}}}": quantity for index, quantity in enumerate(quantities)},
    )
    resolved, pruned = _call_responses(
        stage="claims",
        instructions=CLAIMS_PROMPT,
        input_json=source.model_dump_json(),
        output_type=_Claims,
        client=client,
        settings=settings,
        process_output=lambda parsed: _process_claims(source, parsed, circularId),
        on_call=on_call,
    )
    for claim in pruned:
        logger.debug(
            f"Circular {circularId}: pruned claim {claim.subject.id} with no"
            f"connection to a subject with quantities or citations.",
        )
    return resolved
