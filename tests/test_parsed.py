"""Subject selection through the claim graph."""

from dataclasses import FrozenInstanceError
from dataclasses import replace

from _reported_samples import event_duration
from _reported_samples import event_time
from _reported_samples import fluence
from _reported_samples import flux
from _reported_samples import localization
from _reported_samples import magnitude
from _reported_samples import radio_flux
from _reported_samples import redshift
import pytest

from gcn_circular_parser import claims
from gcn_circular_parser import normalized
from gcn_circular_parser.instruments import Instrument
from gcn_circular_parser.parser import Parsed
from gcn_circular_parser.segmenter import Segment

DIRECTED_VIEWS = {
    "counterparts": claims.RelationKind.COUNTERPART,
    "hosts": claims.RelationKind.HOST,
}
RELATION_VIEWS = {
    **DIRECTED_VIEWS,
    "localization_compatible": claims.RelationKind.LOCALIZATION_COMPATIBLE,
}


def claim(identifier, *targets, aliases=None, citations=(), propositions=None, quantities=()):
    return claims.Claim[normalized.Quantity](
        subject=claims.Subject(
            id=identifier, aliases=[f"Alias {identifier}"] if aliases is None else aliases, citations=citations
        ),
        propositions=(
            [claims.Proposition(statement=claims.Relation(kind="counterpart", to=target)) for target in targets]
            if propositions is None
            else propositions
        ),
        quantities=quantities,
    )


def photometry(*instruments, upper_limit=False):
    reported = magnitude(0, is_upper_limit=upper_limit)
    reported.instruments = list(instruments)
    return normalized.normalize(reported)


def localization_link(target, *, qualifier="asserted", negated=False):
    relation = claims.Relation(kind="localization_compatible", to=target)
    statement = claims.Not(statement=relation) if negated else relation
    return claims.Proposition(statement=statement, qualifier=qualifier)


@pytest.mark.parametrize("qualifier", list(claims.Qualifier))
@pytest.mark.parametrize("negated", [False, True])
def test_classified_excludes_negation_regardless_of_qualifier(qualifier, negated):
    """Positive classifications match regardless of uncertainty."""
    statement = claims.Classification(name=claims.SciClass.LONG_GRB)
    if negated:
        statement = claims.Not(statement=statement)
    source = claim("a", propositions=(claims.Proposition(statement=statement, qualifier=qualifier),))

    assert Parsed([source]).classified("long_grb").view == (() if negated else (source,))


@pytest.mark.parametrize(
    "subtype, superclass",
    [
        ("short_grb", "grb"),
        ("long_grb", "grb"),
        ("ultralong_grb", "grb"),
        ("type_i_grb", "grb"),
        ("type_ii_grb", "grb"),
        ("ultralong_grb", "long_grb"),
        ("supernova_type_ia", "supernova"),
        ("supernova_type_ibc", "supernova"),
        ("supernova_type_ii", "supernova"),
        ("astrophysical_neutrino", "neutrino_event"),
    ],
)
def test_classified_selects_subtypes(subtype, superclass):
    """A superclass query selects claims that assert a subtype."""
    proposition = claims.Proposition(statement=claims.Classification(name=subtype))
    source = claim("source", propositions=(proposition,))

    assert Parsed([source]).classified(claims.SciClass(superclass)).view == (source,)


def test_classified_negated_subtype_does_not_match_superclass():
    """Rejecting a subtype leaves the superclass open."""
    rejected = claims.Not(statement=claims.Classification(name=claims.SciClass.LONG_GRB))
    source = claim("source", propositions=(claims.Proposition(statement=rejected),))

    assert not Parsed([source]).classified(claims.SciClass.GRB, include_negated=True)


def test_classified_superclass_navigates_to_matching_counterpart():
    """A GRB query reaches only the long burst's counterpart."""
    classification = claims.Proposition(statement=claims.Classification(name=claims.SciClass.LONG_GRB))
    burst = claim("burst", propositions=(classification,))
    counterpart = claim("counterpart", "burst")
    parsed = Parsed([burst, counterpart, claim("other"), claim("other-counterpart", "other")])

    assert parsed.classified(claims.SciClass.GRB).counterparts().view == (counterpart,)


def test_classified_selects_only_matching_claims_in_order():
    """Connected subjects are excluded unless their own claim matches."""
    first = claim("a", "b")
    second = claim("c")
    classification = claims.Proposition(statement=claims.Classification(name=claims.SciClass.LONG_GRB))
    first = first.model_copy(update={"propositions": (*first.propositions, classification, classification)})
    second = second.model_copy(update={"propositions": (*second.propositions, classification)})
    b = claim("b")
    d = claim("d", "c")
    e = claim("e", "d")
    parsed = Parsed([e, first, claim("unrelated"), b, second, d])

    result = parsed.classified(claims.SciClass.LONG_GRB)

    assert result.view == (first, second)
    assert len(parsed.view) == 6


