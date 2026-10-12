"""Subject selection through the claim graph."""

from dataclasses import FrozenInstanceError

import pytest
from _reported_samples import event_duration, event_time, fluence, flux, localization, magnitude, redshift

from gcn_circular_parser import claims, normalized
from gcn_circular_parser.instruments import Instrument
from gcn_circular_parser.parser import Parsed


def claim(identifier, *targets, aliases=None, citations=(), assertions=None, quantities=()):
    return claims.Claim[normalized.Quantity](
        subject=claims.Subject(
            id=identifier, aliases=[f"Alias {identifier}"] if aliases is None else aliases, citations=citations
        ),
        assertions=(
            [claims.Assertion(proposition=claims.Relation(kind="counterpart", to=target)) for target in targets]
            if assertions is None
            else assertions
        ),
        quantities=quantities,
    )


@pytest.mark.parametrize("selector", ["a", "Alias a"])
def test_connected_follows_multiple_edges_in_both_directions(selector):
    """Selection includes the starting subject and all reachable claims in order."""
    last = claim("d", "c")
    first = claim("a", "b")
    middle = claim("c", "b")
    target = claim("b")
    parsed = Parsed([last, first, claim("unrelated"), middle, target])

    selected = parsed.subject(selector).connected

    assert selected.claims == (last, first, middle, target)
    assert len(parsed.claims) == 5


def test_connected_handles_cycles_and_repeated_edges():
    """Cycles, self references, and repeated relations do not duplicate claims."""
    parsed = Parsed([claim("a", "a", "b", "b"), claim("b", "c"), claim("c", "a")])

    assert parsed.subject("a").connected.claims == parsed.claims


def test_connected_keeps_an_isolated_subject():
    """A subject without relations forms its own component."""
    isolated = claim("a")
    parsed = Parsed([isolated, claim("b")])

    assert parsed.subject("a").connected.claims == (isolated,)


def test_connected_follows_negated_relations():
    """A negated relation still connects the subjects it discusses."""
    assertion = claims.Assertion(proposition=claims.Not(proposition=claims.Relation(kind="host", to="b")))
    source = claim("a", assertions=[assertion])
    parsed = Parsed([source, claim("b")])

    assert parsed.subject("b").connected.claims == parsed.claims


@pytest.mark.parametrize("empty", [False, True])
def test_connected_returns_empty_when_nothing_matches(empty):
    """An absent subject produces an empty view."""
    parsed = Parsed([] if empty else [claim("a")])

    result = parsed.subject("missing").connected

    assert result.claims == ()
    assert result is not parsed


def test_connected_returns_empty_after_instrument_filter_removes_subject():
    """Chaining filters tolerates a subject removed by an earlier filter."""
    source = claim("a", quantities=(photometry(Instrument.SWIFT_BAT),))

    result = Parsed([source]).by(Instrument.FERMI_GBM).subject("a").connected

    assert result.quantities == ()


def test_connected_shared_alias_selects_disconnected_components():
    """Every alias match contributes its component, preserving claim order."""
    first = claim("a", "b", aliases=("Shared",))
    second = claim("c", "d", aliases=("Shared",))
    b = claim("b")
    d = claim("d")
    parsed = Parsed([d, first, claim("unrelated"), second, b])

    assert parsed.subject("Shared").connected.claims == (d, first, second, b)


def test_connected_shared_alias_does_not_repeat_an_overlapping_component():
    """Matches in the same component include each claim once."""
    first = claim("a", "b", aliases=("Shared",))
    second = claim("b", "c", aliases=("Shared",))
    parsed = Parsed([first, second, claim("c")])

    assert parsed.subject("Shared").connected.claims == parsed.claims


@pytest.mark.parametrize("reverse", [False, True])
def test_connected_exact_id_takes_precedence_over_alias(reverse):
    """An alias equal to another subject's ID cannot shadow that ID."""
    exact = claim("a", "c")
    alias = claim("b", aliases=("a",))
    related = claim("c")
    items = [exact, alias, related]
    parsed = Parsed(items[::-1] if reverse else items)

    expected = [related, exact] if reverse else [exact, related]
    assert parsed.subject("a").connected.claims == tuple(expected)


