from pagereader.adapters.result_table import as_text, cells, speeds_as_text, tallies_as_text
from pagereader.application.evaluation import Row, Tally
from pagereader.domain.books import Fault
from pagereader.domain.scores import Score, Speed

ROW = Row("model", "all", Score(3, 1, 0), Speed(4, (1.0, 1.0, 1.0, 1.0)))


def test_cells_show_the_interval_speed_and_cost() -> None:
    assert cells(ROW, price_per_hour=3.6) == [
        "model", "all", "4", "3", "1", "0", "30.1% to 95.4%", *["1.00"] * 5, "60.0", "1.00"
    ]  # fmt: skip


def test_cost_is_left_open_without_a_price() -> None:
    assert cells(ROW, price_per_hour=None)[-1] == "no price given"


def test_the_speed_counts_pages_and_not_answers() -> None:
    lines = speeds_as_text({"model": Speed(2, (1.0, 2.0, 3.0, 4.0))}, price_per_hour=3.6).splitlines()
    cells_of = {line.split()[0]: line.split() for line in lines}
    assert cells_of["model"] == ["model", "2", "4", "2.50", "3.25", "3.70", "3.85", "3.97", "12.0", "5.00"]


def test_columns_line_up_as_text() -> None:
    lines = as_text([ROW], price_per_hour=None).splitlines()
    assert len({line.index("30.1%") if "30.1%" in line else line.index("Right, 95%") for line in lines}) == 1


def test_ways_of_checking_stand_side_by_side() -> None:
    caught = {Fault.MISSING: Score(3, 1, 0), Fault.FOREIGN: Score(0, 4, 0)}
    good = Tally(
        caught,
        Score(1, 2, 0),
        Score(9, 0, 1),
        200,
        flagged_places=3,
        faulty_pages=400,
        other_places=7,
        longest_stretch=4,
    )
    text = tallies_as_text({("model", "all signals"): good, ("model", "numbers"): good})
    lines = [line.split("  ") for line in text.splitlines()]
    cells_of = {line[0]: [cell.strip() for cell in line[1:] if cell] for line in lines}
    assert cells_of["Checked by"] == ["all signals", "numbers"]
    assert cells_of["Planted and caught: page missing"] == ["3 of 4, 30% to 95%"] * 2
    assert cells_of["Planted and caught: all"][0].startswith("3 of 8")
    assert cells_of["Real faults caught"][0].startswith("1 of 3")
    assert cells_of["Good books wrongly flagged"][0] == "1 of 10, 2% to 40%"
    assert cells_of["Pages flagged in good books"][0] == "3 of 200, 1.5 per 100"
    assert cells_of["Other places flagged in scans with a fault"][0] == "7 of 400, 1.8 per 100"
    assert cells_of["Longest stretch of places in one finding"][0] == "4"
