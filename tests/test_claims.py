"""Claim validation, collections, and nested statements."""

import json

from _reported_samples import magnitude
from openai.lib._pydantic import to_strict_json_schema
from pydantic import ValidationError
import pytest

from gcn_circular_parser import claims
from gcn_circular_parser import llm
from gcn_circular_parser import reported


def test_subject_citations_preserve_first_seen_order_without_duplicates():
    subject = claims.Subject(id="source", citations=[456, 123, 456])

    assert subject.citations == (456, 123)


@pytest.mark.parametrize(
    "model, field",
    [
        (claims.Subject(id="source"), "id"),
        (claims.Classification(name="grb"), "name"),
        (claims.Relation(kind="host", to="source"), "to"),
        (claims.Not(statement=claims.Classification(name="grb")), "statement"),
        (claims.Proposition(statement=claims.Classification(name="grb")), "qualifier"),
        (claims.Claim[str](subject=claims.Subject(id="source"), propositions=[]), "subject"),
    ],
)
def test_claim_models_reject_field_reassignment(model, field):
    """Subjects, claims, and every statement reject field reassignment."""
    with pytest.raises(ValidationError, match="frozen"):
        setattr(model, field, getattr(model, field))


@pytest.mark.parametrize("field", ["aliases", "citations", "propositions", "quantities"])
def test_claim_collections_do_not_retain_input_lists(field):
    """Changing a supplied list cannot change a validated collection."""
    values = {
        "aliases": ["GRB example"],
        "citations": [123],
        "propositions": [claims.Proposition(statement=claims.Classification(name="grb"))],
        "quantities": ["q.example"],
    }
    supplied = values[field]
    if field in {"aliases", "citations"}:
        model = claims.Subject(id="source", **{field: supplied})
    else:
        fields = {"subject": claims.Subject(id="source"), "propositions": [], field: supplied}
        model = claims.Claim[str](**fields)
    expected = tuple(supplied)

    supplied.clear()

    assert getattr(model, field) == expected


@pytest.mark.parametrize("field", ["aliases", "citations", "propositions", "quantities"])
def test_claim_collections_reject_item_mutation(field):
    """Claim collections support neither item assignment nor append."""
    claim = claims.Claim[str](
        subject=claims.Subject(id="source", aliases=["GRB example"], citations=[123]),
        propositions=[claims.Proposition(statement=claims.Not(statement=claims.Relation(kind="host", to="source")))],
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
        "propositions": [{"statement": {"kind": "class", "name": "grb"}, "qualifier": "asserted"}] * count,
        "quantities": ["q.example"] * count,
    }

    (claim,) = llm._Claims.model_validate_json(json.dumps({"claims": [payload]})).claims

    assert isinstance(claim.subject.aliases, tuple)
    assert isinstance(claim.subject.citations, tuple)
    assert isinstance(claim.propositions, tuple)
    assert isinstance(claim.quantities, tuple)
    assert json.loads(claim.model_dump_json()) == payload
    assert claim.model_dump(mode="json") == payload


def test_extraction_schema_keeps_variable_length_arrays():
    """The structured-output schema describes collections with array items."""
    schema = to_strict_json_schema(llm._Claims)
    claim_schema = schema["$defs"][schema["properties"]["claims"]["items"]["$ref"].split("/")[-1]]
    subject_schema = claim_schema["properties"]["subject"]
    if "$ref" in subject_schema:
        subject_schema = schema["$defs"][subject_schema["$ref"].rsplit("/", 1)[-1]]

    for owner, field in (
        (subject_schema, "aliases"),
        (subject_schema, "citations"),
        (claim_schema, "propositions"),
        (claim_schema, "quantities"),
    ):
        collection = owner["properties"][field]
        assert collection["type"] == "array"
        assert "items" in collection
        assert not {"prefixItems", "minItems", "maxItems"} & collection.keys()


def test_claim_defaults_are_empty_tuples():
    """Omitted aliases, citations, and quantities remain empty."""
    claim = claims.Claim[str](subject=claims.Subject(id="source"), propositions=[])

    assert claim.subject.aliases == ()
    assert claim.subject.citations == ()
    assert claim.propositions == ()
    assert claim.quantities == ()


def test_claim_propositions_remain_required():
    """An empty proposition sequence must still be supplied explicitly."""
    with pytest.raises(ValidationError, match="propositions"):
        claims.Claim[str](subject=claims.Subject(id="source"))


@pytest.mark.parametrize("statement", [claims.Classification(name="grb"), claims.Relation(kind="host", to="host")])
@pytest.mark.parametrize("negated", [False, True])
@pytest.mark.parametrize("qualifier", list(claims.Qualifier))
def test_proposition_json_preserves_statement_negation_and_qualifier(statement, negated, qualifier):
    """Negation and qualification are independent parts of a proposition."""
    value = claims.Not(statement=statement) if negated else statement
    proposition = claims.Proposition(statement=value, qualifier=qualifier)

    assert proposition.model_dump(mode="json") == {
        "statement": value.model_dump(mode="json"),
        "qualifier": qualifier.value,
    }