def photometry(*instruments, upper_limit=False):
    reported = magnitude(0, is_upper_limit=upper_limit)
    reported.instruments = list(instruments)
    return normalized.normalize(reported)


def test_by_filters_quantities_and_preserves_order():
    """Mixed claims retain only matching measurements in their original order."""
    one = photometry(Instrument.FERMI_GBM)
    two = photometry(Instrument.SWIFT_BAT, Instrument.FERMI_GBM)
    other = photometry(Instrument.SWIFT_BAT)
    first = claim("a", quantities=(other, one, two))
    second = claim("b", quantities=(two,))
    omitted = claim("c", quantities=(other, photometry()))

    result = Parsed([first, omitted, claim("empty"), second]).by(Instrument.FERMI_GBM)

    assert result.subjects == (first.subject, second.subject)
    assert result.claims[0].quantities == (one, two)
    assert result.claims[1].quantities == (two,)


def test_by_preserves_upper_limit_wrappers():
    """Upper limits are matched by the underlying quantity's instruments."""
    limit = photometry(Instrument.FERMI_GBM, upper_limit=True)
    source = claim("a", quantities=(photometry(Instrument.SWIFT_BAT, upper_limit=True), limit))

    result = Parsed([source]).by(Instrument.FERMI_GBM)

    assert len(result.quantities) == 1
    assert result.quantities[0] is limit
    assert isinstance(result.quantities[0], normalized.UpperLimit)


def test_by_copies_claims_without_modifying_original_quantities():
    """Filtering shares claim metadata and leaves original quantities intact."""
    quantities = [photometry(Instrument.FERMI_GBM), photometry(Instrument.SWIFT_BAT)]
    source = claim("a", "b", citations=[123], quantities=quantities)
    parsed = Parsed([source, claim("b")])

    result = parsed.by(Instrument.FERMI_GBM)

    assert result is not parsed
    assert result.claims[0] is not source
    assert result.claims[0].subject is source.subject
    assert result.claims[0].assertions is source.assertions
    assert result.claims[0].subject.citations == source.subject.citations
    assert source.quantities == tuple(quantities)
    assert result.claims[0].quantities[0] is source.quantities[0]
    assert result.context is parsed.context
    assert len(source.quantities) == 2


@pytest.mark.parametrize("empty", [False, True])
def test_by_returns_empty_when_nothing_matches(empty):
    """An absent instrument produces an empty view."""
    source = claim("a", quantities=(photometry(Instrument.SWIFT_BAT),))
    parsed = Parsed([] if empty else [source])

    assert parsed.by(Instrument.FERMI_GBM).claims == ()


@pytest.mark.parametrize("qualifier", list(claims.Qualifier))
@pytest.mark.parametrize("negated", [False, True])
def test_classified_excludes_negation_regardless_of_qualifier(qualifier, negated):
    """Positive classifications match regardless of uncertainty."""
    proposition = claims.Class(name=claims.SciClass.LONG_GRB)
    if negated:
        proposition = claims.Not(proposition=proposition)
    source = claim("a", assertions=(claims.Assertion(proposition=proposition, qualifier=qualifier),))

    assert Parsed([source]).classified("long_grb").claims == (() if negated else (source,))


def test_classified_selects_only_matching_claims_in_order():
    """Connected subjects are excluded unless their own claim matches."""
    first = claim("a", "b")
    second = claim("c")
    classification = claims.Assertion(proposition=claims.Class(name=claims.SciClass.LONG_GRB))
    first = first.model_copy(update={"assertions": (*first.assertions, classification, classification)})
    second = second.model_copy(update={"assertions": (*second.assertions, classification)})
    b = claim("b")
    d = claim("d", "c")
    e = claim("e", "d")
    parsed = Parsed([e, first, claim("unrelated"), b, second, d])

    result = parsed.classified(claims.SciClass.LONG_GRB)

    assert result.claims == (first, second)
    assert len(parsed.claims) == 6