@pytest.mark.parametrize("empty", [False, True])
def test_classified_returns_empty_when_no_classification_matches(empty):
    """Other classifications and relations do not select roots."""
    source = claim("a", "b")
    classification = claims.Proposition(statement=claims.Classification(name=claims.SciClass.STAR))
    source = source.model_copy(update={"propositions": (*source.propositions, classification)})
    parsed = Parsed([] if empty else [source, claim("b")])

    assert parsed.classified(claims.SciClass.LONG_GRB).view == ()


@pytest.mark.parametrize("kind", list(claims.RelationKind))
@pytest.mark.parametrize("qualifier", list(claims.Qualifier))
@pytest.mark.parametrize("negated", [False, True])
def test_role_navigation_excludes_negation_regardless_of_qualifier(kind, qualifier, negated):
    """Only non-negated relations match, regardless of qualification."""
    target = claim("target")
    statement = claims.Relation(kind=kind, to="target")
    if negated:
        statement = claims.Not(statement=statement)
    source = claim("source", propositions=(claims.Proposition(statement=statement, qualifier=qualifier),))
    parsed = Parsed([target, source]).subject("target")

    for view, relation_kind in RELATION_VIEWS.items():
        expected = (source,) if kind == relation_kind and not negated else ()
        assert getattr(parsed, view)().view == expected


def test_relation_views_select_mixed_claims_without_removing_negated_propositions():
    """A negated host relation does not prevent a positive counterpart match."""
    source = claim("source", "target")
    negation = claims.Proposition(statement=claims.Not(statement=claims.Relation(kind="host", to="target")))
    source = source.model_copy(update={"propositions": (negation, *source.propositions)})
    parsed = Parsed([source, claim("target")]).subject("target")

    assert parsed.counterparts().view == (source,)
    assert parsed.hosts().view == ()
    assert parsed.counterparts().view[0] is source
    assert parsed.counterparts().view[0].propositions == source.propositions
    assert len(source.propositions) == 2


@pytest.mark.parametrize("view, kind", RELATION_VIEWS.items())
def test_relation_views_preserve_claims_once_in_order(view, kind):
    """Navigation retrieves complete claims once despite repeated relations."""
    proposition = claims.Proposition(statement=claims.Relation(kind=kind, to="target"))
    first, second = (
        claim(
            identifier,
            propositions=(proposition, proposition),
            quantities=[photometry(Instrument.SWIFT_BAT)],
            citations=[123],
        )
        for identifier in ("first", "second")
    )
    parsed = Parsed([second, claim("target"), first])

    selected = getattr(parsed.subject("target"), view)()

    assert selected is not parsed
    assert len(selected.view) == 2
    assert selected.view[0] is second
    assert selected.view[1] is first
    assert len(parsed.view) == 3


@pytest.mark.parametrize("view", RELATION_VIEWS)
@pytest.mark.parametrize("empty", [False, True])
def test_relation_views_return_empty_without_relations(view, empty):
    """Classifications alone provide no destinations."""
    source = claim(
        "a", propositions=(claims.Proposition(statement=claims.Classification(name=claims.SciClass.LONG_GRB)),)
    )
    parsed = Parsed([] if empty else [source])

    assert getattr(parsed, view)().view == ()


def test_classified_counterparts_and_their_hosts():
    """Selection and role navigation compose without losing context."""
    burst = claim(
        "burst", propositions=(claims.Proposition(statement=claims.Classification(name=claims.SciClass.LONG_GRB)),)
    )
    optical = claim("optical", "burst", quantities=(photometry(Instrument.SWIFT_BAT),))
    host = claim("host", propositions=(claims.Proposition(statement=claims.Relation(kind="host", to="optical")),))
    parsed = Parsed([burst, optical, host])

    assert parsed.classified(claims.SciClass.LONG_GRB).counterparts().view == (optical,)
    assert parsed.subject("burst").counterparts().hosts().view == (host,)


def test_classified_extracts_magnitudes_from_selected_subjects():
    measurement = photometry()
    burst = claim(
        "burst",
        propositions=[claims.Proposition(statement=claims.Classification(name=claims.SciClass.LONG_GRB))],
        quantities=[normalized.normalize(redshift(0)), measurement],
    )
    optical = claim("optical", "burst", quantities=(photometry(),))
    parsed = Parsed([burst, optical])

    assert parsed.classified(claims.SciClass.LONG_GRB).magnitudes == [measurement]
    assert parsed.classified(claims.SciClass.LONG_GRB).counterparts().magnitudes == list(optical.quantities)


