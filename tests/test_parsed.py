"""Subject selection through the claim graph."""

from dataclasses import FrozenInstanceError, replace

import pytest
from _reported_samples import event_duration, event_time, fluence, flux, localization, magnitude, redshift
from _reported_samples import radio_flux

from gcn_circular_parser import claims, normalized
from gcn_circular_parser.instruments import Instrument
from gcn_circular_parser.parser import Parsed
from gcn_circular_parser.segmenter import Segment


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


@pytest.mark.parametrize("selector", ["a", "Alias a"])
def test_connected_follows_multiple_edges_in_both_directions(selector):
    """Selection includes the starting subject and all reachable claims in order."""
    last = claim("d", "c")
    first = claim("a", "b")
    middle = claim("c", "b")
    target = claim("b")
    parsed = Parsed([last, first, claim("unrelated"), middle, target])

    selected = parsed.subject(selector).connected()

    assert selected.claims == (last, first, middle, target)
    assert len(parsed.claims) == 5


def test_connected_handles_cycles_and_repeated_edges():
    """Cycles, self references, and repeated relations do not duplicate claims."""
    parsed = Parsed([claim("a", "a", "b", "b"), claim("b", "c"), claim("c", "a")])

    assert parsed.subject("a").connected().claims == parsed.claims


def test_connected_keeps_an_isolated_subject():
    """A subject without relations forms its own component."""
    isolated = claim("a")
    parsed = Parsed([isolated, claim("b")])

    assert parsed.subject("a").connected().claims == (isolated,)


def test_connected_follows_negated_relations():
    """A negated relation still connects the subjects it discusses."""
    proposition = claims.Proposition(statement=claims.Not(statement=claims.Relation(kind="host", to="b")))
    source = claim("a", propositions=[proposition])
    parsed = Parsed([source, claim("b")])

    assert parsed.subject("b").connected().claims == parsed.claims


@pytest.mark.parametrize("empty", [False, True])
def test_connected_returns_empty_when_nothing_matches(empty):
    """An absent subject produces an empty view."""
    parsed = Parsed([] if empty else [claim("a")])

    result = parsed.subject("missing").connected()

    assert result.claims == ()
    assert result is not parsed


def test_connected_returns_empty_after_instrument_filter_removes_subject():
    """Chaining filters tolerates a subject removed by an earlier filter."""
    source = claim("a", quantities=(photometry(Instrument.SWIFT_BAT),))

    result = Parsed([source]).by(Instrument.FERMI_GBM).subject("a").connected()

    assert result.collect("quantities") == ()


def test_connected_shared_alias_selects_disconnected_components():
    """Every alias match contributes its component, preserving claim order."""
    first = claim("a", "b", aliases=("Shared",))
    second = claim("c", "d", aliases=("Shared",))
    b = claim("b")
    d = claim("d")
    parsed = Parsed([d, first, claim("unrelated"), second, b])

    assert parsed.subject("Shared").connected().claims == (d, first, second, b)


def test_connected_shared_alias_does_not_repeat_an_overlapping_component():
    """Matches in the same component include each claim once."""
    first = claim("a", "b", aliases=("Shared",))
    second = claim("b", "c", aliases=("Shared",))
    parsed = Parsed([first, second, claim("c")])

    assert parsed.subject("Shared").connected().claims == parsed.claims


@pytest.mark.parametrize("reverse", [False, True])
def test_connected_exact_id_takes_precedence_over_alias(reverse):
    """An alias equal to another subject's ID cannot shadow that ID."""
    exact = claim("a", "c")
    alias = claim("b", aliases=("a",))
    related = claim("c")
    items = [exact, alias, related]
    parsed = Parsed(items[::-1] if reverse else items)

    expected = [related, exact] if reverse else [exact, related]
    assert parsed.subject("a").connected().claims == tuple(expected)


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

    assert result.collect("subjects") == (first.subject, second.subject)
    assert result.claims[0].quantities == (one, two)
    assert result.claims[1].quantities == (two,)


def test_by_preserves_upper_limit_wrappers():
    """Upper limits are matched by the underlying quantity's instruments."""
    limit = photometry(Instrument.FERMI_GBM, upper_limit=True)
    source = claim("a", quantities=(photometry(Instrument.SWIFT_BAT, upper_limit=True), limit))

    result = Parsed([source]).by(Instrument.FERMI_GBM)

    assert len(result.collect("quantities")) == 1
    assert result.collect("quantities")[0] is limit
    assert isinstance(result.collect("quantities")[0], normalized.UpperLimit)


def test_by_copies_claims_without_modifying_original_quantities():
    """Filtering shares claim metadata and leaves original quantities intact."""
    quantities = [photometry(Instrument.FERMI_GBM), photometry(Instrument.SWIFT_BAT)]
    source = claim("a", "b", citations=[123], quantities=quantities)
    parsed = Parsed([source, claim("b")])

    result = parsed.by(Instrument.FERMI_GBM)

    assert result is not parsed
    assert result.claims[0] is not source
    assert result.claims[0].subject is source.subject
    assert result.claims[0].propositions is source.propositions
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
    statement = claims.Class(name=claims.SciClass.LONG_GRB)
    if negated:
        statement = claims.Not(statement=statement)
    source = claim("a", propositions=(claims.Proposition(statement=statement, qualifier=qualifier),))

    assert Parsed([source]).classified("long_grb").claims == (() if negated else (source,))


def test_classified_selects_only_matching_claims_in_order():
    """Connected subjects are excluded unless their own claim matches."""
    first = claim("a", "b")
    second = claim("c")
    classification = claims.Proposition(statement=claims.Class(name=claims.SciClass.LONG_GRB))
    first = first.model_copy(update={"propositions": (*first.propositions, classification, classification)})
    second = second.model_copy(update={"propositions": (*second.propositions, classification)})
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
    classification = claims.Proposition(statement=claims.Class(name=claims.SciClass.STAR))
    source = source.model_copy(update={"propositions": (*source.propositions, classification)})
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

    assert Parsed([source]).collect("instruments") == (Instrument.SWIFT_BAT, Instrument.FERMI_GBM)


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
    parsed = Parsed([target, source])

    expected = [] if negated else [source]
    assert parsed.counterparts().claims == (tuple(expected) if kind == claims.RelationKind.COUNTERPART else ())
    assert parsed.hosts().claims == (tuple(expected) if kind == claims.RelationKind.HOST else ())


def test_relation_views_select_mixed_claims_without_removing_negated_propositions():
    """A direct counterpart and negated host match only counterparts and relations."""
    source = claim("source", "target")
    negation = claims.Proposition(statement=claims.Not(statement=claims.Relation(kind="host", to="target")))
    source = source.model_copy(update={"propositions": (negation, *source.propositions)})
    parsed = Parsed([source, claim("target")]).subject("target")

    assert parsed.neighbours().claims == (source,)
    assert parsed.counterparts().claims == (source,)
    assert parsed.hosts().claims == ()
    assert parsed.neighbours().claims[0] is source
    assert parsed.counterparts().collect("propositions") == source.propositions
    assert len(source.propositions) == 2