def test_proposition_and_not_require_statements_and_not_cannot_nest():
    """Both statement fields are required, and negation has one level."""
    for model in (claims.Proposition, claims.Not):
        with pytest.raises(ValidationError, match="statement"):
            model()

    with pytest.raises(ValidationError, match="statement"):
        claims.Not(statement=claims.Not(statement=claims.Classification(name="grb")))


def test_structured_output_schema_uses_proposition_and_statement_names():
    """Strict model output uses the new names without changing defaults."""
    schema = to_strict_json_schema(llm._Claims)
    definitions = schema["$defs"]

    assert "Assertion" not in definitions
    claim_properties = definitions["Claim_str_"]["properties"]
    assert claim_properties["propositions"]["items"] == {"$ref": "#/$defs/Proposition"}
    assert "assertions" not in claim_properties
    assert definitions["Proposition"]["properties"]["statement"]["anyOf"] == [
        {"$ref": "#/$defs/Classification"},
        {"$ref": "#/$defs/Relation"},
        {"$ref": "#/$defs/Not"},
    ]
    assert definitions["Proposition"]["properties"]["qualifier"]["default"] == "asserted"
    assert definitions["Not"]["properties"]["statement"]["anyOf"] == [
        {"$ref": "#/$defs/Classification"},
        {"$ref": "#/$defs/Relation"},
    ]


def test_claims_keep_reported_quantities_mutable():
    """Freezing a claim does not freeze its reported extraction quantities."""
    quantity = magnitude(0)
    claim = claims.Claim[reported.Quantity](subject=claims.Subject(id="source"), propositions=[], quantities=[quantity])

    quantity.value.text = "21"

    assert claim.quantities[0] is quantity
    assert claim.quantities[0].value.text == "21"


@pytest.mark.parametrize("kind", [claims.RelationKind.OTHER, claims.RelationKind.LOCALIZATION_COMPATIBLE])
@pytest.mark.parametrize("reciprocal", [False, True])
def test_as_graph_has_one_edge_in_each_direction(kind, reciprocal):
    """Storing the reverse proposition gives the same two navigation edges."""

    def subject(identifier, targets):
        return claims.Claim[str](
            subject=claims.Subject(id=identifier),
            propositions=[claims.Proposition(statement=claims.Relation(kind=kind, to=target)) for target in targets],
        )

    graph = claims.as_graph([subject("a", ["b"]), subject("b", ["a"] if reciprocal else [])])

    assert graph == {
        claims.Edge("a", "b", kind, claims.Qualifier.ASSERTED, False),
        claims.Edge("b", "a", kind, claims.Qualifier.ASSERTED, False),
    }


def test_as_graph_preserves_distinct_relations_between_the_same_subjects():
    """Kind, certainty, and negation distinguish edges with the same endpoints."""
    host = claims.Relation(kind="host", to="b")
    counterpart = claims.Relation(kind="counterpart", to="b")
    source = claims.Claim[str](
        subject=claims.Subject(id="a"),
        propositions=[
            claims.Proposition(statement=host),
            claims.Proposition(statement=host, qualifier="uncertain"),
            claims.Proposition(statement=claims.Not(statement=host)),
            claims.Proposition(statement=counterpart),
        ],
    )

    assert claims.as_graph([source]) == {
        claims.Edge("a", "b", claims.RelationKind.HOST, claims.Qualifier.ASSERTED, False),
        claims.Edge("a", "b", claims.RelationKind.HOST, claims.Qualifier.UNCERTAIN, False),
        claims.Edge("a", "b", claims.RelationKind.HOST, claims.Qualifier.ASSERTED, True),
        claims.Edge("a", "b", claims.RelationKind.COUNTERPART, claims.Qualifier.ASSERTED, False),
    }


@pytest.mark.parametrize("root", ["galaxy", "burst"])
def test_connected_subject_ids_follows_host_edges_from_either_end(root):
    edge = claims.Edge("galaxy", "burst", claims.RelationKind.HOST, claims.Qualifier.ASSERTED, False)

    assert claims.connected_subject_ids({edge}, {root, "isolated"}) == {"galaxy", "burst", "isolated"}


@pytest.mark.parametrize("include_uncertain", [False, True])
@pytest.mark.parametrize("include_negated", [False, True])
def test_connected_subject_ids_filters_certainty_and_negation_independently(include_uncertain, include_negated):
    edges = {
        claims.Edge("root", f"{qualifier}-{negated}", claims.RelationKind.HOST, qualifier, negated)
        for qualifier in claims.Qualifier
        for negated in (False, True)
    }
    expected = {"root"} | {
        edge.target
        for edge in edges
        if (include_uncertain or edge.qualifier == claims.Qualifier.ASSERTED) and (include_negated or not edge.negated)
    }

    assert (
        claims.connected_subject_ids(
            edges, {"root"}, include_uncertain=include_uncertain, include_negated=include_negated
        )
        == expected
    )