@pytest.mark.parametrize("view, kind", DIRECTED_VIEWS.items())
def test_classified_before_navigation_selects_roots_after_navigation_selects_destinations(view, kind):
    """Classification filters the current claim, not connected claims."""
    burst = claim(
        "burst", propositions=(claims.Proposition(statement=claims.Classification(name=claims.SciClass.LONG_GRB)),)
    )
    related = claim("related", propositions=(claims.Proposition(statement=claims.Relation(kind=kind, to="burst")),))
    parsed = Parsed([burst, related])

    assert getattr(parsed.classified(claims.SciClass.LONG_GRB), view)().view == (related,)
    assert getattr(parsed, view)().classified(claims.SciClass.LONG_GRB).view == ()


def test_hidden_exact_id_still_takes_precedence_over_alias():
    """Filtering out an exact match does not redirect a selector to an alias."""
    exact = claim("exact")
    alias = claim("alias", aliases=("exact",), quantities=(photometry(Instrument.SWIFT_BAT),))
    parsed = Parsed([exact, alias])

    assert parsed.subject("exact").magnitudes == []
    assert parsed.subject("alias").subject("exact").view == ()


@pytest.mark.parametrize("selector", ["subject", "classified"])
def test_contextual_selectors_do_not_restore_an_empty_selection(selector):
    """Matching original context cannot bring excluded claims back."""
    source = claim(
        "source", propositions=(claims.Proposition(statement=claims.Classification(name=claims.SciClass.LONG_GRB)),)
    )
    parsed = Parsed([source])
    identifier = claims.SciClass.LONG_GRB if selector == "classified" else "source"

    assert getattr(parsed.subject("missing"), selector)(identifier).view == ()


def test_constructing_parsed_from_visible_claims_starts_a_new_context():
    """Explicit reconstruction limits future selectors to the supplied claims."""
    burst = claim("burst")
    optical = claim("optical", "burst", quantities=(photometry(),))
    view = Parsed([burst, optical]).subject("burst")

    assert view.counterparts().view == (optical,)
    assert Parsed(view.view).counterparts().view == ()


@pytest.fixture
def mixed_quantities():
    return {
        "localization": normalized.normalize(localization(0)),
        "magnitude": photometry(),
        "magnitude_limit": photometry(upper_limit=True),
        "detection": normalized.normalize(event_time(0)),
        "redshift": normalized.normalize(redshift(0)),
        "he_flux": normalized.normalize(flux(0)),
        "flux_limit": normalized.normalize(flux(0, kind="upper_limit")),
        "he_fluence": normalized.normalize(fluence(0)),
        "radio_flux": normalized.normalize(radio_flux()),
        "radio_limit": normalized.normalize(radio_flux(kind="upper_limit")),
        "t90": normalized.normalize(event_duration(0)),
        "t50": normalized.normalize(event_duration(0, definition="t50")),
    }


@pytest.mark.parametrize(
    "accessor, names",
    [
        ("localizations", ["localization"]),
        ("magnitudes", ["magnitude", "magnitude_limit"]),
        ("detections", ["detection"]),
        ("redshifts", ["redshift"]),
        ("he_fluxes", ["he_flux", "flux_limit"]),
        ("he_fluences", ["he_fluence"]),
        ("radio_fluxes", ["radio_flux", "radio_limit"]),
        ("durations", ["t90", "t50"]),
    ],
)
def test_quantity_extractors_preserve_matching_objects_and_order(mixed_quantities, accessor, names):
    """Properties retain repeated measurements and upper-limit wrappers."""
    first = claim("first", quantities=tuple(mixed_quantities.values()))
    second = claim("second", quantities=tuple(reversed(first.quantities)))
    hidden = claim("hidden", quantities=first.quantities)
    parsed = Parsed([first, second], context=[first, second, hidden])

    result = getattr(parsed, accessor)
    expected = [mixed_quantities[name] for name in [*names, *reversed(names)]]

    assert isinstance(result, list)
    assert len(result) == len(expected)
    assert all(actual is original for actual, original in zip(result, expected))


@pytest.mark.parametrize(
    "accessor",
    [
        "quantities",
        "localizations",
        "magnitudes",
        "detections",
        "redshifts",
        "he_fluxes",
        "he_fluences",
        "radio_fluxes",
        "durations",
    ],
)
def test_quantity_extractors_return_empty_without_matches(mixed_quantities, accessor):
    """An empty view returns an empty list even with quantities in context."""
    hidden = claim("hidden", quantities=tuple(mixed_quantities.values()))
    assert getattr(Parsed([], context=[hidden]), accessor) == []


def test_quantity_properties_leave_claims_unchanged(mixed_quantities):
    source = claim(
        "source",
        "other",
        citations=[123],
        quantities=[mixed_quantities["redshift"], mixed_quantities["magnitude_limit"]],
    )
    unrelated = claim("other", quantities=(mixed_quantities["he_flux"],))
    empty = claim("empty")
    parsed = Parsed(view=[source, unrelated, empty])

    assert parsed.magnitudes == [mixed_quantities["magnitude_limit"]]
    assert parsed.redshifts == [mixed_quantities["redshift"]]
    assert parsed.view == (source, unrelated, empty)
    assert parsed.view[0] is source
    assert parsed.context is parsed.view