@pytest.mark.parametrize("empty", [False, True])
def test_classified_returns_empty_when_no_classification_matches(empty):
    """Other classifications and relations do not select roots."""
    source = claim("a", "b")
    classification = claims.Assertion(proposition=claims.Class(name=claims.SciClass.STAR))
    source = source.model_copy(update={"assertions": (*source.assertions, classification)})
    parsed = Parsed([] if empty else [source, claim("b")])

    assert parsed.classified(claims.SciClass.LONG_GRB).claims == ()


def test_instruments_deduplicates_in_first_seen_order_including_limits():
    """Measurements and upper limits contribute each instrument once."""
    source = claim(
        "a",
        quantities=[
            photometry(Instrument.SWIFT_BAT),
            photometry(Instrument.FERMI_GBM, Instrument.SWIFT_BAT, upper_limit=True),
            photometry(Instrument.FERMI_GBM),
        ],
    )

    assert Parsed([source]).instruments == (Instrument.SWIFT_BAT, Instrument.FERMI_GBM)


@pytest.mark.parametrize("kind", list(claims.RelationKind))
@pytest.mark.parametrize("qualifier", list(claims.Qualifier))
@pytest.mark.parametrize("negated", [False, True])
def test_role_navigation_excludes_negation_regardless_of_qualifier(kind, qualifier, negated):
    """Only non-negated relations match, regardless of qualification."""
    target = claim("target")
    proposition = claims.Relation(kind=kind, to="target")
    if negated:
        proposition = claims.Not(proposition=proposition)
    source = claim("source", assertions=(claims.Assertion(proposition=proposition, qualifier=qualifier),))
    parsed = Parsed([target, source])

    expected = [] if negated else [source]
    assert parsed.counterparts.claims == (tuple(expected) if kind == claims.RelationKind.COUNTERPART else ())
    assert parsed.hosts.claims == (tuple(expected) if kind == claims.RelationKind.HOST else ())


def test_relation_views_select_mixed_claims_without_removing_negated_assertions():
    """A direct counterpart and negated host match only counterparts and relations."""
    source = claim("source", "target")
    negation = claims.Assertion(proposition=claims.Not(proposition=claims.Relation(kind="host", to="target")))
    source = source.model_copy(update={"assertions": (negation, *source.assertions)})
    parsed = Parsed([source, claim("target")]).subject("target")

    assert parsed.neighbours.claims == (source,)
    assert parsed.counterparts.claims == (source,)
    assert parsed.hosts.claims == ()
    assert parsed.neighbours.claims[0] is source
    assert parsed.counterparts.assertions == source.assertions
    assert len(source.assertions) == 2


@pytest.mark.parametrize("view", ["neighbours", "counterparts", "hosts"])
def test_relation_views_preserve_claims_once_in_order(view):
    """Navigation retrieves complete claims once despite repeated relations."""
    first, second = (
        claim(
            identifier,
            assertions=[
                claims.Assertion(proposition=claims.Relation(kind=kind, to="target"))
                for kind in (claims.RelationKind.COUNTERPART, claims.RelationKind.HOST) * 2
            ],
            quantities=[photometry(Instrument.SWIFT_BAT)],
            citations=[123],
        )
        for identifier in ("first", "second")
    )
    parsed = Parsed([second, claim("target"), first])

    selected = getattr(parsed.subject("target"), view)

    assert selected is not parsed
    assert len(selected.claims) == 2
    assert selected.claims[0] is second
    assert selected.claims[1] is first
    assert len(parsed.claims) == 3


@pytest.mark.parametrize("view", ["neighbours", "counterparts", "hosts"])
@pytest.mark.parametrize("empty", [False, True])
def test_relation_views_return_empty_without_relations(view, empty):
    """Classifications alone provide no destinations."""
    source = claim("a", assertions=(claims.Assertion(proposition=claims.Class(name=claims.SciClass.LONG_GRB)),))
    parsed = Parsed([] if empty else [source])

    assert getattr(parsed, view).claims == ()


