"""NASA GCN Circular models and utilities."""

from datetime import datetime
from datetime import timedelta
from datetime import UTC
import logging
from typing import Annotated, Any, Callable, Self
from urllib.error import HTTPError
from urllib.request import urlopen

from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field
from pydantic import StrictInt

from . import llm
from . import reported
from ._repr import Pretty
from .citations import extract_citations
from .claims import Claim
from .config import RequestSettings
from .link import extract_emails
from .link import extract_urls
from .segmenter import AnnotatedLine
from .segmenter import Line
from .segmenter import Segment

logger = logging.getLogger(__name__)


MAX_QUANTITY_TABLE_LINES = 25
GCN_CIRCULARS_URL = "https://gcn.nasa.gov/circulars"
GCN_DOWNLOAD_TIMEOUT = 10


class Circular(Pretty, BaseModel):
    """Data from a NASA GCN circular and methods to access it."""

    model_config = ConfigDict(extra="allow")

    # there is a reason for the camelCase here: this is how the GCN itself annotates
    # circulars and why we are taking an exception on Python snake_case.
    circularId: Annotated[StrictInt, Field(ge=0)]
    """The circular's GCN number."""

    subject: str
    """The circular's subject line."""

    createdOn: StrictInt
    """Publication time in milliseconds since the Unix epoch."""

    submitter: str
    """The person or team who submitted the circular."""

    body: str
    """The full body text of the circular."""

    def datetime(self) -> datetime:
        """Return the publication time as a UTC datetime.

        Raises:
            OverflowError: The publication timestamp is outside the range of
                `datetime`.
        """
        return datetime(1970, 1, 1, tzinfo=UTC) + timedelta(milliseconds=self.createdOn)

    @property
    def extras(self) -> dict[str, Any]:
        """A dictionary of the circular's optional metadata."""
        return dict(self.model_extra or {})

    @property
    def eventId(self) -> str | None:
        """Return the event ID as a string, or `None` if absent or null."""
        event_id = self.extras.get("eventId")
        return str(event_id) if event_id is not None else None

    @classmethod
    def from_json(cls, payload: bytes) -> Self:
        """Parse a NASA GCN circular JSON.

        Args:
            payload: Raw JSON bytes for one GCN circular.

        Returns:
            The circular with its source metadata.

        Raises:
            pydantic.ValidationError: The payload is invalid JSON or fails
                circular validation.

        Examples:
            Load a circular from a JSON file:

            ```python
            from pathlib import Path
            from tgcn import Circular

            circular = Circular.from_json(Path("circular.json").read_bytes())
            ```
        """
        return cls.model_validate_json(payload)

    def _to_json(self) -> str:
        """Serialize this circular using the GCN JSON field names."""
        return self.model_dump_json()

    @classmethod
    def from_web(
        cls, circular_id: int, timeout: float = GCN_DOWNLOAD_TIMEOUT, *, version: int | None = None,
    ) -> Self:
        """Download and parse a GCN circular revision.

        Args:
            circular_id: The GCN number of the circular to download.
            timeout: Timeout in seconds for blocking network operations.
            version: Positive revision number. Use `None` for the latest
                revision or `1` for the original, including unedited circulars.

        Returns:
            The circular with its source metadata.

        Raises:
            OSError: The download fails or times out, including HTTP status
                errors reported by `urllib` such as 404 for a missing revision.
            http.client.HTTPException: The HTTP response is malformed or
                incomplete.
            pydantic.ValidationError: The response is invalid JSON or fails
                circular validation.
            ValueError: The version argument is invalid, or the response to a
                revision lookup identifies a different circular or archived
                revision.
        """
        if version is not None and (type(version) is not int or version < 1):
            raise ValueError("version must be a positive integer or None")

        circular_url = f"{GCN_CIRCULARS_URL}/{circular_id}"

        def download(url: str) -> Self:
            with urlopen(url, timeout=timeout) as response:
                circular = cls.from_json(response.read())
            if version is not None and circular.circularId != circular_id:
                raise ValueError(f"Expected GCN circular {circular_id}, got {circular.circularId}")
            return circular

        latest_url = f"{circular_url}.json"
        if version is None:
            return download(latest_url)

        # NASA serves only superseded revisions at numbered URLs. Unedited
        # 123.json has no version field, and 123/1.json returns 404.
        # For edited circular 46336, 46336.json serves version 2 and
        # 46336/1.json serves the original. 46336/2.json returns 404
        # while version 2 is current.
        archive_url = f"{circular_url}/{version}.json"
        try:
            archived = download(archive_url)
        except HTTPError as archive_error:
            if archive_error.code != 404:
                raise

            try:
                latest = download(latest_url)
            except Exception as latest_error:
                if isinstance(latest_error, HTTPError) and latest_error.code == 404:
                    latest_error.close()
                    raise archive_error from None
                archive_error.close()
                raise

            latest_version = latest.extras.get("version", 1)
            if type(latest_version) is not int or latest_version < version:
                raise

            archive_error.close()
            if latest_version == version:
                return latest

            # A correction may have moved this revision into the archive
            # between the two requests.
            archived = download(archive_url)

        archived_version = archived.extras.get("version")
        if type(archived_version) is not int or archived_version != version:
            raise ValueError(
                f"Expected GCN circular {circular_id} version {version}, "
                f"got version {archived_version!r}"
            )
        return archived

    def citations(self) -> list[int]:
        """Return unique cited GCN IDs from subject then body, in mention order."""
        return list(dict.fromkeys(extract_citations(self.subject) + extract_citations(self.body)))

    def urls(self) -> list[str]:
        """Return unique normalized URLs from subject then body, in mention order."""
        return list(dict.fromkeys(match.value for text in (self.subject, self.body) for match in extract_urls(text)))

    def emails(self) -> list[str]:
        """Return unique email addresses from subject then body, in mention order.
        These are not the submitter emails: for that, check the `submitter`
        attribute."""
        return list(dict.fromkeys(match.value for text in (self.subject, self.body) for match in extract_emails(text)))