@pytest.mark.parametrize("identifier", ["a", "Alias a"])
def test_subject_selects_direct_matches_without_neighbors(identifier):
    """Direct selection retains the claim's data without following either edge direction."""
    outgoing = claim("b")
    incoming = claim("c", "a")
    source = claim("a", "b", quantities=(photometry(Instrument.SWIFT_BAT),), citations=(123,))
    parsed = Parsed([incoming, source, outgoing])

    selected = parsed.subject(identifier)

    assert selected is not parsed
    assert len(selected.view) == 1
    assert selected.view[0] is source
    assert selected.magnitudes == list(source.quantities)
    assert len(parsed.view) == 3


def test_subject_selects_all_alias_matches_in_claim_order():
    """An ambiguous alias selects each matching subject without expanding connections."""
    first = claim("a", "b", aliases=("Shared",))
    second = claim("c", aliases=("Shared",))
    parsed = Parsed([second, claim("b"), first])

    assert parsed.subject("Shared").view == (second, first)


@pytest.mark.parametrize("reverse", [False, True])
def test_subject_prefers_exact_id_over_alias(reverse):
    """An exact ID wins over a different subject's alias regardless of order."""
    exact = claim("a")
    other = claim("b", aliases=("a",))
    items = [exact, other]

    assert Parsed(items[::-1] if reverse else items).subject("a").view == (exact,)


@pytest.mark.parametrize("empty", [False, True])
def test_subject_returns_empty_when_nothing_matches(empty):
    """Missing subjects produce an empty view."""
    assert Parsed([] if empty else [claim("a")]).subject("missing").view == ()


def test_subject_can_narrow_counterparts():
    """Subject selection narrows navigation results or supplies its roots."""
    burst = claim("burst")
    counterpart = claim("counterpart", "burst")
    parsed = Parsed([burst, counterpart])

    assert parsed.subject("burst").counterparts().subject("Alias counterpart").view == (counterpart,)


def test_empty_parsed_is_falsey():
    """Empty views are false, including selections with no matches."""
    assert not Parsed([])
    assert not Parsed([claim("a")]).subject("missing")


def test_parsed_with_claims_is_truthy_without_quantities():
    """Truthiness depends on claims, even when they contain no measurements."""
    assert Parsed([claim("a")])


@pytest.mark.parametrize("view, kind", DIRECTED_VIEWS.items())
def test_role_navigation_stops_at_direct_neighbors(view, kind):
    """A connection between bursts does not mix their direct neighbors."""
    second = claim("second")
    first = claim("first", propositions=(claims.Proposition(statement=claims.Relation(kind="other", to="second")),))
    first_related, second_related = (
        claim(identifier, propositions=[claims.Proposition(statement=claims.Relation(kind=kind, to=burst.subject.id))])
        for identifier, burst in (("first_related", first), ("second_related", second))
    )
    parsed = Parsed([first, second_related, second, first_related])

    assert getattr(parsed.subject("first"), view)().view == (first_related,)
    assert getattr(parsed.subject("second"), view)().view == (second_related,)
    assert getattr(parsed.subject("first_related"), view)().view == ()


@pytest.mark.parametrize("reciprocal", [False, True])
def test_localization_compatible_round_trip(reciprocal):
    a = claim("a", propositions=[localization_link("b")])
    b = claim("b", propositions=[localization_link("a")] if reciprocal else [])
    parsed = Parsed([a, b])

    first_hop = parsed.subject("a").localization_compatible()

    assert first_hop.view == (b,)
    assert first_hop.localization_compatible().view == (a,)


def test_related_by_other_follows_a_single_stored_relation_from_either_endpoint():
    link = claims.Proposition(statement=claims.Relation(kind="other", to="star"))
    trigger = claim("trigger", propositions=[link])
    star = claim("star")
    parsed = Parsed([trigger, star, claim("counterpart", "trigger")])

    assert parsed.subject("trigger").related_by("other").view == (star,)
    assert parsed.subject("star").related_by(claims.RelationKind.OTHER).view == (trigger,)


def test_related_by_other_filters_uncertainty_and_negation_independently():
    relation = claims.Relation(kind="other", to="burst")
    candidate = claim("candidate", propositions=[claims.Proposition(statement=relation, qualifier="uncertain")])
    rejected = claim("rejected", propositions=[claims.Proposition(statement=claims.Not(statement=relation))])
    burst = Parsed([candidate, rejected, claim("burst")]).subject("burst")

    assert burst.related_by("other").view == (candidate,)
    assert burst.related_by("other", include_uncertain=False).view == ()
    assert burst.related_by("other", include_negated=True).view == (candidate, rejected)
    assert burst.related_by("other", include_uncertain=False, include_negated=True).view == (rejected,)


def test_related_by_rejects_unknown_kind():
    with pytest.raises(ValueError, match="ohter"):
        Parsed([]).related_by("ohter")