def test_classified_counterparts_and_connected_hosts():
    """Classification and component filters provide roots for role navigation."""
    burst = claim("burst", assertions=(claims.Assertion(proposition=claims.Class(name=claims.SciClass.LONG_GRB)),))
    optical = claim("optical", "burst", quantities=(photometry(Instrument.SWIFT_BAT),))
    host = claim("host", assertions=(claims.Assertion(proposition=claims.Relation(kind="host", to="optical")),))
    parsed = Parsed([burst, optical, host])

    assert parsed.classified(claims.SciClass.LONG_GRB).counterparts.claims == (optical,)
    assert parsed.subject("burst").connected.hosts.claims == (host,)


def test_classified_and_photometry_commute_without_restoring_other_quantities():
    """Classification filtering preserves quantity filtering on the same claim."""
    measurement = photometry()
    burst = claim(
        "burst",
        assertions=[claims.Assertion(proposition=claims.Class(name=claims.SciClass.LONG_GRB))],
        quantities=[normalized.normalize(redshift(0)), measurement],
    )
    optical = claim("optical", "burst", quantities=(photometry(),))
    unrelated = claim("unrelated", quantities=(photometry(),))
    parsed = Parsed([burst, unrelated, optical])
    expected = (burst.model_copy(update={"quantities": (measurement,)}),)

    assert parsed.classified(claims.SciClass.LONG_GRB).magnitudes.claims == expected
    assert parsed.magnitudes.classified(claims.SciClass.LONG_GRB).claims == expected


def test_connected_restores_hidden_connecting_claims():
    """Connections survive removal of the claim that carries both edges."""
    bridge = claim("bridge", "root", "optical")
    root = claim("root", quantities=(photometry(),))
    optical = claim("optical", quantities=(photometry(),))
    parsed = Parsed([root, bridge, optical])

    assert parsed.subject("root").connected.magnitudes.claims == (root, optical)
    assert parsed.magnitudes.subject("root").connected.claims == (root, bridge, optical)


def test_connected_restores_filtered_quantities_on_starting_subjects():
    """Navigation restores complete claims, including the starting subjects."""
    source = claim("source", quantities=(photometry(), normalized.normalize(redshift(0))))
    parsed = Parsed([source])

    filtered = parsed.magnitudes
    restored = filtered.connected

    assert restored.claims == (source,)
    assert restored.claims[0] is source
    assert len(filtered.quantities) == 1
    assert len(parsed.quantities) == 2
    assert filtered.context is restored.context is parsed.context


def test_connected_uses_all_classified_subjects_as_roots():
    """Each selected subject contributes its component, excluding unrelated ones."""
    first, second = (
        claim(identifier, assertions=[claims.Assertion(proposition=claims.Class(name=claims.SciClass.GRB))])
        for identifier in ("first", "second")
    )
    first_related = claim("a", "first")
    second_related = claim("b", "second")
    parsed = Parsed([first, second_related, claim("unrelated"), second, first_related])

    assert parsed.classified(claims.SciClass.GRB).connected.claims == (first, second_related, second, first_related)


@pytest.mark.parametrize("view, kind", [("counterparts", "counterpart"), ("hosts", "host")])
def test_classified_before_navigation_selects_roots_after_navigation_selects_destinations(view, kind):
    """Classification filters the current claim, not connected claims."""
    burst = claim("burst", assertions=(claims.Assertion(proposition=claims.Class(name=claims.SciClass.LONG_GRB)),))
    related = claim("related", assertions=(claims.Assertion(proposition=claims.Relation(kind=kind, to="burst")),))
    parsed = Parsed([burst, related])

    assert getattr(parsed.classified(claims.SciClass.LONG_GRB), view).claims == (related,)
    assert getattr(parsed, view).classified(claims.SciClass.LONG_GRB).claims == ()


def test_hidden_exact_id_still_takes_precedence_over_alias():
    """Filtering out an exact match does not redirect a selector to an alias."""
    exact = claim("exact")
    alias = claim("alias", aliases=("exact",), quantities=(photometry(),))
    parsed = Parsed([exact, alias])

    assert parsed.subject("exact").magnitudes.claims == ()
    assert parsed.magnitudes.subject("exact").claims == ()


