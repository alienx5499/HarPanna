import pytest
from hypothesis import given
from hypothesis import strategies as st

from pagereader.domain.books import Fault, Known, Scan, Sheet
from pagereader.domain.errors import CannotContinue
from pagereader.domain.pages import Damage
from pagereader.domain.planting import APART, Kind, KnownBook, KnownPage, plant


def book(name: str, group: str, *kinds: Kind, real_faults: tuple[Known, ...] = ()) -> KnownBook:
    """Printed numbers start at 3. Only written pages carry one, and page 6 of the document has lost it."""
    pages = tuple(
        KnownPage(place + 2 if kind is Kind.WRITTEN and place != 6 else None, kind)
        for place, kind in enumerate(kinds, start=1)
    )
    return KnownBook(name, group, pages, real_faults)


W = Kind.WRITTEN
REAL = (Known(Fault.REPEATED, 14), Known(Fault.MISSING, 6))
BOOKS = [
    book("algebra", "maths", *[W] * 8, Kind.GRAPH, *[W] * 4),
    book("geometry", "maths", *[W] * 22, real_faults=REAL),
    book("maps", "humanities", *[W] * 9, Kind.MAP, Kind.COVER, *[W] * 3),
    book("wars", "humanities", *[W] * 12),
]
PAGES = {(known.document, place): page for known in BOOKS for place, page in enumerate(known.pages, start=1)}
GROUPS = {known.document: known.group for known in BOOKS}

PLANTED = (Fault.MISSING, Fault.REPEATED, Fault.FOREIGN, Fault.UNREADABLE, Fault.SWAPPED)

seeds = given(st.integers(0, 10_000))


def with_fault(scans: list[Scan], fault: Fault) -> list[tuple[Scan, Scan, int]]:
    """Each scan with this fault planted, the untouched scan of its book, and the place."""
    untouched = {scan.id: scan for scan in scans if scan.id in GROUPS}
    return [
        (scan, untouched[scan.id.split("-")[0]], scan.faults[0].place)
        for scan in scans
        if scan.faults and scan.faults[0].fault is fault and scan.id not in untouched
    ]


@seeds
def test_every_book_is_there_untouched_and_twice_with_each_fault(seed: int) -> None:
    scans = plant(BOOKS, seed)
    assert scans == plant(BOOKS, seed)
    assert len({scan.id for scan in scans}) == len(scans) == len(BOOKS) * (1 + 2 * len(PLANTED))
    assert all(len(with_fault(scans, fault)) == 2 * len(BOOKS) for fault in PLANTED)
    assert all(scan.group == GROUPS[scan.id.split("-")[0]] for scan in scans)
    for known, scan in zip(BOOKS, (scan for scan in scans if scan.id in GROUPS), strict=True):
        assert scan.sheets == tuple(Sheet(known.document, page) for page in range(1, len(known.pages) + 1))
        assert scan.faults == known.real_faults


@seeds
def test_a_missing_page_shows_at_the_page_after_it(seed: int) -> None:
    for scan, good, place in with_fault(plant(BOOKS, seed), Fault.MISSING):
        assert scan.sheets == good.sheets[: place - 1] + good.sheets[place:]
        assert PAGES[scan.id.split("-")[0], place].kind is W


@seeds
def test_a_repeated_page_comes_next_or_later_instead_of_another(seed: int) -> None:
    for scan, good, place in with_fault(plant(BOOKS, seed), Fault.REPEATED):
        earlier = scan.sheets.index(scan.sheets[place - 1]) + 1
        assert earlier < place
        if scan.id.endswith("next"):
            assert earlier == place - 1
            assert scan.sheets[: place - 1] + scan.sheets[place:] == good.sheets
        else:
            assert earlier < place - 1
            assert good.sheets == (*scan.sheets[: place - 1], good.sheets[place - 1], *scan.sheets[place:])


@seeds
def test_a_foreign_page_has_the_same_number_and_subject_but_another_writer(seed: int) -> None:
    for scan, good, place in with_fault(plant(BOOKS, seed), Fault.FOREIGN):
        own, foreign = good.sheets[place - 1], scan.sheets[place - 1]
        assert foreign.document != own.document
        assert GROUPS[foreign.document] == GROUPS[own.document]
        assert PAGES[foreign.document, foreign.page] == PAGES[own.document, own.page]
        assert PAGES[own.document, own.page].number is not None
        assert good.sheets == (*scan.sheets[: place - 1], own, *scan.sheets[place:])


@seeds
def test_an_unreadable_page_is_the_same_page_blurred_or_turned(seed: int) -> None:
    found = with_fault(plant(BOOKS, seed), Fault.UNREADABLE)
    for scan, good, place in found:
        own, spoiled = good.sheets[place - 1], scan.sheets[place - 1]
        assert (spoiled.document, spoiled.page) == (own.document, own.page)
        assert good.sheets == (*scan.sheets[: place - 1], own, *scan.sheets[place:])
    assert [scan.sheets[place - 1].damage for scan, _, place in found] == list(Damage) * len(BOOKS)


@seeds
def test_two_neighbours_change_places(seed: int) -> None:
    for scan, good, place in with_fault(plant(BOOKS, seed), Fault.SWAPPED):
        first, second = good.sheets[place - 2 : place]
        assert scan.sheets == (*good.sheets[: place - 2], second, first, *good.sheets[place:])


@seeds
def test_the_ends_other_sheets_and_the_real_faults_are_left_alone(seed: int) -> None:
    for scan in plant(BOOKS, seed):
        if scan.id in GROUPS:
            continue
        good = {Sheet(name, place) for name, place in PAGES if name == scan.id.split("-")[0]}
        touched = {sheet.page for sheet in good.symmetric_difference(scan.sheets) if sheet in good}
        if scan.id.endswith("next"):
            touched = {scan.faults[0].place - 1}
        elif scan.faults[0].fault is Fault.SWAPPED:
            touched = {scan.faults[0].place - 1, scan.faults[0].place}
        assert touched
        for page in touched:
            assert PAGES[scan.id.split("-")[0], page].kind is W
            assert 1 < page < len(good)
            assert not scan.id.startswith("geometry") or all(abs(page - real.place) > APART for real in REAL)


def test_a_book_without_a_partner_in_its_group_is_refused() -> None:
    with pytest.raises(CannotContinue, match=r"wars has too few pages.*Leave it out"):
        plant([BOOKS[0], BOOKS[1], BOOKS[3]], seed=1)


def test_a_book_with_only_two_neighbours_to_plant_in_is_refused() -> None:
    with pytest.raises(CannotContinue, match=r"short has too few pages.*Leave it out"):
        plant([book("short", "maths", *[W] * 4), BOOKS[0], BOOKS[1]], seed=1)
