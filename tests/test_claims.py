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


def test_relation_pairs_filter_uncertainty_without_excluding_negation():
    """Asserted negated relations still yield edges in both directions."""
    uncertain = claims.Proposition(
        statement=claims.Relation(kind="other", to="uncertain"), qualifier=claims.Qualifier.UNCERTAIN
    )
    negated = claims.Proposition(statement=claims.Not(statement=claims.Relation(kind="host", to="negated")))
    source = claims.Claim[str](subject=claims.Subject(id="source"), propositions=(uncertain, negated))

    assert list(claims.relation_pairs([source])) == [
        ("source", "uncertain"),
        ("uncertain", "source"),
        ("source", "negated"),
        ("negated", "source"),
    ]
    assert list(claims.relation_pairs([source], include_uncertain=False)) == [
        ("source", "negated"),
        ("negated", "source"),
    ]


def test_connected_subject_ids_forwards_uncertainty_option():
    """The default graph includes uncertain edges; a restricted graph does not."""
    uncertain = claims.Proposition(
        statement=claims.Relation(kind="other", to="target"), qualifier=claims.Qualifier.UNCERTAIN
    )
    source = claims.Claim[str](subject=claims.Subject(id="source"), propositions=(uncertain,))
    target = claims.Claim[str](subject=claims.Subject(id="target"), propositions=())

    assert claims.connected_subject_ids([source, target], {"source"}) == {"source", "target"}
    assert claims.connected_subject_ids([source, target], {"source"}, include_uncertain=False) == {"source"}


@pytest.mark.parametrize("include_uncertain", [False, True])
@pytest.mark.parametrize("include_negated", [False, True])
def test_relation_pairs_filter_certainty_and_negation_independently(include_uncertain, include_negated):
    """Each option removes only the edges it excludes."""
    propositions = [
        claims.Proposition(
            statement=(
                claims.Not(statement=claims.Relation(kind="other", to=f"{qualifier.value}-{negated}"))
                if negated
                else claims.Relation(kind="other", to=f"{qualifier.value}-{negated}")
            ),
            qualifier=qualifier,
        )
        for qualifier in claims.Qualifier
        for negated in (False, True)
    ]
    source = claims.Claim[str](subject=claims.Subject(id="source"), propositions=propositions)
    expected = [
        edge
        for qualifier in claims.Qualifier
        for negated in (False, True)
        if (include_uncertain or qualifier == claims.Qualifier.ASSERTED) and (include_negated or not negated)
        for edge in [
            ("source", f"{qualifier.value}-{negated}"),
            (f"{qualifier.value}-{negated}", "source"),
        ]
    ]

    result = claims.relation_pairs([source], include_uncertain=include_uncertain, include_negated=include_negated)
    assert list(result) == expected


def test_connected_subject_ids_excludes_negated_edges_when_requested():
    """Connectivity forwards negation control and keeps isolated roots."""
    source = claims.Claim[str](
        subject=claims.Subject(id="source"),
        propositions=(claims.Proposition(statement=claims.Not(statement=claims.Relation(kind="other", to="target"))),),
    )
    target = claims.Claim[str](subject=claims.Subject(id="target"), propositions=())

    assert claims.connected_subject_ids([source, target], {"source"}) == {"source", "target"}
    assert claims.connected_subject_ids([source, target], {"source"}, include_negated=False) == {"source"}