@pytest.mark.parametrize("selector", ["subject", "classified"])
def test_contextual_selectors_do_not_restore_an_empty_selection(selector):
    """Matching original context cannot bring excluded claims back."""
    source = claim("source", assertions=(claims.Assertion(proposition=claims.Class(name=claims.SciClass.LONG_GRB)),))
    parsed = Parsed([source])
    identifier = claims.SciClass.LONG_GRB if selector == "classified" else "source"

    assert getattr(parsed.subject("missing"), selector)(identifier).claims == ()


def test_constructing_parsed_from_visible_claims_starts_a_new_context():
    """Explicit reconstruction limits future selectors to the supplied claims."""
    burst = claim("burst")
    optical = claim("optical", "burst", quantities=(photometry(),))
    view = Parsed([burst, optical]).magnitudes

    assert view.connected.claims == (burst, optical)
    assert Parsed(view.claims).connected.claims == (optical,)


@pytest.fixture
def mixed_quantities():
    return {
        "localization": normalized.normalize(localization(0)),
        "magnitude": photometry(),
        "magnitude_limit": photometry(upper_limit=True),
        "detection": normalized.normalize(event_time(0)),
        "redshift": normalized.normalize(redshift(0)),
        "flux": normalized.normalize(flux(0)),
        "flux_limit": normalized.normalize(flux(0, kind="upper_limit")),
        "fluence": normalized.normalize(fluence(0)),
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
        ("fluxes", ["flux", "flux_limit"]),
        ("fluences", ["fluence"]),
        ("durations", ["t90", "t50"]),
    ],
)
def test_quantity_extractors_preserve_matching_objects_and_order(mixed_quantities, accessor, names):
    """Extractors retain only their family, including wrappers and repeated quantities."""
    first = claim("first", quantities=tuple(mixed_quantities.values()))
    second = claim("second", quantities=tuple(reversed(first.quantities)))
    parsed = Parsed([first, second])
    expected = [mixed_quantities[name] for name in names]
    expected += list(reversed(expected))

    view = getattr(parsed, accessor)
    assert isinstance(view, Parsed)
    result = view.quantities

    assert len(result) == len(expected)
    assert all(actual is original for actual, original in zip(result, expected))


@pytest.mark.parametrize(
    "accessor", ["localizations", "magnitudes", "detections", "redshifts", "fluxes", "fluences", "durations"]
)
def test_quantity_extractors_return_empty_without_matches(accessor):
    """Empty selections expose empty quantity tuples."""
    assert getattr(Parsed([]), accessor).quantities == ()


def test_assertions_preserves_order_duplicates_and_qualifiers():
    """Flattening retains the original assertions, including negation and uncertainty."""
    classification = claims.Assertion(proposition=claims.Class(name=claims.SciClass.SN))
    relation = claims.Assertion(
        proposition=claims.Not(proposition=claims.Relation(kind="host", to="first")),
        qualifier=claims.Qualifier.UNCERTAIN,
    )
    first = claim("first", assertions=(classification, relation))
    second = claim("second", assertions=(classification,))

    result = Parsed([first, second]).assertions

    assert len(result) == 3
    assert result[0] is classification
    assert result[1] is relation
    assert result[2] is classification


def test_assertions_uses_only_current_claims():
    """A filtered view exposes only assertions on retained claims."""
    first = claim("first", assertions=(claims.Assertion(proposition=claims.Class(name=claims.SciClass.SN)),))
    second = claim("second", assertions=(claims.Assertion(proposition=claims.Class(name=claims.SciClass.STAR)),))
    parsed = Parsed([first, second])

    assert parsed.subject("first").connected.assertions == first.assertions
    assert parsed.subject("missing").connected.assertions == ()


def test_quantity_view_drops_other_types_and_empty_claims(mixed_quantities):
    """Type selection filters inside claims without modifying the originals."""
    source = claim(
        "source",
        "other",
        citations=[123],
        quantities=[mixed_quantities["redshift"], mixed_quantities["magnitude_limit"]],
    )
    unrelated = claim("other", quantities=(mixed_quantities["flux"],))
    parsed = Parsed([source, unrelated, claim("empty")])

    selected = parsed.magnitudes

    assert selected.subjects == (source.subject,)
    assert selected.quantities == (mixed_quantities["magnitude_limit"],)
    assert selected.claims[0].assertions == source.assertions
    assert selected.claims[0].subject.citations == source.subject.citations
    assert selected.claims[0] is not source
    assert len(source.quantities) == 2
    assert len(parsed.claims) == 3
    assert selected.redshifts.claims == ()