def test_localization_compatible_follows_one_hop_per_call():
    a = claim("a", propositions=[localization_link("b")])
    b = claim("b")
    c = claim("c", propositions=[localization_link("b")])
    parsed = Parsed([c, b, claim("isolated"), a])

    first_hop = parsed.subject("a").localization_compatible()

    assert first_hop.view == (b,)
    assert first_hop.localization_compatible().view == (c, a)
    assert parsed.localization_compatible().view == (c, b, a)


@pytest.mark.parametrize("root, neighbor", [("a", "b"), ("b", "a")])
def test_localization_compatible_filters_uncertain_and_negated_links_from_either_end(root, neighbor):
    link = localization_link("b", qualifier="uncertain", negated=True)
    parsed = Parsed([claim("a", propositions=[link]), claim("b")])
    selected = parsed.subject(root)

    assert selected.localization_compatible().view == ()
    assert selected.localization_compatible(include_negated=True, include_uncertain=False).view == ()
    assert selected.localization_compatible(include_negated=True).view == parsed.subject(neighbor).view


@pytest.mark.parametrize("view, kind", RELATION_VIEWS.items())
def test_navigation_keeps_empty_selection_empty(view, kind):
    proposition = claims.Proposition(statement=claims.Relation(kind=kind, to="target"))
    parsed = Parsed([claim("source", propositions=(proposition,)), claim("target")])

    assert getattr(parsed.subject("missing"), view)().view == ()


@pytest.mark.parametrize("view, kind", RELATION_VIEWS.items())
def test_navigation_restores_complete_destination_claims(view, kind):
    """Navigation retrieves complete destination claims from context."""
    root = claim("root", quantities=[photometry()])
    destination = claim(
        "destination",
        quantities=[normalized.normalize(redshift(0))],
        propositions=[claims.Proposition(statement=claims.Relation(kind=kind, to="root"))],
    )
    parsed = Parsed([root, destination])

    filtered = parsed.subject("root")
    selected = getattr(filtered, view)()

    assert selected.view == (destination,)
    assert selected.view[0] is destination
    assert filtered.view[0].quantities == root.quantities
    assert filtered.view[0].subject is root.subject
    assert selected.context is filtered.context is parsed.context
    assert parsed.view == (root, destination)
    assert selected.magnitudes == []


@pytest.mark.parametrize("field", ["view", "context"])
def test_parsed_rejects_field_reassignment(field):
    """A view rejects replacement of its claims or context."""
    parsed = Parsed([claim("source")])

    with pytest.raises(FrozenInstanceError):
        setattr(parsed, field, ())


@pytest.mark.parametrize("explicit_context", [False, True])
def test_parsed_does_not_retain_caller_lists(explicit_context):
    """Mutating supplied lists cannot alter claims or navigation context."""
    source = claim("source")
    target = claim("target", "source")
    items = [source]
    context = [source, target]
    parsed = Parsed(items, context=context) if explicit_context else Parsed(items)

    items.clear()
    context.clear()

    assert parsed.view == (source,)
    assert parsed.context == ((source, target) if explicit_context else (source,))
    if explicit_context:
        assert parsed.counterparts().view == (target,)
    else:
        assert parsed.context is parsed.view


def test_parsed_rejects_subject_ids_missing_from_context():
    """Visible claims must have a subject ID present in the context."""
    with pytest.raises(ValueError) as error:
        Parsed([claim("z"), claim("a")], context=[claim("other")])

    assert str(error.value) == "Visible subject IDs missing from context: a, z"


def test_parsed_rejects_visible_claims_with_explicit_empty_context():
    """An empty explicit context cannot back a visible subject."""
    with pytest.raises(ValueError, match="Visible subject IDs missing from context: source"):
        Parsed([claim("source")], context=[])


def test_parsed_allows_empty_view_with_nonempty_context():
    """A view can have no visible claims while retaining navigation context."""
    source = claim("source")
    parsed = Parsed([], context=[source])

    assert parsed.view == ()
    assert parsed.context == (source,)
    assert parsed.subject("source").view == ()
    assert parsed.counterparts().view == ()


def test_parsed_accepts_filtered_claim_against_complete_context():
    """Context membership compares subject IDs, not full claim contents."""
    source = claim(
        "source",
        propositions=(claims.Proposition(statement=claims.Classification(name=claims.SciClass.SN)),),
        quantities=(photometry(), normalized.normalize(redshift(0))),
    )
    filtered = source.model_copy(update={"quantities": source.quantities[:1], "propositions": ()})

    parsed = Parsed([filtered], context=[source])

    assert parsed.view == (filtered,)
    assert parsed.context == (source,)


def test_parsed_allows_repeated_visible_subject_ids():
    """One context subject ID can back multiple visible claims."""
    first = claim("source", aliases=("First",))
    second = claim("source", aliases=("Second",))
    parsed = Parsed([first, second], context=[claim("source")])

    assert parsed.view == (first, second)
    assert parsed.subject("source").view == (first, second)