def annotate_lines_responses(
    circular: Circular,
    *,
    client: llm.Client,
    settings: RequestSettings,
    on_call: Callable[[llm.Meta], None] | None = None,
) -> list[AnnotatedLine]:
    """Annotate the original body lines of a circular.

    Args:
        circular: Source circular.
        client: Connection URL and API key.
        settings: Model request parameters.
        on_call: Optional call-summary callback. Exceptions propagate.

    Returns:
        Annotated lines preserving their original order, IDs, and text.

    Raises:
        openai.APIError: The model API request fails.
        llm.ModelOutputError: The response is unusable or contains invalid
            annotations.
    """
    lines = [Line(id=index, value=value) for index, value in enumerate(circular.body.splitlines())]
    return llm.annotate_lines_responses(lines, client=client, settings=settings, on_call=on_call)


def annotate_lines_decisions(
    circular: Circular,
    *,
    client: llm.Client,
    settings: RequestSettings,
    on_call: Callable[[llm.Meta], None] | None = None,
) -> list[AnnotatedLine]:
    """Annotate the original body lines through the Decisions API.

    Args:
        circular: Source circular.
        client: Connection URL and API key.
        settings: Model request parameters.
        on_call: Optional call-summary callback. Exceptions propagate.

    Returns:
        Annotated lines preserving their original order, IDs, and text.

    Raises:
        openai.APIError: The model API request fails.
        llm.ModelOutputError: The response is unusable or does not answer every
            line question exactly once.
    """
    lines = [Line(id=index, value=value) for index, value in enumerate(circular.body.splitlines())]
    return llm.annotate_lines_decisions(lines, client=client, settings=settings, on_call=on_call)


def extract_quantities(
    circular: Circular,
    segments: list[Segment],
    *,
    client: llm.Client,
    settings: RequestSettings,
    on_call: Callable[[llm.Meta], None] | None = None,
) -> list[reported.Quantity]:
    """Extract quantities using the circular header and supplied segments.

    Tables longer than MAX_QUANTITY_TABLE_LINES are excluded from the
    model input. The supplied segments and their IDs remain unchanged.

    Args:
        circular: Source circular supplying header context.
        segments: Segments derived from this circular's annotated lines.
        client: Connection URL and API key.
        settings: Model request parameters.
        on_call: Optional call-summary callback. Exceptions propagate.

    Returns:
        Validated quantities whose tokens reference the supplied segments.

    Raises:
        OverflowError: The publication timestamp is outside the range of
            `datetime`.
        pydantic.ValidationError: The extraction input is invalid, such as
            when segments sent to the model have duplicate IDs.
        openai.APIError: The model API request fails.
        llm.ModelOutputError: The response is unusable or contains quantities
            that do not match their source text.
    """
    # Exclude large tables without renumbering the remaining segments.
    model_segments = []
    for segment in segments:
        if segment.kind == "table" and len(segment.value.splitlines()) > MAX_QUANTITY_TABLE_LINES:
            logger.warning(
                f"Circular {circular.circularId}: skipping quantity extraction "
                f"from table {segment.id} with {len(segment.value.splitlines())} "
                f"lines (limit: {MAX_QUANTITY_TABLE_LINES})."
            )
        else:
            model_segments.append(segment)
    return llm.extract_quantities(
        model_segments,
        circularId=circular.circularId,
        subject=circular.subject,
        date=circular.datetime(),
        submitter=circular.submitter,
        client=client,
        settings=settings,
        on_call=on_call,
    )


def extract_claims(
    circular: Circular,
    segments: list[Segment],
    quantities: list[reported.Quantity],
    *,
    client: llm.Client,
    settings: RequestSettings,
    on_call: Callable[[llm.Meta], None] | None = None,
) -> list[Claim[reported.Quantity]]:
    """Extract claims using the circular header, segments, and quantities.

    Args:
        circular: Source circular supplying header context.
        segments: Segments derived from this circular's annotated lines.
        quantities: Quantities extracted from the circular.
        client: Connection URL and API key.
        settings: Model request parameters.
        on_call: Optional call-summary callback. Exceptions propagate.

    Returns:
        Claims with validated measurement and subject references.

    Raises:
        OverflowError: The publication timestamp is outside the range of
            `datetime`.
        pydantic.ValidationError: The extraction input is invalid, such as
            when segments have duplicate IDs.
        openai.APIError: The model API request fails.
        llm.ModelOutputError: The response is unusable or contains invalid
            subject, measurement, or citation references.

    Notes:
        Does not support extraction from URLs.
    """
    return llm.extract_claims(
        segments,
        quantities,
        citations=circular.citations(),
        circularId=circular.circularId,
        subject=circular.subject,
        date=circular.datetime(),
        submitter=circular.submitter,
        client=client,
        settings=settings,
        on_call=on_call,
    )