def test_quantity_and_instrument_filters_compose_in_either_order():
    """Instrument and type filters select the same measurements in either order."""
    match = photometry(Instrument.SWIFT_BAT, upper_limit=True)
    other_type = normalized.normalize(event_time(0))
    source = claim("source", quantities=(photometry(Instrument.FERMI_GBM), match, other_type))
    parsed = Parsed([source])

    assert parsed.magnitudes.by(Instrument.SWIFT_BAT).quantities == (match,)
    assert parsed.by(Instrument.SWIFT_BAT).magnitudes.quantities == (match,)


@pytest.mark.parametrize("identifier", ["a", "Alias a"])
def test_subject_selects_direct_matches_without_neighbors(identifier):
    """Direct selection retains the claim's data without following either edge direction."""
    outgoing = claim("b")
    incoming = claim("c", "a")
    source = claim("a", "b", quantities=(photometry(Instrument.SWIFT_BAT),), citations=(123,))
    parsed = Parsed([incoming, source, outgoing])

    selected = parsed.subject(identifier)

    assert selected is not parsed
    assert len(selected.claims) == 1
    assert selected.claims[0] is source
    assert selected.magnitudes.quantities == source.quantities
    assert len(parsed.claims) == 3


def test_subject_selects_all_alias_matches_in_claim_order():
    """An ambiguous alias selects each matching subject without expanding connections."""
    first = claim("a", "b", aliases=("Shared",))
    second = claim("c", aliases=("Shared",))
    parsed = Parsed([second, claim("b"), first])

    assert parsed.subject("Shared").claims == (second, first)


@pytest.mark.parametrize("reverse", [False, True])
def test_subject_prefers_exact_id_over_alias(reverse):
    """An exact ID wins over a different subject's alias regardless of order."""
    exact = claim("a")
    other = claim("b", aliases=("a",))
    items = [exact, other]

    assert Parsed(items[::-1] if reverse else items).subject("a").claims == (exact,)


@pytest.mark.parametrize("empty", [False, True])
def test_subject_returns_empty_when_nothing_matches(empty):
    """Missing subjects produce an empty view."""
    assert Parsed([] if empty else [claim("a")]).subject("missing").claims == ()


def test_subject_can_narrow_a_connected_view():
    """Subject selection narrows navigation results or supplies its roots."""
    burst = claim("burst")
    counterpart = claim("counterpart", "burst")
    parsed = Parsed([burst, counterpart])

    assert parsed.subject("burst").connected.subject("Alias counterpart").claims == (counterpart,)
    assert parsed.subject("Alias counterpart").connected.claims == (burst, counterpart)


def test_empty_parsed_is_falsey():
    """Empty views are false, including selections with no matches."""
    assert not Parsed([])
    assert not Parsed([claim("a")]).subject("missing")


def test_parsed_with_claims_is_truthy_without_quantities():
    """Truthiness depends on claims, even when they contain no measurements."""
    assert Parsed([claim("a")])


def test_aliases_preserves_first_seen_order_without_duplicates():
    """Shared and repeated aliases appear once, without adding subject IDs."""
    first = claim("first", aliases=("Shared", "First", "Shared"))
    second = claim("second", aliases=("Second", "Shared"))

    assert Parsed([first, second]).aliases == ("Shared", "First", "Second")


def test_aliases_uses_only_current_subjects():
    """Direct selection exposes only the selected subject's aliases."""
    parsed = Parsed([claim("a"), claim("b")])

    assert parsed.subject("a").aliases == ("Alias a",)
    assert parsed.subject("missing").aliases == ()


def test_aliases_is_empty_for_unnamed_subjects():
    """Subjects without aliases contribute no names."""
    source = claim("a", aliases=())

    assert Parsed([source]).aliases == ()


