from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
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

from . import claims
from . import prompts
from . import reported
from .config import RequestSettings
from .segmenter import AnnotatedLine
from .segmenter import Line
from .segmenter import LineKind
from .segmenter import Segment

logger = logging.getLogger(__name__)


class ModelOutputError(ValueError):
    """The model response cannot be used as the operation's result."""


class TokenUsage(BaseModel):
    """Provider-neutral token usage for one API call."""

    model_config = ConfigDict(frozen=True)

    input: int | None = None
    output: int | None = None
    cached_input: int | None = None
    cache_writes: int | None = None
    reasoning: int | None = None


class CallPhase(StrEnum):
    REQUEST = "request"
    RESPONSE = "response"
    PROCESSING = "processing"


class ErrorInfo(BaseModel):
    model_config = ConfigDict(frozen=True)

    phase: CallPhase
    type: str
    message: str


type Stage = Literal["lines", "quantities", "claims"]


class Meta(BaseModel):
    """Metadata for one logical model invocation.

    SDK retries share one record. Elapsed time includes retries, waits, parsing, and validation;
    response ID and token usage come from the final response, when available.
    """

    model_config = ConfigDict(frozen=True)

    stage: Stage
    success: bool
    elapsed_seconds: float
    response_id: str | None
    url: str
    settings: RequestSettings
    usage: TokenUsage | None
    error: ErrorInfo | None = None


@dataclass(frozen=True)
class Client:
    """Client URL and API key credentials."""

    url: str
    api_key: str


def retry[**P, T, Settings](
    f: Callable[P, T],
    *,
    retry_settings: Sequence[Settings | Callable[[Meta], Settings]],
) -> Callable[P, T]:
    """Wrap an operation with optional fallback attempts.

    The operation must accept keyword arguments `settings` and `on_call`,
    and emit one Meta per attempted call, including failures.
    Settings are opaque replacement values: this wrapper does not inspect
    them. Only exceptions accompanied by a failed summary trigger retry.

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
    """Run one model invocation and report its complete lifecycle.

    Args:
        stage: Pipeline operation reported in the call summary.
        client: Connection URL and credentials.
        settings: Provider parameters recorded in the call summary.
        request: Send the API-specific request using the SDK client.
        read_metadata: Read response metadata before output validation.
        parse_output: Parse the API-specific model output.
        process_output: Validate and convert the parsed result.
        on_call: Optional summary callback. Callback exceptions propagate.

    Returns:
        The processed result. Failed calls retain available token usage.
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
                        response_id=response_id,
                        url=client.url,
                        settings=settings,
                        usage=usage,
                        error=error_info,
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
    """Run a structured-output call and report its validated outcome.

    Args:
        stage: Pipeline operation reported in the call summary.
        instructions: Prompt for this operation.
        input_json: Serialized input for the model.
        output_type: Schema for the structured response.
        client: Provider credentials.
        settings: Resolved request settings.
        process_output: Validate and convert the parsed output.
        on_call: Optional summary callback. Callback exceptions propagate.

    Returns:
        The result of processing the validated response.

    Raises:
        ModelOutputError: The output violates the schema, is absent, or
            belongs to a response that did not complete.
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
    """Call Decisions and report its validated outcome.

    Args:
        stage: Pipeline operation reported in the call summary.
        state: Shared prompt and input data.
        questions: Named questions for the model.
        output_type: Schema for the decision response.
        client: Connection URL and credentials.
        settings: Provider request parameters.
        process_output: Validate and convert the parsed output.
        on_call: Optional summary callback. Callback exceptions propagate.

    Returns:
        The result of processing the validated response.

    Raises:
        ModelOutputError: The output is absent or violates the schema.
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

    @model_validator(mode="after")
    def validate_unique_ids(self) -> Self:
        """Require each input line to have a distinct ID."""
        if len({line.id for line in self.body}) != len(self.body):
            raise ValueError("Circular line IDs must be unique")
        return self


class _LineAnnotation(BaseModel):
    id: Annotated[StrictInt, Field(ge=0)]
    kind: LineKind