@pytest.mark.parametrize("view", ["neighbours", "counterparts", "hosts"])
def test_relation_views_preserve_claims_once_in_order(view):
    """Navigation retrieves complete claims once despite repeated relations."""
    first, second = (
        claim(
            identifier,
            propositions=[
                claims.Proposition(statement=claims.Relation(kind=kind, to="target"))
                for kind in (claims.RelationKind.COUNTERPART, claims.RelationKind.HOST) * 2
            ],
            quantities=[photometry(Instrument.SWIFT_BAT)],
            citations=[123],
        )
        for identifier in ("first", "second")
    )
    parsed = Parsed([second, claim("target"), first])

    selected = getattr(parsed.subject("target"), view)()

    assert selected is not parsed
    assert len(selected.claims) == 2
    assert selected.claims[0] is second
    assert selected.claims[1] is first
    assert len(parsed.claims) == 3


@pytest.mark.parametrize("view", ["neighbours", "counterparts", "hosts"])
@pytest.mark.parametrize("empty", [False, True])
def test_relation_views_return_empty_without_relations(view, empty):
    """Classifications alone provide no destinations."""
    source = claim("a", propositions=(claims.Proposition(statement=claims.Class(name=claims.SciClass.LONG_GRB)),))
    parsed = Parsed([] if empty else [source])

    assert getattr(parsed, view)().claims == ()


def test_classified_counterparts_and_connected_hosts():
    """Classification and component filters provide roots for role navigation."""
    burst = claim("burst", propositions=(claims.Proposition(statement=claims.Class(name=claims.SciClass.LONG_GRB)),))
    optical = claim("optical", "burst", quantities=(photometry(Instrument.SWIFT_BAT),))
    host = claim("host", propositions=(claims.Proposition(statement=claims.Relation(kind="host", to="optical")),))
    parsed = Parsed([burst, optical, host])

    assert parsed.classified(claims.SciClass.LONG_GRB).counterparts().claims == (optical,)
    assert parsed.subject("burst").connected().hosts().claims == (host,)


def test_classified_and_photometry_commute_without_restoring_other_quantities():
    """Classification filtering preserves quantity filtering on the same claim."""
    measurement = photometry()
    burst = claim(
        "burst",
        propositions=[claims.Proposition(statement=claims.Class(name=claims.SciClass.LONG_GRB))],
        quantities=[normalized.normalize(redshift(0)), measurement],
    )
    optical = claim("optical", "burst", quantities=(photometry(),))
    unrelated = claim("unrelated", quantities=(photometry(),))
    parsed = Parsed([burst, unrelated, optical])
    expected = (burst.model_copy(update={"quantities": (measurement,)}),)

    assert parsed.classified(claims.SciClass.LONG_GRB).magnitudes().claims == expected
    assert parsed.magnitudes().classified(claims.SciClass.LONG_GRB).claims == expected


def test_connected_restores_hidden_connecting_claims():
    """Connections survive removal of the claim that carries both edges."""
    bridge = claim("bridge", "root", "optical")
    root = claim("root", quantities=(photometry(),))
    optical = claim("optical", quantities=(photometry(),))
    parsed = Parsed([root, bridge, optical])

    assert parsed.subject("root").connected().magnitudes().claims == (root, optical)
    assert parsed.magnitudes().subject("root").connected().claims == (root, bridge, optical)


def test_connected_restores_filtered_quantities_on_starting_subjects():
    """Navigation restores complete claims, including the starting subjects."""
    source = claim("source", quantities=(photometry(), normalized.normalize(redshift(0))))
    parsed = Parsed([source])

    filtered = parsed.magnitudes()
    restored = filtered.connected()

    assert restored.claims == (source,)
    assert restored.claims[0] is source
    assert len(filtered.collect("quantities")) == 1
    assert len(parsed.collect("quantities")) == 2
    assert filtered.context is restored.context is parsed.context


def test_connected_uses_all_classified_subjects_as_roots():
    """Each selected subject contributes its component, excluding unrelated ones."""
    first, second = (
        claim(identifier, propositions=[claims.Proposition(statement=claims.Class(name=claims.SciClass.GRB))])
        for identifier in ("first", "second")
    )
    first_related = claim("a", "first")
    second_related = claim("b", "second")
    parsed = Parsed([first, second_related, claim("unrelated"), second, first_related])

    assert parsed.classified(claims.SciClass.GRB).connected().claims == (first, second_related, second, first_related)


@pytest.mark.parametrize("view, kind", [("counterparts", "counterpart"), ("hosts", "host")])
def test_classified_before_navigation_selects_roots_after_navigation_selects_destinations(view, kind):
    """Classification filters the current claim, not connected claims."""
    burst = claim("burst", propositions=(claims.Proposition(statement=claims.Class(name=claims.SciClass.LONG_GRB)),))
    related = claim("related", propositions=(claims.Proposition(statement=claims.Relation(kind=kind, to="burst")),))
    parsed = Parsed([burst, related])

    assert getattr(parsed.classified(claims.SciClass.LONG_GRB), view)().claims == (related,)
    assert getattr(parsed, view)().classified(claims.SciClass.LONG_GRB).claims == ()


def test_hidden_exact_id_still_takes_precedence_over_alias():
    """Filtering out an exact match does not redirect a selector to an alias."""
    exact = claim("exact")
    alias = claim("alias", aliases=("exact",), quantities=(photometry(),))
    parsed = Parsed([exact, alias])

    assert parsed.subject("exact").magnitudes().claims == ()
    assert parsed.magnitudes().subject("exact").claims == ()


@pytest.mark.parametrize("selector", ["subject", "classified"])
def test_contextual_selectors_do_not_restore_an_empty_selection(selector):
    """Matching original context cannot bring excluded claims back."""
    source = claim("source", propositions=(claims.Proposition(statement=claims.Class(name=claims.SciClass.LONG_GRB)),))
    parsed = Parsed([source])
    identifier = claims.SciClass.LONG_GRB if selector == "classified" else "source"

    assert getattr(parsed.subject("missing"), selector)(identifier).claims == ()


def test_constructing_parsed_from_visible_claims_starts_a_new_context():
    """Explicit reconstruction limits future selectors to the supplied claims."""
    burst = claim("burst")
    optical = claim("optical", "burst", quantities=(photometry(),))
    view = Parsed([burst, optical]).magnitudes()

    assert view.connected().claims == (burst, optical)
    assert Parsed(view.claims).connected().claims == (optical,)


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
    """Selectors retain matching claims; collection deduplicates in order."""
    first = claim("first", quantities=tuple(mixed_quantities.values()))
    second = claim("second", quantities=tuple(reversed(first.quantities)))
    parsed = Parsed([first, second])
    view = getattr(parsed, accessor)()
    assert isinstance(view, Parsed)
    assert view.claims[0].quantities == tuple(mixed_quantities[name] for name in names)
    assert view.claims[1].quantities == tuple(mixed_quantities[name] for name in reversed(names))
    result = view.collect("quantities")
    expected = [mixed_quantities[name] for name in names]

    assert len(result) == len(expected)
    assert all(actual is original for actual, original in zip(result, expected))


