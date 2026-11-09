"""Source records for collection and benchmark selection tests."""

import json

from gcn_circular_parser import Circular


def circular_record(identifier: int, **overrides) -> dict:
    """Return a valid GCN record with optional source-field overrides."""
    record = {
        "circularId": identifier,
        "body": str(identifier),
        "createdOn": identifier * 1000,
        "eventId": str(identifier),
        "submitter": "submitter",
        "subject": "Subject",
    }
    record.update(overrides)
    return record


def circular_from_record(record: dict) -> Circular:
    """Parse a test record through the public GCN JSON entry point."""
    return Circular.from_json(json.dumps(record).encode())


def sample_records() -> list[dict]:
    """Return a small corpus with duplicate bodies and repeated metadata."""
    records = [
        circular_record(1, body="one", eventId="a", submitter="x", subject="First"),
        circular_record(2, body="two", eventId="b", submitter="x"),
        circular_record(3, body="one", eventId="c", submitter="y"),
        circular_record(4, body="four", eventId="a", submitter="y"),
        circular_record(5, body="five", eventId="d", submitter="z"),
    ]
    return records