@pytest.mark.parametrize(
    "make_iterable",
    [list, tuple, lambda items: (item for item in items)],
    ids=["list", "tuple", "generator"],
)
def test_parsed_accepts_list_tuple_and_generator_inputs(make_iterable):
    """Visible claims and explicit context are stored as tuples."""
    source = claim("source")
    target = claim("target")

    parsed = Parsed(make_iterable([source]), context=make_iterable([source, target]))

    assert parsed.view == (source,)
    assert parsed.context == (source, target)


def test_parsed_consumes_each_supplied_iterable_once():
    """Construction makes one pass over each iterable."""

    class OneShot:
        def __init__(self, items):
            self.items = items
            self.calls = 0

        def __iter__(self):
            self.calls += 1
            if self.calls > 1:
                raise AssertionError("iterable consumed twice")
            return iter(self.items)

    source = claim("source")
    visible = OneShot([source])
    context = OneShot([source, claim("target")])

    Parsed(visible, context=context)

    assert visible.calls == context.calls == 1


def test_parsed_reuses_visible_tuple_when_context_is_omitted():
    """The default context is the same tuple as the visible claims."""
    source = claim("source")
    parsed = Parsed(item for item in [source])

    assert parsed.view == (source,)
    assert parsed.context is parsed.view


def test_replace_and_derived_views_share_context():
    """Explicit construction works with replace and chained view operations."""
    classification = claims.Proposition(statement=claims.Classification(name=claims.SciClass.SN))
    source = claim("source", propositions=(classification,), quantities=(photometry(),))
    target = claim("target", "source")
    parsed = Parsed([source, target])

    replaced = replace(parsed, view=[source])
    filtered = parsed.classified(claims.SciClass.SN)
    navigated = filtered.counterparts()

    assert replaced.view == (source,)
    assert navigated.view == (target,)
    assert replaced.context is filtered.context is navigated.context is parsed.context


def test_parsed_keeps_identity_equality():
    """Equal claims and context do not make separate views equal."""
    source = claim("source")
    first, second = Parsed([source]), Parsed([source])

    assert first == first
    assert first != second
    assert first != first.subject("source")


@pytest.mark.parametrize("field", ["view", "context"])
def test_parsed_collections_reject_item_mutation(field):
    """Stored claim and context collections expose tuples."""
    parsed = Parsed([claim("source", "target", quantities=[photometry(Instrument.SWIFT_BAT)])])
    collection = getattr(parsed, field)

    with pytest.raises(TypeError):
        collection[0] = collection[0]
    with pytest.raises(AttributeError):
        collection.append(collection[0])


@pytest.mark.parametrize(
    "selector",
    [
        "quantities",
        "radio_fluxes",
        "localizations",
        "magnitudes",
        "detections",
        "redshifts",
        "he_fluxes",
        "he_fluences",
        "durations",
    ],
)
def test_quantity_properties_return_independent_lists(mixed_quantities, selector):
    """Editing an extracted list cannot alter the view or another result."""
    source = claim("source", quantities=tuple(mixed_quantities.values()))
    parsed = Parsed([source])
    result = getattr(parsed, selector)
    expected = result.copy()

    result.clear()

    assert getattr(parsed, selector) == expected
    assert source.quantities == tuple(mixed_quantities.values())
    assert parsed.view == (source,)


def test_quantity_properties_preserve_equal_objects_as_separate_instances():
    """Equal measurements remain separate entries with their own identity."""
    first = normalized.normalize(redshift(0))
    equal = normalized.normalize(redshift(0))
    parsed = Parsed([claim("a", quantities=(first,)), claim("b", quantities=(equal,))])

    assert first == equal and first is not equal
    assert len(parsed.quantities) == len(parsed.redshifts) == 2
    assert parsed.quantities[0] is parsed.redshifts[0] is first
    assert parsed.quantities[1] is parsed.redshifts[1] is equal


def test_quantities_keep_measurements_with_equal_or_different_references():
    source = redshift(0)
    first = normalized.normalize(source, segments=[Segment(id=0, value="first", kind="other", reference=(0, 6))])
    same = normalized.normalize(source, segments=[Segment(id=0, value="first", kind="other", reference=(0, 6))])
    later = normalized.normalize(source, segments=[Segment(id=0, value="later", kind="other", reference=(20, 25))])
    parsed = Parsed([claim("a", quantities=(first, same, later))])

    assert first == same and hash(first) == hash(same)
    assert first != later
    assert len({first, same, later}) == 2
    assert parsed.quantities == [first, same, later]