@pytest.mark.parametrize(
    "accessor", ["localizations", "magnitudes", "detections", "redshifts", "he_fluxes", "he_fluences", "durations"]
)
def test_quantity_extractors_return_empty_without_matches(accessor):
    """Empty selections expose empty quantity tuples."""
    assert getattr(Parsed([]), accessor)().collect("quantities") == ()


def test_propositions_preserves_order_and_qualifiers_while_deduplicating():
    """Collection keeps the first equal proposition, including its metadata."""
    classification = claims.Proposition(statement=claims.Class(name=claims.SciClass.SN))
    relation = claims.Proposition(
        statement=claims.Not(statement=claims.Relation(kind="host", to="first")),
        qualifier=claims.Qualifier.UNCERTAIN,
    )
    first = claim("first", propositions=(classification, relation))
    second = claim("second", propositions=(classification,))

    result = Parsed([first, second]).collect("propositions")

    assert len(result) == 2
    assert result[0] is classification
    assert result[1] is relation
    assert second.propositions == (classification,)


def test_propositions_uses_only_current_claims():
    """A filtered view exposes only propositions on retained claims."""
    first = claim("first", propositions=(claims.Proposition(statement=claims.Class(name=claims.SciClass.SN)),))
    second = claim("second", propositions=(claims.Proposition(statement=claims.Class(name=claims.SciClass.STAR)),))
    parsed = Parsed([first, second])

    assert parsed.subject("first").connected().collect("propositions") == first.propositions
    assert parsed.subject("missing").connected().collect("propositions") == ()


def test_quantity_view_drops_other_types_and_empty_claims(mixed_quantities):
    """Type selection filters inside claims without modifying the originals."""
    source = claim(
        "source",
        "other",
        citations=[123],
        quantities=[mixed_quantities["redshift"], mixed_quantities["magnitude_limit"]],
    )
    unrelated = claim("other", quantities=(mixed_quantities["he_flux"],))
    parsed = Parsed([source, unrelated, claim("empty")])

    selected = parsed.magnitudes()

    assert selected.collect("subjects") == (source.subject,)
    assert selected.collect("quantities") == (mixed_quantities["magnitude_limit"],)
    assert selected.claims[0].propositions == source.propositions
    assert selected.claims[0].subject.citations == source.subject.citations
    assert selected.claims[0] is not source
    assert len(source.quantities) == 2
    assert len(parsed.claims) == 3
    assert selected.redshifts().claims == ()


def test_quantity_and_instrument_filters_compose_in_either_order():
    """Instrument and type filters select the same measurements in either order."""
    match = photometry(Instrument.SWIFT_BAT, upper_limit=True)
    other_type = normalized.normalize(event_time(0))
    source = claim("source", quantities=(photometry(Instrument.FERMI_GBM), match, other_type))
    parsed = Parsed([source])

    assert parsed.magnitudes().by(Instrument.SWIFT_BAT).collect("quantities") == (match,)
    assert parsed.by(Instrument.SWIFT_BAT).magnitudes().collect("quantities") == (match,)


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
    assert selected.magnitudes().collect("quantities") == source.quantities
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

    assert parsed.subject("burst").connected().subject("Alias counterpart").claims == (counterpart,)
    assert parsed.subject("Alias counterpart").connected().claims == (burst, counterpart)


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

    assert Parsed([first, second]).collect("aliases") == ("Shared", "First", "Second")


def test_aliases_uses_only_current_subjects():
    """Direct selection exposes only the selected subject's aliases."""
    parsed = Parsed([claim("a"), claim("b")])

    assert parsed.subject("a").collect("aliases") == ("Alias a",)
    assert parsed.subject("missing").collect("aliases") == ()


def test_aliases_is_empty_for_unnamed_subjects():
    """Subjects without aliases contribute no names."""
    source = claim("a", aliases=())

    assert Parsed([source]).collect("aliases") == ()


def test_magnitudes_selects_measurements_without_upper_limits(mixed_quantities):
    """Magnitude selection excludes limits and other quantity families."""
    source = claim("source", quantities=tuple(mixed_quantities.values()))
    limits = claim("limits", quantities=(mixed_quantities["magnitude_limit"],))
    parsed = Parsed([source, limits])

    result = parsed.magnitudes().measurements()

    assert result.collect("subjects") == (source.subject,)
    assert len(result.collect("quantities")) == 1
    assert result.collect("quantities")[0] is mixed_quantities["magnitude"]
    assert parsed.measurements().magnitudes().collect("quantities") == result.collect("quantities")
    assert len(source.quantities) == len(mixed_quantities)


def test_upper_limits_selects_limits_across_families(mixed_quantities):
    """Limit selection preserves magnitude and flux wrappers in source order."""
    source = claim("source", quantities=tuple(mixed_quantities.values()))
    measurements = claim("measurements", quantities=(mixed_quantities["magnitude"], mixed_quantities["he_flux"]))
    parsed = Parsed([source, measurements])

    result = parsed.upper_limits()

    assert result.collect("subjects") == (source.subject,)
    assert result.collect("quantities") == (
        mixed_quantities["magnitude_limit"],
        mixed_quantities["flux_limit"],
        mixed_quantities["radio_limit"],
    )


@pytest.mark.parametrize(
    "family, name",
    [
        ("magnitudes", "magnitude_limit"),
        ("he_fluxes", "flux_limit"),
        ("radio_fluxes", "radio_limit"),
    ],
)
def test_upper_limits_composes_with_quantity_families(mixed_quantities, family, name):
    """Family and limit filters can be applied in either order."""
    source = claim("source", quantities=tuple(mixed_quantities.values()))
    parsed = Parsed([source])

    assert getattr(parsed, family)().upper_limits().collect("quantities") == (mixed_quantities[name],)
    assert getattr(parsed.upper_limits(), family)().collect("quantities") == (mixed_quantities[name],)


@pytest.mark.parametrize("selector", ["magnitudes", "upper_limits"])
def test_measurement_selectors_return_empty_without_matches(mixed_quantities, selector):
    """Nonmatching claims and empty input yield empty views."""
    source = claim("source", quantities=(mixed_quantities["redshift"],))

    assert not getattr(Parsed([source]), selector)()
    assert not getattr(Parsed([]), selector)()


@pytest.mark.parametrize("kind", list(claims.RelationKind))
@pytest.mark.parametrize("negated", [False, True])
def test_relations_navigates_both_directions_including_negation(kind, negated):
    """Every relation connects both endpoints without changing propositions."""
    target = claim("target")
    relation = claims.Relation(kind=kind, to="target")
    statement = claims.Not(statement=relation) if negated else relation
    source = claim("source", propositions=(claims.Proposition(statement=statement),))
    parsed = Parsed([source, target])

    assert parsed.subject("source").neighbours().claims == (target,)
    assert parsed.subject("target").neighbours().claims == (source,)
    assert source.propositions[0].statement == statement
    assert target.propositions == ()


