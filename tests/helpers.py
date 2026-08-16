from __future__ import annotations

from dual_jigsaw.model import Assembly, Direction, Piece, Placement, Puzzle


def grid_puzzle(
    rows: int = 3,
    columns: int = 4,
    *,
    interchangeable_interior: bool = False,
    interchangeable_top: bool = False,
    broken: bool = False,
    allowed_rotations: tuple[int, ...] = (0,),
    symmetries: tuple[str, ...] = ("identity",),
) -> Puzzle:
    """Build a solved grid with unique interfaces, then add controlled ambiguity."""

    labels: dict[tuple[int, int], dict[str, str]] = {}
    for row in range(rows):
        for column in range(columns):
            labels[row, column] = {
                "N": "flat" if row == 0 else f"v{row - 1}_{column}-",
                "E": "flat" if column == columns - 1 else f"h{row}_{column}+",
                "S": "flat" if row == rows - 1 else f"v{row}_{column}+",
                "W": "flat" if column == 0 else f"h{row}_{column - 1}-",
            }

    if interchangeable_interior:
        if rows != 3 or columns != 4:
            raise ValueError("controlled interior interchange fixture requires 3x4")
        for position in ((1, 1), (1, 2)):
            labels[position].update(
                {"N": "i_n-", "E": "i_h+", "S": "i_s+", "W": "i_h-"}
            )
        labels[0, 1]["S"] = "i_n+"
        labels[0, 2]["S"] = "i_n+"
        labels[1, 0]["E"] = "i_h+"
        labels[1, 3]["W"] = "i_h-"
        labels[2, 1]["N"] = "i_s-"
        labels[2, 2]["N"] = "i_s-"

    if interchangeable_top:
        if not interchangeable_interior:
            raise ValueError("top interchange fixture builds on interior interchange")
        for position in ((0, 1), (0, 2)):
            labels[position].update(
                {"N": "flat", "E": "top_h+", "S": "i_n+", "W": "top_h-"}
            )
        labels[0, 0]["E"] = "top_h+"
        labels[0, 3]["W"] = "top_h-"

    if broken:
        labels[0, 1]["S"] = "broken+"

    pieces = tuple(
        Piece.from_mapping(f"p{row}{column}", labels[row, column])
        for row in range(rows)
        for column in range(columns)
    )
    return Puzzle(rows, columns, pieces, allowed_rotations, symmetries)


def solved_assembly(rows: int = 3, columns: int = 4) -> Assembly:
    return Assembly.from_rows(
        [
            [Placement(f"p{row}{column}") for column in range(columns)]
            for row in range(rows)
        ]
    )


def swap(assembly: Assembly, first: tuple[int, int], second: tuple[int, int]) -> Assembly:
    cells = list(assembly.cells)
    first_index = first[0] * assembly.columns + first[1]
    second_index = second[0] * assembly.columns + second[1]
    cells[first_index], cells[second_index] = cells[second_index], cells[first_index]
    return Assembly(assembly.rows, assembly.columns, tuple(cells))


def exposed_labels(puzzle: Puzzle, assembly: Assembly) -> list[str]:
    return [
        str(puzzle.exposed_connector(placement, direction))
        for placement in assembly.cells
        for direction in Direction
    ]