def test_uncertainty_controls_default_to_including_uncertain_propositions():
    """Omitting the option has the same effect as passing True."""
    uncertain_class = claims.Proposition(
        statement=claims.Classification(name=claims.SciClass.SN), qualifier=claims.Qualifier.UNCERTAIN
    )
    uncertain_relations = tuple(
        claims.Proposition(statement=claims.Relation(kind=kind, to="target"), qualifier=claims.Qualifier.UNCERTAIN)
        for kind in RELATION_VIEWS.values()
    )
    source = claim("source", propositions=(uncertain_class, *uncertain_relations))
    parsed = Parsed([source, claim("target")])

    for name in RELATION_VIEWS:
        view = parsed.subject("target")
        assert getattr(view, name)().view == getattr(view, name)(include_uncertain=True).view
    assert (
        parsed.classified(claims.SciClass.SN).view == parsed.classified(claims.SciClass.SN, include_uncertain=True).view
    )


def test_classified_requires_asserted_match_without_stripping_visible_claims():
    """An asserted positive class selects its whole visible claim."""
    uncertain = claims.Proposition(
        statement=claims.Classification(name=claims.SciClass.SN), qualifier=claims.Qualifier.UNCERTAIN
    )
    asserted = claims.Proposition(statement=claims.Classification(name=claims.SciClass.SN))
    negated = claims.Proposition(statement=claims.Not(statement=claims.Classification(name=claims.SciClass.SN)))
    unrelated = claims.Proposition(statement=claims.Classification(name=claims.SciClass.STAR))
    uncertain_only = claim("uncertain", propositions=(uncertain,))
    negated_only = claim("negated", propositions=(negated,))
    matched = claim("matched", propositions=(uncertain, asserted, negated, unrelated), quantities=(photometry(),))
    parsed = Parsed([uncertain_only, negated_only, matched])

    selected = parsed.classified(claims.SciClass.SN, include_uncertain=False)

    assert selected.view == (matched,)
    assert selected.view[0] is matched
    assert selected.context is parsed.context
    assert parsed.classified(claims.SciClass.SN).view == (uncertain_only, matched)


@pytest.mark.parametrize("method, kind", DIRECTED_VIEWS.items())
def test_role_navigation_filters_certainty_without_changing_direction_or_negation(method, kind):
    """Role navigation follows asserted positive incoming relations only."""
    asserted = claim("asserted", propositions=(claims.Proposition(statement=claims.Relation(kind=kind, to="target")),))
    uncertain = claim(
        "uncertain",
        propositions=(
            claims.Proposition(statement=claims.Relation(kind=kind, to="target"), qualifier=claims.Qualifier.UNCERTAIN),
        ),
    )
    negated = claim(
        "negated",
        propositions=(claims.Proposition(statement=claims.Not(statement=claims.Relation(kind=kind, to="target"))),),
    )
    target = claim("target", propositions=(claims.Proposition(statement=claims.Relation(kind=kind, to="outgoing")),))
    parsed = Parsed([asserted, uncertain, negated, target, claim("outgoing")])

    assert getattr(parsed.subject("target"), method)(include_uncertain=False).view == (asserted,)
    assert getattr(parsed.subject("target"), method)().view == (asserted, uncertain)
    assert getattr(parsed.subject("outgoing"), method)(include_uncertain=False).view == (target,)


def test_navigation_returns_complete_claims_with_uncertain_propositions():
    """Certainty limits edges but leaves destination claims complete."""
    edge = claims.Proposition(statement=claims.Relation(kind="counterpart", to="target"))
    uncertain = claims.Proposition(
        statement=claims.Classification(name=claims.SciClass.SN), qualifier=claims.Qualifier.UNCERTAIN
    )
    source = claim("source", propositions=(edge, uncertain), quantities=(photometry(),))
    target = claim("target")
    parsed = Parsed([source, target])

    selected = parsed.subject("target").counterparts(include_uncertain=False)

    assert selected.view == (source,)
    assert selected.view[0] is source
    assert selected.view[0].propositions == (edge, uncertain)
    assert selected.quantities == list(source.quantities)
    assert selected.context is parsed.context
    assert source.propositions == (edge, uncertain)


@pytest.mark.parametrize("method", ["classified", *RELATION_VIEWS])
def test_negation_control_defaults_match_existing_behavior(method):
    """Omitted negation control uses each method's established polarity."""
    negated_relations = tuple(
        claims.Proposition(statement=claims.Not(statement=claims.Relation(kind=kind, to="target")))
        for kind in RELATION_VIEWS.values()
    )
    source = claim(
        "source",
        propositions=(
            claims.Proposition(statement=claims.Classification(name=claims.SciClass.GRB)),
            claims.Proposition(statement=claims.Not(statement=claims.Classification(name=claims.SciClass.GRB))),
            *negated_relations,
        ),
    )
    parsed = Parsed([source, claim("target")])
    view = parsed.subject("target") if method in RELATION_VIEWS else parsed
    args = (claims.SciClass.GRB,) if method == "classified" else ()

    assert (
        getattr(view, method)(*args).view
        == getattr(view, method)(*args, include_uncertain=True, include_negated=False).view
    )


