"""Schema-tolerant quantity inspection and validation."""

from dataclasses import dataclass
from dataclasses import fields
from dataclasses import is_dataclass
from decimal import Decimal
from enum import Enum
import json

from pydantic import BaseModel, TypeAdapter
from pydantic import ValidationError

from .. import central_value
from .. import match_quantities
from .. import Quantity
from gcn_circular_parser import normalized
from gcn_circular_parser import reported

from ..._display import QUANTITY_COLOR

ADAPTER = TypeAdapter(reported.Quantity)
SCHEMA = ADAPTER.json_schema()


def schema_errors(error, raw):
    """Prefer errors from the explicitly selected quantity type, when known."""
    errors = error.errors(include_url=False, include_context=False)
    if not isinstance(raw, dict) or not isinstance(raw.get("type"), str):
        return errors
    branches = {}
    for option in SCHEMA.get("anyOf", []):
        name = option.get("$ref", "").rsplit("/", 1)[-1]
        definition = SCHEMA.get("$defs", {}).get(name, {})
        tag = definition.get("properties", {}).get("type", {}).get("const")
        if isinstance(tag, str):
            branches[tag] = name
    if not branches:
        return errors
    branch = branches.get(raw["type"])
    if branch is None:
        return [{"loc": ("type",), "msg": f"Unknown quantity type {raw['type']!r}. See the current schema."}]
    # After-validators wrap branch names, e.g. function-after[check(), Magnitude].
    selected = [
        {**item, "loc": item["loc"][1:]}
        for item in errors
        if item["loc"] and (item["loc"][0] == branch or str(item["loc"][0]).rstrip("]").endswith(f", {branch}"))
    ]
    return selected or errors


def parse_json(text):
    """Parse JSON without accepting non-finite numeric constants."""

    def reject(value):
        raise ValueError(f"Invalid JSON constant: {value}")

    return json.loads(text, parse_constant=reject)