class _LineAnnotations(BaseModel):
    body: list[_LineAnnotation]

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
    """Attach annotations after checking that they cover exactly the input."""
    kinds = {line.id: line.kind for line in annotations.body}
    if kinds.keys() != {line.id for line in lines.body}:
        raise ModelOutputError("The line annotation model did not annotate every " "circular line exactly once")
    return [AnnotatedLine(id=line.id, value=line.value, kind=kinds[line.id]) for line in lines.body]


class _LineChoice(BaseModel):
    type: Literal["choice"]
    choice: LineKind


class _LineDecisions(BaseModel):
    answers: dict[str, _LineChoice]


def _line_decision_request(lines: list[Line]) -> dict:
    """Build one question per original line, including blank lines."""
    questions = {}
    for position, line in enumerate(lines):
        instructions = prompts.LINE_QUESTION.format(id=line.id)
        if not line.value.strip():
            before = next((f"L{x.id}" for x in reversed(lines[:position]) if x.value.strip()), "none")
            after = next((f"L{x.id}" for x in lines[position + 1 :] if x.value.strip()), "none")
            instructions = prompts.LINE_BLANK_QUESTION.format(id=line.id, before=before, after=after)
        questions[f"line_{line.id}"] = {
            "type": "choice",
            "instructions": instructions,
            "criteria": {"authors": None, "table": None, "other": None},
        }
    return {
        "state": {
            "rules": prompts.LINE_RULES,
            "examples": prompts.LINE_EXAMPLES,
            "lines": {f"L{x.id}": x.value for x in lines},
            "blank_rules": prompts.LINE_BLANK_RULES,
        },
        "questions": questions,
    }


def _process_line_decisions(lines: _Lines, response: _LineDecisions) -> list[AnnotatedLine]:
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
    """Annotate each original line with a model-selected decision.

    Args:
        lines: Numbered lines from the circular body.
        client: Decisions endpoint and credentials.
        settings: Provider request parameters.
        on_call: Optional summary callback. Callback exceptions propagate.

    Returns:
        Annotated lines preserving the original order, IDs, and text.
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
    """Ask the configured model to annotate circular body lines.

    Args:
        lines: Numbered lines from the circular body.
        client: Connection URL and API key.
        settings: Model request parameters.
        on_call: Optional summary callback. Callback exceptions propagate.

    Returns:
        Annotated lines in the same order, with their original values.

    Raises:
        ValueError: Input is invalid.
        ModelOutputError: The response is absent, incomplete, or contains
            invalid annotations.
    """
    if not lines:
        return []

    _lines = _Lines(body=lines)
    return _call_responses(
        stage="lines",
        instructions=prompts.ANNOTATE_LINES_PROMPT,
        input_json=_lines.model_dump_json(),
        output_type=_LineAnnotations,
        client=client,
        settings=settings,
        process_output=lambda parsed: _process_lines(_lines, parsed),
        on_call=on_call,
    )


class _Segment(Line):
    pass


class _QuantityInput(BaseModel):
    circularId: Annotated[StrictInt, Field(ge=0)]
    subject: str
    date: AwareDatetime
    submitter: str
    segments: list[_Segment]

    @model_validator(mode="after")
    def validate_unique_ids(self) -> Self:
        """Require each source segment to have a distinct ID."""
        if len({segment.id for segment in self.segments}) != len(self.segments):
            raise ValueError("Circular segment IDs must be unique")
        return self


class _Quantities(BaseModel):
    quantities: list[reported.Quantity]


_UNSIGNED_NUMERIC_TYPES = (
    reported.UnsignedNumericToken,
    reported.UnsignedIntegerToken,
)
_NUMERIC_TYPES = (
    reported.NumericToken,
    reported.IntegerToken,
    *_UNSIGNED_NUMERIC_TYPES,
)

_SOURCE_NUMBERS = re.compile(rf"(?:(?<!\d)[+-])?{reported._NUMBER}")


# Rescanning source text for each token keeps validation simple. This remains
# reasonable while token counts are small; revisit caching if they grow.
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
    return frozenset(text.removeprefix("+").removeprefix("-") for text in _source_numeric_tokens(source))


def _token_is_in_source(
    token: reported._Token,
    parents: tuple[type[BaseModel], ...],
    source: str,
) -> bool:
    """Check source spelling using validation rules customized for the token's context."""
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