@pytest.mark.parametrize("view, kind", [("counterparts", "counterpart"), ("hosts", "host")])
def test_role_navigation_stops_at_direct_neighbors(view, kind):
    """A connection between bursts does not mix their counterparts or hosts."""
    second = claim("second")
    first = claim("first", propositions=(claims.Proposition(statement=claims.Relation(kind="other", to="second")),))
    first_related, second_related = (
        claim(identifier, propositions=[claims.Proposition(statement=claims.Relation(kind=kind, to=burst.subject.id))])
        for identifier, burst in (("first_related", first), ("second_related", second))
    )
    parsed = Parsed([first, second_related, second, first_related])

    assert getattr(parsed.subject("first"), view)().claims == (first_related,)
    assert getattr(parsed.subject("second"), view)().claims == (second_related,)
    assert getattr(parsed.subject("first_related"), view)().claims == ()


def test_relations_moves_one_step_and_can_return_to_the_start():
    """Navigation has no transitive expansion or visited-subject history."""
    first = claim("first", "middle")
    middle = claim("middle", "last")
    last = claim("last")
    parsed = Parsed([first, middle, last])

    assert parsed.subject("first").neighbours().claims == (middle,)
    assert parsed.subject("first").neighbours().neighbours().claims == (first, last)


@pytest.mark.parametrize("view", ["neighbours", "counterparts", "hosts"])
def test_navigation_keeps_empty_selection_empty(view):
    parsed = Parsed([claim("source", "target"), claim("target")])

    assert getattr(parsed.subject("missing"), view)().claims == ()


@pytest.mark.parametrize("view, kind", [("neighbours", "other"), ("counterparts", "counterpart"), ("hosts", "host")])
def test_navigation_restores_complete_destination_claims(view, kind):
    """Quantity filters select roots, not quantities at the destination."""
    root = claim("root", quantities=[photometry()])
    destination = claim(
        "destination",
        quantities=[normalized.normalize(redshift(0))],
        propositions=[claims.Proposition(statement=claims.Relation(kind=kind, to="root"))],
    )
    parsed = Parsed([root, destination])

    filtered = parsed.magnitudes()
    selected = getattr(filtered, view)()

    assert selected.claims == (destination,)
    assert selected.claims[0] is destination
    assert filtered.claims[0].quantities == root.quantities
    assert filtered.claims[0].subject is root.subject
    assert selected.context is filtered.context is parsed.context
    assert parsed.claims == (root, destination)
    assert selected.magnitudes().claims == ()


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
        assert parsed.neighbours().claims == (target,)
    else:
        assert parsed.context is parsed.claims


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

    assert parsed.claims == ()
    assert parsed.context == (source,)
    assert parsed.subject("source").claims == ()
    assert parsed.connected().claims == ()


def test_parsed_accepts_filtered_claim_against_complete_context():
    """Context membership compares subject IDs, not full claim contents."""
    source = claim(
        "source",
        propositions=(claims.Proposition(statement=claims.Class(name=claims.SciClass.SN)),),
        quantities=(photometry(), normalized.normalize(redshift(0))),
    )
    filtered = source.model_copy(update={"quantities": source.quantities[:1], "propositions": ()})

    parsed = Parsed([filtered], context=[source])

    assert parsed.claims == (filtered,)
    assert parsed.context == (source,)


def test_parsed_allows_repeated_visible_subject_ids():
    """One context subject ID can back multiple visible claims."""
    first = claim("source", aliases=("First",))
    second = claim("source", aliases=("Second",))
    parsed = Parsed([first, second], context=[claim("source")])

    assert parsed.claims == (first, second)
    assert parsed.collect("aliases", by="subject") == {"source": ("First", "Second")}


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

    assert parsed.claims == (source,)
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

    assert parsed.claims == (source,)
    assert parsed.context is parsed.claims


def test_replace_and_derived_views_share_context():
    """Explicit construction works with replace and chained view operations."""
    classification = claims.Proposition(statement=claims.Class(name=claims.SciClass.SN))
    source = claim("source", propositions=(classification,), quantities=(photometry(),))
    target = claim("target")
    parsed = Parsed([source, target])

    replaced = replace(parsed, claims=[source])
    filtered = parsed.classifications().magnitudes()
    navigated = filtered.connected()

    assert replaced.claims == (source,)
    assert replaced.context is filtered.context is navigated.context is parsed.context


def test_parsed_keeps_identity_equality():
    """Equal claims and context do not make separate views equal."""
    source = claim("source")
    first, second = Parsed([source]), Parsed([source])

    assert first == first
    assert first != second
    assert first != first.subject("source")


@pytest.mark.parametrize("field", ["claims", "context"])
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
        "measurements",
        "upper_limits",
        "localizations",
        "magnitudes",
        "detections",
        "redshifts",
        "he_fluxes",
        "he_fluences",
        "durations",
    ],
)
def test_quantity_filters_keep_tuple_collections(mixed_quantities, selector):
    """Copy updates preserve tuple quantities and share unchanged metadata."""
    source = claim("source", "target", citations=[123], quantities=list(mixed_quantities.values()))
    parsed = Parsed([source])

    filtered = getattr(parsed, selector)()

    assert isinstance(filtered.claims, tuple)
    assert filtered.context is parsed.context
    assert isinstance(filtered.claims[0].quantities, tuple)
    assert filtered.claims[0].subject is source.subject
    assert filtered.claims[0].propositions is source.propositions


@pytest.fixture
def collection_sample():
    """Claims with shared values and a repeated subject ID."""
    first_quantity = photometry(Instrument.SWIFT_BAT)
    second_quantity = photometry(Instrument.FERMI_GBM)
    classification = claims.Proposition(statement=claims.Class(name=claims.SciClass.SN))
    relation = claims.Proposition(statement=claims.Relation(kind="host", to="a"))
    first = claim(
        "a", aliases=("A", "Shared"), citations=(10, 20), propositions=(classification,), quantities=(first_quantity,)
    )
    second = claim(
        "b", aliases=("Shared", "B"), citations=(20, 30), propositions=(relation,), quantities=(second_quantity,)
    )
    repeated = claim(
        "a",
        aliases=("A", "Again"),
        citations=(30,),
        propositions=(classification,),
        quantities=(second_quantity, first_quantity),
    )
    expected = {
        "claims": ((first, second, repeated), {"a": (first, repeated), "b": (second,)}),
        "subjects": (
            (first.subject, second.subject, repeated.subject),
            {"a": (first.subject, repeated.subject), "b": (second.subject,)},
        ),
        "quantities": (
            (first_quantity, second_quantity),
            {"a": (first_quantity, second_quantity), "b": (second_quantity,)},
        ),
        "propositions": ((classification, relation), {"a": (classification,), "b": (relation,)}),
        "aliases": (("A", "Shared", "B", "Again"), {"a": ("A", "Shared", "Again"), "b": ("Shared", "B")}),
        "citations": ((10, 20, 30), {"a": (10, 20, 30), "b": (20, 30)}),
        "instruments": (
            (Instrument.SWIFT_BAT, Instrument.FERMI_GBM),
            {"a": (Instrument.SWIFT_BAT, Instrument.FERMI_GBM), "b": (Instrument.FERMI_GBM,)},
        ),
    }
    return Parsed([first, second, repeated]), expected


