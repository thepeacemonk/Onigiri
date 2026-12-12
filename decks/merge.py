from anki.collection import Collection, OpChanges
from anki.decks import DEFAULT_DECK_ID, DeckId
from anki.utils import ids2str


class MergeError(ValueError):
    """The selected decks can no longer be merged as requested."""


def _deck_names(col: Collection) -> dict[DeckId, str]:
    return {DeckId(deck.id): deck.name for deck in col.decks.all_names_and_ids()}


def _has_ancestor(name: str, ancestors: set[str]) -> bool:
    while (name := name.rpartition("::")[0]):
        if name in ancestors:
            return True
    return False


def _destinations(
    col: Collection, selected: set[DeckId], names: dict[DeckId, str]
) -> list[tuple[DeckId, str]]:
    if len(selected) < 2 or not selected <= names.keys():
        raise MergeError("deck_merge_selection_changed")

    normal = {deck.id for deck in col.decks.all_names_and_ids(include_filtered=False)}
    if not selected <= normal:
        raise MergeError("deck_merge_filtered")

    selected_names = {names[did] for did in selected}
    return [
        (did, name)
        for did, name in names.items()
        if did in selected
        and (DEFAULT_DECK_ID not in selected or did == DEFAULT_DECK_ID)
        and not _has_ancestor(name, selected_names)
    ]


def merge_destinations(col: Collection, selected: list[DeckId]) -> list[tuple[DeckId, str]]:
    destinations = _destinations(col, set(selected), _deck_names(col))
    if not destinations:
        raise MergeError("deck_merge_invalid_destination")
    return destinations


def merge_decks(
    col: Collection, selected: list[DeckId], target: DeckId, undo_label: str
) -> OpChanges:
    names = _deck_names(col)
    selected_ids = set(selected)
    if target not in dict(_destinations(col, selected_ids, names)):
        raise MergeError("deck_merge_invalid_destination")

    sources = selected_ids - {target}
    source_names = {names[did] for did in sources}
    # A selected branch may be nested inside an unselected one. Move the
    # deepest preserved children first so each keeps its own subtree.
    preserved_children = [
        did for did, name in names.items()
        if did not in selected_ids and name.rpartition("::")[0] in source_names
    ]
    preserved_children.sort(key=lambda did: names[did].count("::"), reverse=True)

    # odid is the home deck of a card temporarily studying in a filtered deck.
    source_ids = ids2str(sources)
    card_ids = col.db.list(
        f"select id from cards where did in {source_ids} or odid in {source_ids}"
    )

    step = col.add_custom_undo_entry(undo_label)
    try:
        if preserved_children:
            col.decks.reparent(preserved_children, target)
        if card_ids:
            col.set_deck(card_ids, target)

        # Anki removes descendants and cards recursively. Verify that only
        # empty source decks are eligible before calling its removal operation.
        updated_names = _deck_names(col)
        removed_names = {updated_names[did] for did in sources}
        if (
            any(_has_ancestor(name, removed_names)
                for did, name in updated_names.items() if did not in sources)
            or col.decks.card_count(sources, include_subdecks=False)
        ):
            raise RuntimeError("Merge sources still contain cards or unselected decks")

        if col.decks.remove(list(sources)).count:
            raise RuntimeError("Removing merge sources unexpectedly removed cards")
        return col.merge_undo_entries(step)
    except Exception:
        col.merge_undo_entries(step)
        col.undo()
        # Discard the partially executed redo while retaining earlier undo entries.
        col.add_custom_undo_entry(undo_label)
        col.undo()
        raise