@pytest.mark.parametrize("qualifier", list(claims.Qualifier))
@pytest.mark.parametrize("include_uncertain", [False, True])
@pytest.mark.parametrize("include_negated", [False, True])
def test_classified_can_select_an_exact_negated_class_without_stripping_claim(
    qualifier, include_uncertain, include_negated
):
    """Enabling negation matches rejection while retaining the whole claim."""
    rejected = claims.Proposition(
        statement=claims.Not(statement=claims.Classification(name=claims.SciClass.GRB)), qualifier=qualifier
    )
    other = claims.Proposition(statement=claims.Classification(name=claims.SciClass.STAR))
    quantity = photometry()
    source = claim("source", propositions=(rejected, other), quantities=(quantity,))
    parsed = Parsed([source])

    selected = parsed.classified(
        claims.SciClass.GRB, include_uncertain=include_uncertain, include_negated=include_negated
    )

    expected = (source,) if include_negated and (include_uncertain or qualifier == claims.Qualifier.ASSERTED) else ()
    assert selected.view == expected
    assert selected.context is parsed.context
    assert parsed.classified(claims.SciClass.SN, include_negated=True).view == ()
    assert source.propositions == (rejected, other)
    assert source.quantities == (quantity,)


@pytest.mark.parametrize("method, kind", DIRECTED_VIEWS.items())
@pytest.mark.parametrize("include_uncertain", [False, True])
@pytest.mark.parametrize("include_negated", [False, True])
def test_role_navigation_admits_permitted_incoming_relations(method, kind, include_uncertain, include_negated):
    """Role navigation preserves direction and optionally follows rejection."""
    sources = []
    for qualifier in claims.Qualifier:
        for negated in (False, True):
            relation = claims.Relation(kind=kind, to="target")
            statement = claims.Not(statement=relation) if negated else relation
            edge = claims.Proposition(statement=statement, qualifier=qualifier)
            sources.append(claim(f"{qualifier.value}-{negated}", propositions=(edge,)))
    target = claim("target", propositions=(claims.Proposition(statement=claims.Relation(kind=kind, to="outgoing")),))
    parsed = Parsed([*sources, target, claim("outgoing")])
    options = {"include_uncertain": include_uncertain, "include_negated": include_negated}
    expected = tuple(
        source
        for source in sources
        if (include_uncertain or source.propositions[0].qualifier == claims.Qualifier.ASSERTED)
        and (include_negated or not isinstance(source.propositions[0].statement, claims.Not))
    )

    assert getattr(parsed.subject("target"), method)(**options).view == expected
    assert getattr(parsed.subject("outgoing"), method)(**options).view == (target,)
    assert getattr(parsed.subject(sources[0].subject.id), method)(**options).view == ()


def test_quantities_flattens_only_visible_claims_with_duplicates(mixed_quantities):
    """Flattening preserves claim order, repetitions, and the original objects."""
    first = claim("first", quantities=tuple(mixed_quantities.values()))
    second = claim("second", quantities=(mixed_quantities["magnitude"],))
    hidden = claim("hidden", quantities=(mixed_quantities["redshift"],))
    parsed = Parsed([first, second, first], context=[first, second, hidden])
    expected = [*first.quantities, *second.quantities, *first.quantities]

    assert len(parsed.quantities) == len(expected)
    assert all(actual is original for actual, original in zip(parsed.quantities, expected))


def test_instruments_deduplicates_across_quantities_and_claims():
    first = claim("first", quantities=(photometry(Instrument.SWIFT_BAT, Instrument.FERMI_GBM),))
    second = claim("second", quantities=(photometry(Instrument.FERMI_GBM, Instrument.TELESCOPE_VLA),))

    assert Parsed([first, second, first]).instruments == [
        Instrument.SWIFT_BAT,
        Instrument.FERMI_GBM,
        Instrument.TELESCOPE_VLA,
    ]


def test_instruments_includes_upper_limits():
    limit = photometry(Instrument.SWIFT_BAT, upper_limit=True)

    assert Parsed([claim("source", quantities=(limit,))]).instruments == [Instrument.SWIFT_BAT]


def test_instruments_reads_only_visible_claims():
    first = claim("first", quantities=(photometry(Instrument.SWIFT_BAT),))
    second = claim("second", quantities=(photometry(Instrument.FERMI_GBM),))
    parsed = Parsed([first, second])

    assert parsed.subject("first").instruments == [Instrument.SWIFT_BAT]
    assert parsed.subject("missing").instruments == []


def test_instruments_is_empty_without_instrument_metadata():
    assert Parsed([claim("empty"), claim("unknown", quantities=(photometry(),))]).instruments == []


def test_instruments_returns_a_fresh_list():
    parsed = Parsed([claim("source", quantities=(photometry(Instrument.SWIFT_BAT),))])
    instruments = parsed.instruments

    instruments.clear()

    assert parsed.instruments == [Instrument.SWIFT_BAT]