@pytest.mark.parametrize(
    "field", ["claims", "subjects", "quantities", "propositions", "aliases", "citations", "instruments"]
)
def test_collect_fields(collection_sample, field):
    """Every field collects flat or grouped values from visible claims."""
    parsed, expected = collection_sample
    flat, grouped = expected[field]

    assert parsed.collect(field) == flat
    assert parsed.collect(field, by="subject") == grouped
    assert list(parsed.collect(field, by="subject")) == ["a", "b"]


@pytest.mark.parametrize(
    "field", ["claims", "subjects", "quantities", "propositions", "aliases", "citations", "instruments"]
)
def test_collect_empty_views(collection_sample, field):
    """An empty view has no flat values or subject groups."""
    parsed, _ = collection_sample
    empty = parsed.subject("missing")

    assert empty.collect(field) == ()
    assert empty.collect(field, by="subject") == {}


def test_collect_deduplicates_equal_objects_and_keeps_first_instance():
    """Equality, rather than identity, chooses the first claim and value."""
    first_quantity = normalized.normalize(redshift(0))
    equal_quantity = normalized.normalize(redshift(0))
    first_proposition = claims.Proposition(statement=claims.Class(name=claims.SciClass.SN))
    equal_proposition = claims.Proposition(statement=claims.Class(name=claims.SciClass.SN))
    first = claim("a", propositions=(first_proposition,), quantities=(first_quantity,))
    equal = claim("a", propositions=(equal_proposition,), quantities=(equal_quantity,))
    parsed = Parsed([first, equal])

    assert first is not equal and first == equal
    assert first_quantity is not equal_quantity and first_quantity == equal_quantity
    assert first_proposition is not equal_proposition and first_proposition == equal_proposition
    assert parsed.collect("claims")[0] is first
    assert parsed.collect("subjects")[0] is first.subject
    assert parsed.collect("quantities")[0] is first_quantity
    assert parsed.collect("propositions")[0] is first_proposition
    assert all(
        len(values) == 1
        for values in (
            parsed.collect("claims"),
            parsed.collect("subjects"),
            parsed.collect("quantities"),
            parsed.collect("propositions"),
        )
    )
    assert parsed.claims == (first, equal)


def test_collect_keeps_equal_measurements_with_different_references():
    source = redshift(0)
    first = normalized.normalize(source, segments=[Segment(id=0, value="first", kind="other", reference=(0, 6))])
    same = normalized.normalize(source, segments=[Segment(id=0, value="first", kind="other", reference=(0, 6))])
    later = normalized.normalize(source, segments=[Segment(id=0, value="later", kind="other", reference=(20, 25))])
    parsed = Parsed([claim("a", quantities=(first, same, later))])

    assert first == same and hash(first) == hash(same)
    assert first != later
    assert len({first, same, later}) == 2
    assert parsed.collect("quantities") == (first, later)
    assert parsed.collect("quantities", by="subject") == {"a": (first, later)}


def test_collect_group_deduplication_is_independent_and_merges_repeated_ids():
    """Equal values can occur in both groups, and later claims extend a group."""
    first = normalized.normalize(redshift(0))
    equal = normalized.normalize(redshift(0))
    later = photometry(Instrument.SWIFT_BAT)
    parsed = Parsed(
        [
            claim("a", quantities=(first,)),
            claim("empty"),
            claim("b", quantities=(equal,)),
            claim("a", quantities=(equal, later)),
        ]
    )

    grouped = parsed.collect("quantities", by="subject")

    assert list(grouped) == ["a", "empty", "b"]
    assert grouped == {"a": (first, later), "empty": (), "b": (equal,)}
    assert grouped["a"][0] is first
    assert grouped["b"][0] is equal
    grouped["a"] = ()
    assert parsed.collect("quantities", by="subject")["a"] == (first, later)


def test_collect_groups_include_subjects_without_values():
    """Visible subjects contribute empty groups to value collections."""
    parsed = Parsed([claim("empty", aliases=(), citations=()), claim("filled", aliases=("F",), citations=(12,))])

    for field in ("quantities", "propositions", "aliases", "citations", "instruments"):
        assert parsed.collect(field, by="subject")["empty"] == ()


def test_collect_rejects_unknown_fields_and_grouping_options():
    """Invalid options fail even when the view is empty."""
    parsed = Parsed([])

    with pytest.raises(ValueError, match="Unsupported collection field: 'missing'"):
        parsed.collect("missing")
    with pytest.raises(ValueError, match="Unsupported collection grouping: 'claim'"):
        parsed.collect("quantities", by="claim")
    for field in ("claims", "subjects", "quantities", "propositions", "aliases", "citations", "instruments"):
        with pytest.raises(ValueError, match="Unsupported collection grouping: 'claim'"):
            parsed.collect(field, by="claim")


def test_collection_uses_filtered_claims_and_leaves_context_unchanged():
    """Filtering changes collected values without changing original claims."""
    redshift_quantity = normalized.normalize(redshift(0))
    magnitude_quantity = photometry(Instrument.SWIFT_BAT)
    classification = claims.Proposition(statement=claims.Class(name=claims.SciClass.SN))
    relation = claims.Proposition(statement=claims.Relation(kind="host", to="target"))
    source = claim(
        "source", propositions=(classification, relation), quantities=(redshift_quantity, magnitude_quantity)
    )
    target = claim("target")
    parsed = Parsed([source, target])

    filtered = parsed.redshifts().relations()

    assert filtered.collect("quantities") == (redshift_quantity,)
    assert filtered.collect("propositions") == (relation,)
    assert filtered.collect("instruments") == ()
    assert filtered.context is parsed.context
    assert parsed.claims == (source, target)
    assert source.propositions == (classification, relation)
    assert source.quantities == (redshift_quantity, magnitude_quantity)


def test_collect_instruments_looks_through_upper_limits():
    """Wrapped quantities contribute their underlying instruments."""
    limit = photometry(Instrument.FERMI_GBM, Instrument.SWIFT_BAT, upper_limit=True)
    parsed = Parsed([claim("source", quantities=(limit,))])

    assert parsed.upper_limits().collect("instruments") == (Instrument.FERMI_GBM, Instrument.SWIFT_BAT)
    assert parsed.upper_limits().collect("instruments", by="subject") == {
        "source": (Instrument.FERMI_GBM, Instrument.SWIFT_BAT)
    }