def display_value(value):
    """Convert normalized values for display without losing decimal precision."""
    if isinstance(value, BaseModel):
        return {
            "$type": type(value).__name__,
            **{name: display_value(getattr(value, name)) for name in type(value).model_fields if name != "type"},
        }
    if is_dataclass(value):
        return {
            "$type": type(value).__name__,
            **{field.name: display_value(getattr(value, field.name)) for field in fields(value)},
        }
    if isinstance(value, Enum):
        return display_value(value.value)
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, dict):
        return {key: display_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [display_value(item) for item in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def differences(left, right, path="$"):
    """Return field differences, keeping missing fields distinct from null."""
    if type(left) is not type(right):
        return [{"path": path, "kind": "changed", "before": left, "after": right}]
    if isinstance(left, dict):
        result = []
        for key in sorted(left.keys() | right.keys()):
            child = f"{path}[{json.dumps(key)}]"
            if key not in left:
                result.append({"path": child, "kind": "added", "after": right[key]})
            elif key not in right:
                result.append({"path": child, "kind": "removed", "before": left[key]})
            else:
                result.extend(differences(left[key], right[key], child))
        return result
    if isinstance(left, list):
        result = []
        for index in range(max(len(left), len(right))):
            child = f"{path}[{index}]"
            if index >= len(left):
                result.append({"path": child, "kind": "added", "after": right[index]})
            elif index >= len(right):
                result.append({"path": child, "kind": "removed", "before": left[index]})
            else:
                result.extend(differences(left[index], right[index], child))
        return result
    return [] if left == right else [{"path": path, "kind": "changed", "before": left, "after": right}]


def tokens(value, path="$"):
    """Yield raw source tokens with paths, even in outdated quantity schemas."""
    if isinstance(value, dict):
        if "text" in value and "segment_id" in value:
            yield path, value["text"], value["segment_id"]
        for key, item in value.items():
            yield from tokens(item, f"{path}.{key}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from tokens(item, f"{path}[{index}]")


def segment_map(segments):
    """Return usable source segments, or explain why references are ambiguous."""
    if not isinstance(segments, list):
        raise ValueError("Source segments must be a list.")
    result = {}
    for segment in segments:
        if not isinstance(segment, dict):
            raise ValueError("Each source segment must be an object.")
        identifier = segment.get("id")
        if type(identifier) is not int or identifier < 0 or not isinstance(segment.get("value"), str):
            raise ValueError("Each segment needs a non-negative integer id and text value.")
        if identifier in result:
            raise ValueError(f"Duplicate source segment ID {identifier}.")
        result[identifier] = segment["value"]
    return result


@dataclass
class InspectedQuantity:
    """Raw annotation and its derived interpretation, kept together."""

    raw: object
    type: str | None
    normalized: normalized.Quantity | None
    diagnostics: list[dict]


@dataclass
class Inspection:
    """All quantities and diagnostics for one side of a comparison."""

    items: list[InspectedQuantity]
    diagnostics: list[dict]

    @property
    def valid(self) -> bool:
        return not any(item["level"] == "error" for item in self.diagnostics)


@dataclass
class Comparison:
    label: Inspection
    prediction: Inspection
    rows: list[dict]


def inspect_quantities(raw, segments, reference_year) -> Inspection:
    """Validate all quantities and provide optional normalized comparisons."""
    diagnostics = []
    items = []

    def issue(path, message, level="error"):
        diagnostics.append({"path": path, "message": message, "level": level})

    try:
        sources = segment_map(segments)
    except ValueError as error:
        sources = {}
        issue("segments", str(error))
    if not isinstance(raw, list):
        issue("quantities", "Expected a quantity list; null is not an empty annotation.")
        return Inspection([], diagnostics)

    for index, item in enumerate(raw):
        path = f"quantities[{index}]"
        value = None
        start = len(diagnostics)
        quantity_type = item.get("type") if isinstance(item, dict) else None
        for token_path, text, identifier in tokens(item, path):
            if type(identifier) is not int or identifier not in sources:
                issue(f"{token_path}.segment_id", f"Unknown source segment {identifier!r}.")
            elif not isinstance(text, str) or not text or text not in sources[identifier]:
                issue(f"{token_path}.text", "Token must occur verbatim in its referenced segment.")
        try:
            parsed = ADAPTER.validate_python(item)
        except ValidationError as error:
            for detail in schema_errors(error, item):
                location = ".".join(map(str, detail["loc"]))
                issue(f"{path}.{location}" if location else path, detail["msg"])
        else:
            quantity_type = parsed.type
            try:
                value = normalized.normalize(parsed, reference_year=reference_year)
                hash(central_value(value))
            except Exception as error:
                # Normalizer regressions must not prevent annotation repairs.
                value = None
                issue(path, f"Normalization unavailable: {type(error).__name__}: {error}", "warning")
        items.append(InspectedQuantity(item, quantity_type, value, diagnostics[start:]))
    return Inspection(items, diagnostics)


def compare_inspections(left: Inspection, right: Inspection) -> Comparison:
    """Match already inspected quantities without parsing them again."""
    offset = len(left.items)
    quantities = [
        Quantity(index + base, source, 0, item.type, item.normalized)
        for source, inspection, base in (("label", left, 0), ("prediction", right, offset))
        for index, item in enumerate(inspection.items)
        if item.normalized is not None
    ]
    result = match_quantities(quantities)
    rows = []
    used_labels, used_predictions = set(), set()
    for pair in result.pairs:
        if pair.ambiguous:
            continue
        li, pi = pair.label_id, pair.prediction_id - offset
        used_labels.add(li)
        used_predictions.add(pi)
        rows.append(
            {
                "state": "exact" if pair.match_rule == "full" else "central",
                "labels": [li],
                "predictions": [pi],
                "differences": differences(left.items[li].raw, right.items[pi].raw),
            }
        )
    for group in result.ambiguous_groups:
        predictions = [identifier - offset for identifier in group.prediction_ids]
        used_labels.update(group.label_ids)
        used_predictions.update(predictions)
        rows.append(
            {
                "state": "ambiguous",
                "labels": group.label_ids,
                "predictions": predictions,
                "differences": [],
            }
        )
    for side, inspection, used in (("label", left, used_labels), ("prediction", right, used_predictions)):
        for index, item in enumerate(inspection.items):
            if index not in used:
                rows.append(
                    {
                        "state": f"{side} only" if item.normalized is not None else f"{side} unavailable",
                        "labels": [index] if side == "label" else [],
                        "predictions": [index] if side == "prediction" else [],
                        "differences": [],
                    }
                )
    return Comparison(left, right, rows)


def compare(label, prediction, reference_year=2026) -> Comparison:
    """Inspect both records once and compare their quantities."""
    label, prediction = label or {}, prediction or {}
    return compare_inspections(
        inspect_quantities(label.get("quantities"), label.get("segments"), reference_year),
        inspect_quantities(prediction.get("quantities"), prediction.get("segments"), reference_year),
    )


def formatted_differences(left, right):
    """Format difference values in Python, preserving large integers."""
    return [
        {
            "path": item["path"],
            "kind": item["kind"],
            **{
                key + "_text": json.dumps(item[key], ensure_ascii=False, indent=2)
                for key in ("before", "after")
                if key in item
            },
        }
        for item in differences(left, right)
    ]


def comparison_row_payload(comparison: Comparison, row: dict) -> dict:
    """Add display-ready differences to one comparison row."""
    result = {
        **row,
        "reported_differences": None,
        "normalized_differences": None,
    }
    if len(row["labels"]) != 1 or len(row["predictions"]) != 1:
        return result
    left = comparison.label.items[row["labels"][0]]
    right = comparison.prediction.items[row["predictions"][0]]
    result["reported_differences"] = formatted_differences(left.raw, right.raw)
    if left.normalized is not None and right.normalized is not None:
        result["normalized_differences"] = formatted_differences(
            display_value(left.normalized),
            display_value(right.normalized),
        )
    return result


def to_payload(value):
    """Serialize review results at the HTTP boundary."""
    if isinstance(value, InspectedQuantity):
        return {
            "raw": value.raw,
            "text": json.dumps(value.raw, ensure_ascii=False, indent=2),
            "type": value.type,
            "color": QUANTITY_COLOR.get(value.type),
            "normalized": display_value(value.normalized),
            "diagnostics": value.diagnostics,
        }
    if isinstance(value, Inspection):
        return {
            "items": [to_payload(item) for item in value.items],
            "diagnostics": value.diagnostics,
            "valid": value.valid,
        }
    if isinstance(value, Comparison):
        return {
            "label": to_payload(value.label),
            "prediction": to_payload(value.prediction),
            "rows": [comparison_row_payload(value, row) for row in value.rows],
        }
    if isinstance(value, dict):
        return {key: to_payload(item) for key, item in value.items()}
    if isinstance(value, list):
        return [to_payload(item) for item in value]
    return value