def process_quantities(
    source: _QuantityInput,
    parsed: _Quantities,
) -> list[reported.Quantity]:
    """Validate token sources and remove exact duplicate quantities."""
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
    """Extract quantities in one model invocation.

    Args:
        segments: Ordered, classified circular segments.
        circularId: Circular number.
        subject: Circular subject.
        date: Circular publication date.
        submitter: Circular submitter.
        client: Connection URL and API key.
        settings: Model request parameters.
        on_call: Optional summary callback. Callback exceptions propagate.

    Returns:
        Validated quantities with exact duplicates removed.

    Raises:
        ValueError: Input is invalid.
        ModelOutputError: The response is absent, incomplete, violates the
            schema, or contains a token that does not match its source.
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
        instructions=prompts.QUANTITIES_PROMPT,
        input_json=source.model_dump_json(),
        output_type=_Quantities,
        client=client,
        settings=settings,
        process_output=lambda parsed: process_quantities(source, parsed),
        on_call=on_call,
    )


class _ClaimInput(_QuantityInput):
    quantities: dict[str, reported.Quantity]
    citations: list[int]


class _Claims(BaseModel):
    claims: list[claims.Claim[str]]


def _partition_connected(
    extracted: Sequence[claims.Claim[str]],
) -> tuple[list[claims.Claim[str]], list[claims.Claim[str]]]:
    """Separate retained and pruned claims in extraction order."""
    roots = {claim.subject.id for claim in extracted if claim.quantities or claim.subject.citations}
    retained = claims.connected_subject_ids(extracted, roots)
    kept: list[claims.Claim[str]] = []
    pruned: list[claims.Claim[str]] = []
    for claim in extracted:
        (kept if claim.subject.id in retained else pruned).append(claim)
    return kept, pruned


def process_claims(
    source: _ClaimInput, parsed: _Claims
) -> tuple[list[claims.Claim[reported.Quantity]], list[claims.Claim[str]]]:
    """Validate references, retain eligible subjects, and resolve measurements."""
    subjects = {claim.subject.id for claim in parsed.claims}
    if len(subjects) != len(parsed.claims):
        raise ModelOutputError("The claims model returned duplicate subject IDs.")
    allowed_citations = set(source.citations)
    for claim in parsed.claims:
        for reference in claim.quantities:
            if reference not in source.quantities:
                raise ModelOutputError(f"The claims model referenced an unknown quantity: {reference!r}")
        for proposition in claim.propositions:
            for reference in claims.subject_references(proposition):
                if reference not in subjects:
                    raise ModelOutputError(f"The claims model referenced an unknown subject: {reference!r}")
        unknown = set(claim.subject.citations) - allowed_citations
        if unknown:
            raise ModelOutputError(f"The claims model referenced unknown circular citations: {sorted(unknown)}")
    kept, pruned = _partition_connected(parsed.claims)
    resolved = [
        claims.Claim[reported.Quantity](
            subject=claim.subject,
            propositions=claim.propositions,
            quantities=[source.quantities[reference] for reference in claim.quantities],
        )
        for claim in kept
    ]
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
) -> list[claims.Claim[reported.Quantity]]:
    """Extract claims in one model invocation.

    Args:
        segments: Ordered, classified circular segments.
        quantities: Quantities extracted from the circular.
        citations: Allowed GCN IDs extracted from the circular body.
        circularId: Circular number.
        subject: Circular subject.
        date: Circular publication date.
        submitter: Circular submitter.
        client: Connection URL and API key.
        settings: Model request parameters.
        on_call: Optional summary callback. Callback exceptions propagate.

    Returns:
        Claims with validated measurement and subject references.

    Raises:
        ValueError: Input is invalid.
        ModelOutputError: The response is absent, incomplete, violates the
            schema, or contains an unknown reference.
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
        instructions=prompts.CLAIMS_PROMPT,
        input_json=source.model_dump_json(),
        output_type=_Claims,
        client=client,
        settings=settings,
        process_output=lambda parsed: process_claims(source, parsed),
        on_call=on_call,
    )
    for claim in pruned:
        logger.debug(
            "Circular %s: pruned claim %s with no connection to " "a subject with quantities or citations.",
            circularId,
            claim.subject.id,
        )
    return resolved