def test_collect_propositions_keeps_distinct_metadata_and_statements():
    """Qualifier, negation, and statement are part of proposition equality."""
    statement = claims.Class(name=claims.SciClass.SN)
    asserted = claims.Proposition(statement=statement)
    uncertain = claims.Proposition(statement=statement, qualifier=claims.Qualifier.UNCERTAIN)
    negated = claims.Proposition(statement=claims.Not(statement=statement))
    different = claims.Proposition(statement=claims.Class(name=claims.SciClass.STAR))
    duplicate = claims.Proposition(statement=claims.Class(name=claims.SciClass.SN))
    parsed = Parsed([claim("source", propositions=(asserted, uncertain, negated, different, duplicate))])

    result = parsed.collect("propositions")

    assert result == (asserted, uncertain, negated, different)
    assert result[0] is asserted


@pytest.mark.parametrize("selector", ["classifications", "relations"])
def test_proposition_selectors_keep_original_propositions_and_metadata(selector):
    """Selectors retain matching propositions, including repeats and negation."""
    classification = claims.Proposition(statement=claims.Class(name=claims.SciClass.SN))
    negated_classification = claims.Proposition(
        statement=claims.Not(statement=claims.Class(name=claims.SciClass.STAR)),
        qualifier=claims.Qualifier.UNCERTAIN,
    )
    relation = claims.Proposition(statement=claims.Relation(kind="host", to="target"))
    negated_relation = claims.Proposition(
        statement=claims.Not(statement=claims.Relation(kind="counterpart", to="target")),
        qualifier=claims.Qualifier.UNCERTAIN,
    )
    quantity = photometry(Instrument.SWIFT_BAT)
    source = claim(
        "source",
        propositions=(classification, relation, negated_classification, negated_relation, classification),
        quantities=(quantity,),
        citations=(123,),
    )
    parsed = Parsed([source, claim("empty")])

    selected = getattr(parsed, selector)()
    expected = (
        (classification, negated_classification, classification)
        if selector == "classifications"
        else (relation, negated_relation)
    )

    assert len(selected.claims) == 1
    assert selected.claims[0].propositions == expected
    assert isinstance(selected.claims[0].propositions, tuple)
    assert all(actual is original for actual, original in zip(selected.claims[0].propositions, expected))
    assert selected.claims[0].subject is source.subject
    assert selected.claims[0].quantities is source.quantities
    assert selected.context is parsed.context
    assert source.propositions[0] is source.propositions[-1]
    assert selected.collect("propositions") == tuple(dict.fromkeys(expected))


def test_proposition_and_quantity_selectors_compose():
    """Both filter orders retain only matching values in a surviving claim."""
    classification = claims.Proposition(statement=claims.Class(name=claims.SciClass.SN))
    relation = claims.Proposition(statement=claims.Relation(kind="host", to="target"))
    redshift_quantity = normalized.normalize(redshift(0))
    other_quantity = photometry()
    source = claim("source", propositions=(classification, relation), quantities=(redshift_quantity, other_quantity))
    parsed = Parsed([source])

    assert parsed.classifications().redshifts().claims == parsed.redshifts().classifications().claims
    assert parsed.relations().redshifts().collect("propositions") == (relation,)
    assert parsed.redshifts().classifications().collect("quantities") == (redshift_quantity,)
    assert parsed.classifications().relations().claims == ()


def test_navigation_restores_complete_claims_after_proposition_filtering():
    """Navigation retrieves original propositions and quantities from context."""
    classification = claims.Proposition(statement=claims.Class(name=claims.SciClass.SN))
    relation = claims.Proposition(statement=claims.Relation(kind="host", to="target"))
    source = claim("source", propositions=(classification, relation), quantities=(photometry(),))
    target = claim("target")
    parsed = Parsed([source, target])

    filtered = parsed.classifications()
    restored = filtered.connected()

    assert filtered.collect("propositions") == (classification,)
    assert restored.claims == (source, target)
    assert restored.claims[0] is source
    assert restored.collect("propositions") == (classification, relation)
    assert restored.context is filtered.context is parsed.context


def test_uncertainty_controls_default_to_including_uncertain_propositions():
    """Omitting the option has the same effect as passing True."""
    uncertain_class = claims.Proposition(
        statement=claims.Class(name=claims.SciClass.SN), qualifier=claims.Qualifier.UNCERTAIN
    )
    uncertain_counterpart = claims.Proposition(
        statement=claims.Relation(kind="counterpart", to="target"), qualifier=claims.Qualifier.UNCERTAIN
    )
    uncertain_host = claims.Proposition(
        statement=claims.Relation(kind="host", to="target"), qualifier=claims.Qualifier.UNCERTAIN
    )
    source = claim("source", propositions=(uncertain_class, uncertain_counterpart, uncertain_host))
    parsed = Parsed([source, claim("target")])

    for name in ("classifications", "relations", "neighbours", "connected", "counterparts", "hosts"):
        view = parsed.subject("target") if name in {"neighbours", "connected", "counterparts", "hosts"} else parsed
        assert getattr(view, name)().claims == getattr(view, name)(include_uncertain=True).claims
    assert (
        parsed.classified(claims.SciClass.SN).claims
        == parsed.classified(claims.SciClass.SN, include_uncertain=True).claims
    )


@pytest.mark.parametrize(
    "selector, statement",
    [
        ("classifications", claims.Class(name=claims.SciClass.SN)),
        ("relations", claims.Relation(kind="host", to="target")),
    ],
)
def test_proposition_selectors_exclude_uncertain_positive_and_negated_propositions(selector, statement):
    """Certainty narrows propositions inside claims without changing source data."""
    asserted = claims.Proposition(statement=statement)
    asserted_negated = claims.Proposition(statement=claims.Not(statement=statement))
    uncertain = claims.Proposition(statement=statement, qualifier=claims.Qualifier.UNCERTAIN)
    uncertain_negated = claims.Proposition(
        statement=claims.Not(statement=statement), qualifier=claims.Qualifier.UNCERTAIN
    )
    source = claim(
        "source", propositions=(asserted, uncertain, asserted_negated, uncertain_negated), quantities=(photometry(),)
    )
    uncertain_only = claim("uncertain_only", propositions=(uncertain, uncertain_negated))
    parsed = Parsed([source, uncertain_only])

    selected = getattr(parsed, selector)(include_uncertain=False)

    assert len(selected.claims) == 1
    assert selected.claims[0].propositions == (asserted, asserted_negated)
    assert selected.claims[0].propositions[0] is asserted
    assert selected.claims[0].propositions[1] is asserted_negated
    assert selected.claims[0].subject is source.subject
    assert selected.claims[0].quantities is source.quantities
    assert selected.context is parsed.context
    assert source.propositions == (asserted, uncertain, asserted_negated, uncertain_negated)
    assert getattr(Parsed([uncertain_only]), selector)(include_uncertain=False).claims == ()


