"""Claim validation, collections, and nested propositions."""

import json

import pytest
from _reported_samples import magnitude
from openai.lib._pydantic import to_strict_json_schema
from pydantic import ValidationError

from gcn_circular_parser import claims, llm, reported


def test_subject_citations_preserve_first_seen_order_without_duplicates():
    subject = claims.Subject(id="source", citations=[456, 123, 456])

    assert subject.citations == (456, 123)


@pytest.mark.parametrize(
    "model, field",
    [
        (claims.Subject(id="source"), "id"),
        (claims.Class(name="grb"), "name"),
        (claims.Relation(kind="host", to="source"), "to"),
        (claims.Not(proposition=claims.Class(name="grb")), "proposition"),
        (claims.Assertion(proposition=claims.Class(name="grb")), "qualifier"),
        (claims.Claim[str](subject=claims.Subject(id="source"), assertions=[]), "subject"),
    ],
)
def test_claim_models_reject_field_reassignment(model, field):
    """Subjects, claims, and every proposition reject field reassignment."""
    with pytest.raises(ValidationError, match="frozen"):
        setattr(model, field, getattr(model, field))


@pytest.mark.parametrize("field", ["aliases", "citations", "assertions", "quantities"])
def test_claim_collections_do_not_retain_input_lists(field):
    """Changing a supplied list cannot change a validated collection."""
    values = {
        "aliases": ["GRB example"],
        "citations": [123],
        "assertions": [claims.Assertion(proposition=claims.Class(name="grb"))],
        "quantities": ["q.example"],
    }
    supplied = values[field]
    if field in {"aliases", "citations"}:
        model = claims.Subject(id="source", **{field: supplied})
    else:
        fields = {"subject": claims.Subject(id="source"), "assertions": [], field: supplied}
        model = claims.Claim[str](**fields)
    expected = tuple(supplied)

    supplied.clear()

    assert getattr(model, field) == expected


@pytest.mark.parametrize("field", ["aliases", "citations", "assertions", "quantities"])
def test_claim_collections_reject_item_mutation(field):
    """Claim collections support neither item assignment nor append."""
    claim = claims.Claim[str](
        subject=claims.Subject(id="source", aliases=["GRB example"], citations=[123]),
        assertions=[claims.Assertion(proposition=claims.Not(proposition=claims.Relation(kind="host", to="source")))],
        quantities=["q.example"],
    )
    owner = claim.subject if field in {"aliases", "citations"} else claim
    collection = getattr(owner, field)

    with pytest.raises(TypeError):
        collection[0] = collection[0]
    with pytest.raises(AttributeError):
        collection.append(collection[0])


@pytest.mark.parametrize("count", [0, 1, 3])
def test_claim_json_arrays_validate_and_serialize(count):
    """Extraction accepts arrays of varying lengths and returns JSON arrays."""
    payload = {
        "subject": {"id": "source", "aliases": ["GRB example"] * count, "citations": list(range(1, count + 1))},
        "assertions": [{"proposition": {"kind": "class", "name": "grb"}, "qualifier": "asserted"}] * count,
        "quantities": ["q.example"] * count,
    }

    (claim,) = llm._Claims.model_validate_json(json.dumps({"claims": [payload]})).claims

    assert isinstance(claim.subject.aliases, tuple)
    assert isinstance(claim.subject.citations, tuple)
    assert isinstance(claim.assertions, tuple)
    assert isinstance(claim.quantities, tuple)
    assert json.loads(claim.model_dump_json()) == payload
    assert claim.model_dump(mode="json") == payload


def test_extraction_schema_keeps_variable_length_arrays():
    """The structured-output schema describes collections with array items."""
    schema = to_strict_json_schema(llm._Claims)
    claim_schema = schema["$defs"][schema["properties"]["claims"]["items"]["$ref"].split("/")[-1]]
    subject_schema = schema["$defs"][claim_schema["properties"]["subject"]["$ref"].split("/")[-1]]

    for owner, field in (
        (subject_schema, "aliases"),
        (subject_schema, "citations"),
        (claim_schema, "assertions"),
        (claim_schema, "quantities"),
    ):
        collection = owner["properties"][field]
        assert collection["type"] == "array"
        assert "items" in collection
        assert not {"prefixItems", "minItems", "maxItems"} & collection.keys()


def test_claim_defaults_are_empty_tuples():
    """Omitted aliases, citations, and quantities remain empty."""
    claim = claims.Claim[str](subject=claims.Subject(id="source"), assertions=[])

    assert claim.subject.aliases == ()
    assert claim.subject.citations == ()
    assert claim.assertions == ()
    assert claim.quantities == ()


def test_claim_assertions_remain_required():
    """An empty assertion sequence must still be supplied explicitly."""
    with pytest.raises(ValidationError, match="assertions"):
        claims.Claim[str](subject=claims.Subject(id="source"))


def test_claims_keep_reported_quantities_mutable():
    """Freezing a claim does not freeze its reported extraction quantities."""
    quantity = magnitude(0)
    claim = claims.Claim[reported.Quantity](subject=claims.Subject(id="source"), assertions=[], quantities=[quantity])

    quantity.value.text = "21"

    assert claim.quantities[0] is quantity
    assert claim.quantities[0].value.text == "21"