def test_magnitudes_selects_measurements_without_upper_limits(mixed_quantities):
    """Magnitude selection excludes limits and other quantity families."""
    source = claim("source", quantities=tuple(mixed_quantities.values()))
    limits = claim("limits", quantities=(mixed_quantities["magnitude_limit"],))
    parsed = Parsed([source, limits])

    result = parsed.magnitudes.measurements

    assert result.subjects == (source.subject,)
    assert len(result.quantities) == 1
    assert result.quantities[0] is mixed_quantities["magnitude"]
    assert parsed.measurements.magnitudes.quantities == result.quantities
    assert len(source.quantities) == len(mixed_quantities)


def test_upper_limits_selects_limits_across_families(mixed_quantities):
    """Limit selection preserves magnitude and flux wrappers in source order."""
    source = claim("source", quantities=tuple(mixed_quantities.values()))
    measurements = claim("measurements", quantities=(mixed_quantities["magnitude"], mixed_quantities["flux"]))
    parsed = Parsed([source, measurements])

    result = parsed.upper_limits

    assert result.subjects == (source.subject,)
    assert len(result.quantities) == 2
    assert result.quantities[0] is mixed_quantities["magnitude_limit"]
    assert result.quantities[1] is mixed_quantities["flux_limit"]


@pytest.mark.parametrize("family, name", [("magnitudes", "magnitude_limit"), ("fluxes", "flux_limit")])
def test_upper_limits_composes_with_quantity_families(mixed_quantities, family, name):
    """Family and limit filters can be applied in either order."""
    source = claim("source", quantities=tuple(mixed_quantities.values()))
    parsed = Parsed([source])

    assert getattr(parsed, family).upper_limits.quantities == (mixed_quantities[name],)
    assert getattr(parsed.upper_limits, family).quantities == (mixed_quantities[name],)


@pytest.mark.parametrize("selector", ["magnitudes", "upper_limits"])
def test_measurement_selectors_return_empty_without_matches(mixed_quantities, selector):
    """Nonmatching claims and empty input yield empty views."""
    source = claim("source", quantities=(mixed_quantities["redshift"],))

    assert not getattr(Parsed([source]), selector)
    assert not getattr(Parsed([]), selector)


@pytest.mark.parametrize("kind", list(claims.RelationKind))
@pytest.mark.parametrize("negated", [False, True])
def test_relations_navigates_both_directions_including_negation(kind, negated):
    """Every relation connects both endpoints without changing assertions."""
    target = claim("target")
    relation = claims.Relation(kind=kind, to="target")
    proposition = claims.Not(proposition=relation) if negated else relation
    source = claim("source", assertions=(claims.Assertion(proposition=proposition),))
    parsed = Parsed([source, target])

    assert parsed.subject("source").neighbours.claims == (target,)
    assert parsed.subject("target").neighbours.claims == (source,)
    assert source.assertions[0].proposition == proposition
    assert target.assertions == ()


@pytest.mark.parametrize("view, kind", [("counterparts", "counterpart"), ("hosts", "host")])
def test_role_navigation_stops_at_direct_neighbors(view, kind):
    """A connection between bursts does not mix their counterparts or hosts."""
    second = claim("second")
    first = claim("first", assertions=(claims.Assertion(proposition=claims.Relation(kind="other", to="second")),))
    first_related, second_related = (
        claim(identifier, assertions=[claims.Assertion(proposition=claims.Relation(kind=kind, to=burst.subject.id))])
        for identifier, burst in (("first_related", first), ("second_related", second))
    )
    parsed = Parsed([first, second_related, second, first_related])

    assert getattr(parsed.subject("first"), view).claims == (first_related,)
    assert getattr(parsed.subject("second"), view).claims == (second_related,)
    assert getattr(parsed.subject("first_related"), view).claims == ()


def test_relations_moves_one_step_and_can_return_to_the_start():
    """Navigation has no transitive expansion or visited-subject history."""
    first = claim("first", "middle")
    middle = claim("middle", "last")
    last = claim("last")
    parsed = Parsed([first, middle, last])

    assert parsed.subject("first").neighbours.claims == (middle,)
    assert parsed.subject("first").neighbours.neighbours.claims == (first, last)