def test_classified_requires_asserted_match_without_stripping_visible_claims():
    """An asserted positive class selects its whole visible claim."""
    uncertain = claims.Proposition(
        statement=claims.Class(name=claims.SciClass.SN), qualifier=claims.Qualifier.UNCERTAIN
    )
    asserted = claims.Proposition(statement=claims.Class(name=claims.SciClass.SN))
    negated = claims.Proposition(statement=claims.Not(statement=claims.Class(name=claims.SciClass.SN)))
    unrelated = claims.Proposition(statement=claims.Class(name=claims.SciClass.STAR))
    uncertain_only = claim("uncertain", propositions=(uncertain,))
    negated_only = claim("negated", propositions=(negated,))
    matched = claim("matched", propositions=(uncertain, asserted, negated, unrelated), quantities=(photometry(),))
    parsed = Parsed([uncertain_only, negated_only, matched])

    selected = parsed.classified(claims.SciClass.SN, include_uncertain=False)

    assert selected.claims == (matched,)
    assert selected.claims[0] is matched
    assert selected.context is parsed.context
    assert parsed.classified(claims.SciClass.SN).claims == (uncertain_only, matched)


def test_neighbours_excludes_uncertain_edges_in_both_directions():
    """An uncertain relation does not create either one-step direction."""
    uncertain = claims.Proposition(
        statement=claims.Relation(kind="other", to="target"), qualifier=claims.Qualifier.UNCERTAIN
    )
    source = claim("source", propositions=(uncertain,))
    target = claim("target")
    parsed = Parsed([source, target])

    assert parsed.subject("source").neighbours(include_uncertain=False).claims == ()
    assert parsed.subject("target").neighbours(include_uncertain=False).claims == ()
    assert parsed.subject("source").neighbours().claims == (target,)
    assert parsed.subject("target").neighbours().claims == (source,)


def test_connected_avoids_uncertain_bridges_but_follows_asserted_paths():
    """An alternative asserted route can reach a node despite an uncertain edge."""

    def relation(to, qualifier=claims.Qualifier.ASSERTED):
        return claims.Proposition(statement=claims.Relation(kind="other", to=to), qualifier=qualifier)

    root = claim("root", propositions=(relation("bridge", claims.Qualifier.UNCERTAIN), relation("alternative")))
    alternative = claim("alternative", propositions=(relation("bridge"),))
    bridge = claim("bridge", propositions=(relation("tail", claims.Qualifier.UNCERTAIN),))
    tail = claim("tail")
    parsed = Parsed([root, alternative, bridge, tail])

    assert parsed.subject("root").connected(include_uncertain=False).claims == (root, alternative, bridge)
    assert parsed.subject("root").connected().claims == parsed.claims


def test_asserted_negated_relations_remain_traversable_without_uncertainty():
    """Negation and certainty are independent for bidirectional navigation."""
    negated = claims.Proposition(statement=claims.Not(statement=claims.Relation(kind="host", to="target")))
    source = claim("source", propositions=(negated,))
    target = claim("target")
    parsed = Parsed([source, target])

    assert parsed.subject("source").neighbours(include_uncertain=False).claims == (target,)
    assert parsed.subject("target").connected(include_uncertain=False).claims == (source, target)
    assert parsed.subject("target").hosts(include_uncertain=False).claims == ()


@pytest.mark.parametrize("method, kind", [("counterparts", "counterpart"), ("hosts", "host")])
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

    assert getattr(parsed.subject("target"), method)(include_uncertain=False).claims == (asserted,)
    assert getattr(parsed.subject("target"), method)().claims == (asserted, uncertain)
    assert getattr(parsed.subject("outgoing"), method)(include_uncertain=False).claims == (target,)


def test_navigation_returns_complete_claims_with_uncertain_propositions():
    """Certainty limits edges but leaves destination claims complete."""
    edge = claims.Proposition(statement=claims.Relation(kind="counterpart", to="target"))
    uncertain = claims.Proposition(
        statement=claims.Class(name=claims.SciClass.SN), qualifier=claims.Qualifier.UNCERTAIN
    )
    source = claim("source", propositions=(edge, uncertain), quantities=(photometry(),))
    target = claim("target")
    parsed = Parsed([source, target])

    selected = parsed.subject("target").neighbours(include_uncertain=False)

    assert selected.claims == (source,)
    assert selected.claims[0] is source
    assert selected.collect("propositions") == (edge, uncertain)
    assert selected.collect("quantities") == source.quantities
    assert selected.context is parsed.context
    assert source.propositions == (edge, uncertain)


def test_restricted_navigation_keeps_isolated_roots_and_empty_views():
    """Connected includes roots even when there are no allowed edges."""
    isolated = claim("isolated")
    parsed = Parsed([isolated])

    assert parsed.connected(include_uncertain=False).claims == (isolated,)
    assert parsed.neighbours(include_uncertain=False).claims == ()
    assert Parsed([]).connected(include_uncertain=False).claims == ()
    assert Parsed([]).neighbours(include_uncertain=False).claims == ()

    assert parsed.connected(include_uncertain=False, include_negated=False).claims == (isolated,)
    assert parsed.neighbours(include_uncertain=False, include_negated=False).claims == ()
    assert Parsed([]).connected(include_uncertain=False, include_negated=False).claims == ()
    assert Parsed([]).neighbours(include_uncertain=False, include_negated=False).claims == ()


@pytest.mark.parametrize(
    "method, include_negated",
    [
        ("classifications", True),
        ("relations", True),
        ("classified", False),
        ("neighbours", True),
        ("connected", True),
        ("counterparts", False),
        ("hosts", False),
    ],
)
def test_negation_control_defaults_match_existing_behavior(method, include_negated):
    """Omitted negation control uses each method's established polarity."""
    source = claim(
        "source",
        propositions=(
            claims.Proposition(statement=claims.Class(name=claims.SciClass.GRB)),
            claims.Proposition(statement=claims.Not(statement=claims.Class(name=claims.SciClass.GRB))),
            claims.Proposition(statement=claims.Not(statement=claims.Relation(kind="host", to="target"))),
        ),
    )
    parsed = Parsed([source, claim("target")])
    view = parsed.subject("target") if method in {"neighbours", "connected", "counterparts", "hosts"} else parsed
    args = (claims.SciClass.GRB,) if method == "classified" else ()

    assert (
        getattr(view, method)(*args).claims
        == getattr(view, method)(*args, include_uncertain=True, include_negated=include_negated).claims
    )


