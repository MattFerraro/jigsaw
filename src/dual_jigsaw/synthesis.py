"""Maximally selective connector synthesis from two prescribed assemblies."""

from __future__ import annotations

from dataclasses import dataclass

from .model import (
    Assembly,
    Connector,
    Direction,
    Piece,
    Puzzle,
    ROTATIONS,
    ValidationError,
)


Port = tuple[str, Direction]
PortPair = tuple[Port, Port]


@dataclass(frozen=True, slots=True)
class MaximalProfileSynthesis:
    puzzle: Puzzle
    first: Assembly
    second: Assembly
    component_sizes: tuple[int, ...]

    @property
    def profile_count(self) -> int:
        return len(self.component_sizes)

    @property
    def largest_component(self) -> int:
        return max(self.component_sizes, default=0)


def _boundary_directions(
    rows: int, columns: int, row: int, column: int
) -> frozenset[Direction]:
    result: set[Direction] = set()
    if row == 0:
        result.add(Direction.NORTH)
    if row == rows - 1:
        result.add(Direction.SOUTH)
    if column == 0:
        result.add(Direction.WEST)
    if column == columns - 1:
        result.add(Direction.EAST)
    return frozenset(result)


def _check_assembly_shape_and_pieces(
    assembly: Assembly, expected_ids: frozenset[str] | None = None
) -> frozenset[str]:
    piece_ids = [placement.piece for placement in assembly.cells]
    if len(set(piece_ids)) != len(piece_ids):
        raise ValidationError("target assembly contains duplicate pieces")
    ids = frozenset(piece_ids)
    if expected_ids is not None and ids != expected_ids:
        raise ValidationError("target assemblies do not contain the same piece ids")
    return ids


def _infer_flat_sites(assembly: Assembly) -> dict[str, frozenset[Direction]]:
    result = {}
    for slot, placement in enumerate(assembly.cells):
        row, column = divmod(slot, assembly.columns)
        global_flats = _boundary_directions(
            assembly.rows, assembly.columns, row, column
        )
        result[placement.piece] = frozenset(
            direction.rotated(-placement.rotation) for direction in global_flats
        )
    return result


def _validate_target_boundary(
    assembly: Assembly, flat_sites: dict[str, frozenset[Direction]]
) -> None:
    for slot, placement in enumerate(assembly.cells):
        if placement.rotation not in ROTATIONS:
            raise ValidationError(f"invalid target rotation {placement.rotation}")
        row, column = divmod(slot, assembly.columns)
        exposed_flats = {
            direction.rotated(placement.rotation)
            for direction in flat_sites[placement.piece]
        }
        expected = set(
            _boundary_directions(assembly.rows, assembly.columns, row, column)
        )
        if exposed_flats != expected:
            raise ValidationError(
                f"piece {placement.piece!r} has the wrong flat signature at ({row},{column})"
            )


def _port_pairs(assembly: Assembly) -> tuple[PortPair, ...]:
    result = []
    for row in range(assembly.rows):
        for column in range(assembly.columns):
            here = assembly.at(row, column)
            for direction, other_row, other_column in (
                (Direction.EAST, row, column + 1),
                (Direction.SOUTH, row + 1, column),
            ):
                if other_row >= assembly.rows or other_column >= assembly.columns:
                    continue
                there = assembly.at(other_row, other_column)
                here_local = direction.rotated(-here.rotation)
                there_local = direction.opposite.rotated(-there.rotation)
                result.append(
                    ((here.piece, here_local), (there.piece, there_local))
                )
    return tuple(result)


def synthesize_maximal_profiles(
    first: Assembly,
    second: Assembly,
    *,
    symmetries: tuple[str, ...] | None = None,
) -> MaximalProfileSynthesis:
    """Assign one connector profile to each forced port component.

    The two assemblies induce two perfect matchings on non-flat physical ports.
    Their union is a disjoint collection of alternating even cycles (with a
    repeated intended edge represented as a two-vertex component). Assigning a
    distinct profile to each component is maximally selective: every other
    connector assignment preserving both targets is a coarsening of this one.
    """

    if (first.rows, first.columns) != (second.rows, second.columns):
        raise ValidationError("target assemblies must have equal dimensions")
    first_ids = _check_assembly_shape_and_pieces(first)
    _check_assembly_shape_and_pieces(second, first_ids)
    flat_sites = _infer_flat_sites(first)
    _validate_target_boundary(first, flat_sites)
    _validate_target_boundary(second, flat_sites)

    graph: dict[Port, set[Port]] = {}
    for left, right in _port_pairs(first) + _port_pairs(second):
        graph.setdefault(left, set()).add(right)
        graph.setdefault(right, set()).add(left)

    expected_nonflat = {
        (piece_id, direction)
        for piece_id in first_ids
        for direction in Direction
        if direction not in flat_sites[piece_id]
    }
    if set(graph) != expected_nonflat:
        raise ValidationError("target assemblies do not cover every non-flat port")

    color: dict[Port, int] = {}
    component: dict[Port, int] = {}
    component_sizes: list[int] = []
    for root in sorted(graph, key=lambda port: (port[0], port[1].value)):
        if root in color:
            continue
        component_id = len(component_sizes)
        color[root] = 0
        component[root] = component_id
        stack = [root]
        size = 0
        while stack:
            current = stack.pop()
            size += 1
            for neighbor in graph[current]:
                expected_color = 1 - color[current]
                if neighbor in color:
                    if color[neighbor] != expected_color:
                        raise ValidationError(
                            "forced connector graph is not polarity-consistent"
                        )
                    continue
                color[neighbor] = expected_color
                component[neighbor] = component_id
                stack.append(neighbor)
        component_sizes.append(size)

    piece_order = tuple(dict.fromkeys(placement.piece for placement in first.cells))
    pieces = []
    for piece_id in piece_order:
        sides = []
        for direction in Direction:
            port = (piece_id, direction)
            if direction in flat_sites[piece_id]:
                sides.append(Connector(None, 0))
            else:
                sides.append(
                    Connector(
                        f"c{component[port]}", 1 if color[port] == 0 else -1
                    )
                )
        pieces.append(Piece(piece_id, tuple(sides)))

    if symmetries is None:
        symmetries = (
            ("identity", "rotate_90", "rotate_180", "rotate_270")
            if first.rows == first.columns
            else ("identity", "rotate_180")
        )
    puzzle = Puzzle(
        first.rows,
        first.columns,
        tuple(pieces),
        ROTATIONS,
        symmetries,
    )
    puzzle.validate_assembly(first)
    puzzle.validate_assembly(second)
    return MaximalProfileSynthesis(
        puzzle, first, second, tuple(component_sizes)
    )