@pytest.mark.parametrize("view", ["neighbours", "counterparts", "hosts"])
def test_navigation_keeps_empty_selection_empty(view):
    parsed = Parsed([claim("source", "target"), claim("target")])

    assert getattr(parsed.subject("missing"), view).claims == ()


@pytest.mark.parametrize("view, kind", [("neighbours", "other"), ("counterparts", "counterpart"), ("hosts", "host")])
def test_navigation_restores_complete_destination_claims(view, kind):
    """Quantity filters select roots, not quantities at the destination."""
    root = claim("root", quantities=[photometry()])
    destination = claim(
        "destination",
        quantities=[normalized.normalize(redshift(0))],
        assertions=[claims.Assertion(proposition=claims.Relation(kind=kind, to="root"))],
    )
    parsed = Parsed([root, destination])

    filtered = parsed.magnitudes
    selected = getattr(filtered, view)

    assert selected.claims == (destination,)
    assert selected.claims[0] is destination
    assert filtered.claims[0].quantities == root.quantities
    assert filtered.claims[0].subject is root.subject
    assert selected.context is filtered.context is parsed.context
    assert parsed.claims == (root, destination)
    assert selected.magnitudes.claims == ()


@pytest.mark.parametrize("field", ["claims", "context"])
def test_parsed_rejects_field_reassignment(field):
    """A view rejects replacement of its claims or context."""
    parsed = Parsed([claim("source")])

    with pytest.raises(FrozenInstanceError):
        setattr(parsed, field, ())


@pytest.mark.parametrize("explicit_context", [False, True])
def test_parsed_does_not_retain_caller_lists(explicit_context):
    """Mutating supplied lists cannot alter claims or navigation context."""
    source = claim("source", "target")
    target = claim("target")
    items = [source]
    context = [source, target]
    parsed = Parsed(items, context=context) if explicit_context else Parsed(items)

    items.clear()
    context.clear()

    assert parsed.claims == (source,)
    assert parsed.context == ((source, target) if explicit_context else (source,))
    if explicit_context:
        assert parsed.neighbours.claims == (target,)
    else:
        assert parsed.context is parsed.claims


def test_parsed_preserves_explicit_empty_context():
    """An explicit empty context is used as supplied."""
    parsed = Parsed([claim("source")], context=[])

    assert parsed.context == ()
    assert parsed.subject("source").claims == ()


def test_parsed_keeps_identity_equality():
    """Equal claims and context do not make separate views equal."""
    source = claim("source")
    first, second = Parsed([source]), Parsed([source])

    assert first == first
    assert first != second
    assert first != first.subject("source")


@pytest.mark.parametrize(
    "field", ["claims", "context", "quantities", "assertions", "subjects", "aliases", "instruments"]
)
def test_parsed_collections_reject_item_mutation(field):
    """Stored and projected collections expose tuples."""
    parsed = Parsed([claim("source", "target", quantities=[photometry(Instrument.SWIFT_BAT)])])
    collection = getattr(parsed, field)

    with pytest.raises(TypeError):
        collection[0] = collection[0]
    with pytest.raises(AttributeError):
        collection.append(collection[0])


@pytest.mark.parametrize(
    "selector",
    [
        "measurements",
        "upper_limits",
        "localizations",
        "magnitudes",
        "detections",
        "redshifts",
        "fluxes",
        "fluences",
        "durations",
    ],
)
def test_quantity_filters_keep_tuple_collections(mixed_quantities, selector):
    """Copy updates preserve tuple quantities and share unchanged metadata."""
    source = claim("source", "target", citations=[123], quantities=list(mixed_quantities.values()))
    parsed = Parsed([source])

    filtered = getattr(parsed, selector)

    assert isinstance(filtered.claims, tuple)
    assert filtered.context is parsed.context
    assert isinstance(filtered.claims[0].quantities, tuple)
    assert filtered.claims[0].subject is source.subject
    assert filtered.claims[0].assertions is source.assertions