@pytest.mark.parametrize(
    "selector, statement, other",
    [
        ("classifications", claims.Class(name=claims.SciClass.GRB), claims.Relation(kind="host", to="target")),
        ("relations", claims.Relation(kind="host", to="target"), claims.Class(name=claims.SciClass.GRB)),
    ],
)
@pytest.mark.parametrize("include_uncertain", [False, True])
@pytest.mark.parametrize("include_negated", [False, True])
def test_proposition_filters_apply_certainty_and_negation_independently(
    selector, statement, other, include_uncertain, include_negated
):
    """Filters keep original matching objects and leave claims unchanged."""
    propositions = (
        claims.Proposition(statement=statement),
        claims.Proposition(statement=claims.Not(statement=statement)),
        claims.Proposition(statement=statement, qualifier=claims.Qualifier.UNCERTAIN),
        claims.Proposition(statement=claims.Not(statement=statement), qualifier=claims.Qualifier.UNCERTAIN),
        claims.Proposition(statement=other),
    )
    quantity = photometry()
    source = claim("source", propositions=propositions, quantities=(quantity,))
    parsed = Parsed([source, claim("target")])
    expected = tuple(
        proposition
        for proposition in propositions[:4]
        if (include_uncertain or proposition.qualifier == claims.Qualifier.ASSERTED)
        and (include_negated or not isinstance(proposition.statement, claims.Not))
    )

    selected = getattr(parsed, selector)(include_uncertain=include_uncertain, include_negated=include_negated)

    assert len(selected.claims) == 1
    assert selected.claims[0].propositions == expected
    assert all(actual is original for actual, original in zip(selected.claims[0].propositions, expected))
    assert selected.claims[0].quantities == (quantity,)
    assert selected.claims[0].subject is source.subject
    assert selected.context is parsed.context
    assert source.propositions == propositions


@pytest.mark.parametrize(
    "selector, statement",
    [
        ("classifications", claims.Class(name=claims.SciClass.GRB)),
        ("relations", claims.Relation(kind="host", to="target")),
    ],
)
def test_proposition_filters_drop_claims_with_only_excluded_negations(selector, statement):
    """A claim disappears when all statements have excluded polarity."""
    source = claim("source", propositions=(claims.Proposition(statement=claims.Not(statement=statement)),))

    assert getattr(Parsed([source]), selector)(include_negated=False).claims == ()


@pytest.mark.parametrize("qualifier", list(claims.Qualifier))
@pytest.mark.parametrize("include_uncertain", [False, True])
@pytest.mark.parametrize("include_negated", [False, True])
def test_classified_can_select_an_exact_negated_class_without_stripping_claim(
    qualifier, include_uncertain, include_negated
):
    """Enabling negation matches rejection while retaining the whole claim."""
    rejected = claims.Proposition(
        statement=claims.Not(statement=claims.Class(name=claims.SciClass.GRB)), qualifier=qualifier
    )
    other = claims.Proposition(statement=claims.Class(name=claims.SciClass.STAR))
    quantity = photometry()
    source = claim("source", propositions=(rejected, other), quantities=(quantity,))
    parsed = Parsed([source])

    selected = parsed.classified(
        claims.SciClass.GRB, include_uncertain=include_uncertain, include_negated=include_negated
    )

    expected = (source,) if include_negated and (include_uncertain or qualifier == claims.Qualifier.ASSERTED) else ()
    assert selected.claims == expected
    assert selected.context is parsed.context
    assert parsed.classified(claims.SciClass.SN, include_negated=True).claims == ()
    assert source.propositions == (rejected, other)
    assert source.quantities == (quantity,)


@pytest.mark.parametrize("include_uncertain", [False, True])
@pytest.mark.parametrize("include_negated", [False, True])
def test_neighbours_filters_relation_edges_in_both_directions(include_uncertain, include_negated):
    """Polarity and certainty control one-step edges from either endpoint."""
    sources = []
    for qualifier in claims.Qualifier:
        for negated in (False, True):
            identifier = f"{qualifier.value}-{negated}"
            relation = claims.Relation(kind="other", to="target")
            statement = claims.Not(statement=relation) if negated else relation
            edge = claims.Proposition(statement=statement, qualifier=qualifier)
            extra = claims.Proposition(statement=claims.Class(name=claims.SciClass.STAR))
            sources.append(claim(identifier, propositions=(edge, extra)))
    parsed = Parsed([*sources, claim("target")])
    expected = tuple(
        source
        for source in sources
        if (include_uncertain or source.propositions[0].qualifier == claims.Qualifier.ASSERTED)
        and (include_negated or not isinstance(source.propositions[0].statement, claims.Not))
    )
    options = {"include_uncertain": include_uncertain, "include_negated": include_negated}

    assert parsed.subject("target").neighbours(**options).claims == expected
    for source in sources:
        assert parsed.subject(source.subject.id).neighbours(**options).claims == (
            (parsed.claims[-1],) if source in expected else ()
        )
    assert all(
        found is original for found, original in zip(parsed.subject("target").neighbours(**options).claims, expected)
    )


def test_connected_excludes_negated_bridge_but_follows_positive_alternative():
    """An allowed alternate path can cross a component without a negated edge."""
    root = claim(
        "root",
        propositions=(
            claims.Proposition(statement=claims.Not(statement=claims.Relation(kind="other", to="bridge"))),
            claims.Proposition(statement=claims.Relation(kind="other", to="alternative")),
        ),
    )
    alternative = claim(
        "alternative", propositions=(claims.Proposition(statement=claims.Relation(kind="other", to="bridge")),)
    )
    bridge = claim(
        "bridge",
        propositions=(claims.Proposition(statement=claims.Not(statement=claims.Relation(kind="other", to="tail"))),),
    )
    tail = claim("tail")
    parsed = Parsed([root, alternative, bridge, tail])

    assert parsed.subject("root").connected(include_negated=False).claims == (root, alternative, bridge)
    assert parsed.subject("root").connected(include_uncertain=False, include_negated=False).claims == (
        root,
        alternative,
        bridge,
    )
    assert parsed.subject("root").connected().claims == parsed.claims


@pytest.mark.parametrize("method, kind", [("counterparts", "counterpart"), ("hosts", "host")])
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

    assert getattr(parsed.subject("target"), method)(**options).claims == expected
    assert getattr(parsed.subject("outgoing"), method)(**options).claims == (target,)
    assert getattr(parsed.subject(sources[0].subject.id), method)(**options).claims == ()


def test_negation_options_are_local_and_navigation_restores_complete_claims():
    """A later traversal uses context and its own default edge policy."""
    classification = claims.Proposition(statement=claims.Class(name=claims.SciClass.GRB))
    negated_relation = claims.Proposition(statement=claims.Not(statement=claims.Relation(kind="other", to="target")))
    source = claim("source", propositions=(classification, negated_relation), quantities=(photometry(),))
    target = claim("target")
    parsed = Parsed([source, target])

    filtered = parsed.classifications(include_negated=False)
    restricted = filtered.connected(include_negated=False)
    restored = filtered.connected()

    assert restricted.claims == (source,)
    assert restored.claims == (source, target)
    assert restored.claims[0] is source
    assert restored.claims[0].propositions == (classification, negated_relation)
    assert restored.claims[0].quantities == source.quantities
    assert restored.context is filtered.context is parsed.context
