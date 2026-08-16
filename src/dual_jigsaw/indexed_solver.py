"""Connector-indexed exact search for highly selective large puzzles."""

from __future__ import annotations

import random
import sys
from dataclasses import dataclass
from time import perf_counter

from .model import Assembly, Direction, Placement, Puzzle, ROTATIONS


@dataclass(frozen=True, slots=True)
class IndexedAdditionalSolutionResult:
    status: str
    additional_solution: Assembly | None
    elapsed_seconds: float
    search_nodes: int

    @property
    def proves_no_additional_solution(self) -> bool:
        return self.status == "infeasible"


class IndexedExactAnalyzer:
    """Propagate exact connector demands across a connected search frontier.

    Unlike the general-purpose encodings, this solver indexes every oriented
    piece by its exposed connector on each side.  Once a placed piece exposes a
    profile into an empty neighboring cell, only placements carrying the exact
    complementary connector are considered there.  This is especially useful
    for maximally selective synthesized puzzles with hundreds of profiles.
    """

    def __init__(
        self,
        puzzle: Puzzle,
        *,
        timeout_seconds: float | None = None,
        random_seed: int = 0,
        selection_strategy: str = "mrv",
    ):
        if timeout_seconds is not None and timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive or None")
        if selection_strategy not in ("mrv", "row_major", "max_constraints"):
            raise ValueError(
                "selection_strategy must be 'mrv', 'row_major', or "
                "'max_constraints'"
            )
        self.puzzle = puzzle
        self.timeout_seconds = timeout_seconds
        self._rng = random.Random(random_seed) if random_seed else None
        self.selection_strategy = selection_strategy
        self._piece_index = {
            piece.id: index for index, piece in enumerate(puzzle.pieces)
        }
        profiles = sorted(
            {
                connector.profile
                for piece in puzzle.pieces
                for connector in piece.sides
                if not connector.is_flat
            }
        )
        profile_id = {profile: index + 1 for index, profile in enumerate(profiles)}

        self._codes: list[int] = []
        self._piece_for_code: list[int] = [-1] * (4 * len(puzzle.pieces))
        self._connectors: list[tuple[int, int, int, int] | None] = [None] * (
            4 * len(puzzle.pieces)
        )
        self._boundary_mask: list[int] = [-1] * (4 * len(puzzle.pieces))
        self._by_boundary: dict[int, list[int]] = {}
        self._by_connector: dict[tuple[int, int], list[int]] = {}
        for piece_index, piece in enumerate(puzzle.pieces):
            for rotation in puzzle.allowed_rotations:
                rotation_index = ROTATIONS.index(rotation)
                code = 4 * piece_index + rotation_index
                values = []
                mask = 0
                for direction in Direction:
                    connector = piece.exposed_connector(direction, rotation)
                    if connector.is_flat:
                        value = 0
                        mask |= 1 << direction.index
                    else:
                        value = profile_id[connector.profile] * connector.polarity
                    values.append(value)
                    self._by_connector.setdefault(
                        (direction.index, value), []
                    ).append(code)
                self._codes.append(code)
                self._piece_for_code[code] = piece_index
                self._connectors[code] = tuple(values)  # type: ignore[assignment]
                self._boundary_mask[code] = mask
                self._by_boundary.setdefault(mask, []).append(code)

        self._cell_masks = tuple(
            self._mask_for_cell(slot) for slot in range(puzzle.rows * puzzle.columns)
        )
        self._neighbors = tuple(
            self._neighbors_for_cell(slot)
            for slot in range(puzzle.rows * puzzle.columns)
        )

    def _mask_for_cell(self, slot: int) -> int:
        row, column = divmod(slot, self.puzzle.columns)
        mask = 0
        for direction in self.puzzle.boundary_directions(row, column):
            mask |= 1 << direction.index
        return mask

    def _neighbors_for_cell(self, slot: int) -> tuple[tuple[int, int], ...]:
        row, column = divmod(slot, self.puzzle.columns)
        result = []
        for direction, other_row, other_column in (
            (Direction.NORTH, row - 1, column),
            (Direction.EAST, row, column + 1),
            (Direction.SOUTH, row + 1, column),
            (Direction.WEST, row, column - 1),
        ):
            if 0 <= other_row < self.puzzle.rows and 0 <= other_column < self.puzzle.columns:
                result.append(
                    (direction.index, other_row * self.puzzle.columns + other_column)
                )
        return tuple(result)

    def _assembly_codes(self, assembly: Assembly) -> tuple[int, ...]:
        return tuple(
            4 * self._piece_index[placement.piece]
            + ROTATIONS.index(placement.rotation)
            for placement in assembly.cells
        )

    def _placement_code(self, placement: Placement) -> int:
        try:
            return 4 * self._piece_index[placement.piece] + ROTATIONS.index(
                placement.rotation
            )
        except (KeyError, ValueError) as error:
            raise ValueError(f"unknown or disallowed placement {placement}") from error

    def _decode(self, codes: tuple[int, ...]) -> Assembly:
        return Assembly(
            self.puzzle.rows,
            self.puzzle.columns,
            tuple(
                Placement(
                    self.puzzle.pieces[code // 4].id,
                    ROTATIONS[code % 4],
                )
                for code in codes
            ),
        )

    def partition_frontier(
        self, fixed_placements: dict[int, Placement] | None = None
    ) -> tuple[int, tuple[Placement, ...]]:
        """Return an exact MRV split whose children cover the partial branch.

        The returned cell is unassigned and adjacent to the connected fixed
        region (or cell zero when the region is empty). Each returned placement
        defines one disjoint child. An empty placement tuple proves that the
        partial assignment is already inconsistent.
        """

        cell_count = self.puzzle.rows * self.puzzle.columns
        assignments = [-1] * cell_count
        used = [False] * len(self.puzzle.pieces)
        frontier: set[int] = set()
        for slot, placement in (fixed_placements or {}).items():
            if not 0 <= slot < cell_count:
                raise ValueError(f"fixed placement slot {slot} is outside the board")
            code = self._placement_code(placement)
            if code not in self._codes or self._boundary_mask[code] != self._cell_masks[slot]:
                raise ValueError(
                    f"fixed placement {placement} does not fit slot {slot}"
                )
            piece_index = self._piece_for_code[code]
            if used[piece_index]:
                raise ValueError(f"fixed piece {placement.piece!r} is duplicated")
            assignments[slot] = code
            used[piece_index] = True

        for slot, code in enumerate(assignments):
            if code < 0:
                continue
            values = self._connectors[code]
            assert values is not None
            for direction_index, other_slot in self._neighbors[slot]:
                other_code = assignments[other_slot]
                if other_code < 0:
                    frontier.add(other_slot)
                    continue
                other_values = self._connectors[other_code]
                assert other_values is not None
                if values[direction_index] != -other_values[(direction_index + 2) % 4]:
                    return slot, ()
        if not frontier:
            if all(code >= 0 for code in assignments):
                return -1, ()
            frontier.add(0)

        def viable_codes(slot: int) -> list[int]:
            requirements = []
            for direction_index, other_slot in self._neighbors[slot]:
                other_code = assignments[other_slot]
                if other_code < 0:
                    continue
                other_values = self._connectors[other_code]
                assert other_values is not None
                requirements.append(
                    (direction_index, -other_values[(direction_index + 2) % 4])
                )
            buckets = [self._by_boundary[self._cell_masks[slot]]]
            connector_buckets = [
                self._by_connector.get(requirement, []) for requirement in requirements
            ]
            if any(not bucket for bucket in connector_buckets):
                return []
            buckets.extend(connector_buckets)
            source = min(buckets, key=len)
            result = []
            for code in source:
                if self._boundary_mask[code] != self._cell_masks[slot]:
                    continue
                if used[self._piece_for_code[code]]:
                    continue
                values = self._connectors[code]
                assert values is not None
                if any(values[direction] != value for direction, value in requirements):
                    continue
                result.append(code)
            return result

        best_slot = -1
        best_codes: list[int] | None = None
        for slot in sorted(frontier):
            codes = viable_codes(slot)
            if not codes:
                return slot, ()
            if best_codes is None or len(codes) < len(best_codes):
                best_slot = slot
                best_codes = codes
        assert best_codes is not None
        return best_slot, tuple(
            Placement(self.puzzle.pieces[code // 4].id, ROTATIONS[code % 4])
            for code in sorted(best_codes)
        )

    def find_additional_solution(
        self,
        excluded: tuple[Assembly, ...],
        *,
        fixed_placements: dict[int, Placement] | None = None,
    ) -> IndexedAdditionalSolutionResult:
        excluded_codes = set()
        for assembly in excluded:
            self.puzzle.validate_assembly(assembly)
            for member in self.puzzle.orbit(assembly):
                excluded_codes.add(self._assembly_codes(member))

        started = perf_counter()
        deadline = (
            None if self.timeout_seconds is None else started + self.timeout_seconds
        )
        cell_count = self.puzzle.rows * self.puzzle.columns
        assignments = [-1] * cell_count
        used = [False] * len(self.puzzle.pieces)
        initially_filled = 0
        initial_frontier: set[int] = set()
        nodes = 0
        timed_out = False
        answer: tuple[int, ...] | None = None

        for slot, placement in (fixed_placements or {}).items():
            if not 0 <= slot < cell_count:
                raise ValueError(f"fixed placement slot {slot} is outside the board")
            code = self._placement_code(placement)
            if code not in self._codes or self._boundary_mask[code] != self._cell_masks[slot]:
                raise ValueError(
                    f"fixed placement {placement} does not fit slot {slot}"
                )
            piece_index = self._piece_for_code[code]
            if used[piece_index]:
                raise ValueError(f"fixed piece {placement.piece!r} is duplicated")
            assignments[slot] = code
            used[piece_index] = True
            initially_filled += 1

        for slot, code in enumerate(assignments):
            if code < 0:
                continue
            values = self._connectors[code]
            assert values is not None
            for direction_index, other_slot in self._neighbors[slot]:
                other_code = assignments[other_slot]
                if other_code < 0:
                    initial_frontier.add(other_slot)
                    continue
                other_values = self._connectors[other_code]
                assert other_values is not None
                if values[direction_index] != -other_values[(direction_index + 2) % 4]:
                    return IndexedAdditionalSolutionResult(
                        "infeasible", None, perf_counter() - started, 0
                    )

        def candidates(slot: int, limit: int | None = None) -> list[int]:
            requirements = []
            for direction_index, other_slot in self._neighbors[slot]:
                other_code = assignments[other_slot]
                if other_code < 0:
                    continue
                other_values = self._connectors[other_code]
                assert other_values is not None
                requirements.append(
                    (direction_index, -other_values[(direction_index + 2) % 4])
                )
            buckets = [self._by_boundary[self._cell_masks[slot]]]
            connector_buckets = [
                self._by_connector.get(requirement, []) for requirement in requirements
            ]
            if any(not bucket for bucket in connector_buckets):
                return []
            buckets.extend(connector_buckets)
            source = min(buckets, key=len)
            result = []
            for code in source:
                if self._boundary_mask[code] != self._cell_masks[slot]:
                    continue
                if used[self._piece_for_code[code]]:
                    continue
                values = self._connectors[code]
                assert values is not None
                if any(values[direction] != value for direction, value in requirements):
                    continue
                result.append(code)
                if limit is not None and len(result) >= limit:
                    break
            if self._rng is not None:
                self._rng.shuffle(result)
            return result

        def search(filled: int, frontier: frozenset[int]) -> None:
            nonlocal nodes, timed_out, answer
            if answer is not None or timed_out:
                return
            nodes += 1
            if nodes & 1023 == 0 and deadline is not None and perf_counter() >= deadline:
                timed_out = True
                return
            if filled == cell_count:
                encoding = tuple(assignments)
                if encoding not in excluded_codes:
                    answer = encoding
                return

            if not frontier:
                frontier = frozenset((0,))
            best_slot = -1
            best_candidates: list[int] | None = None
            if self.selection_strategy == "row_major":
                best_slot = min(frontier)
                best_candidates = candidates(best_slot)
                if not best_candidates:
                    return
            else:
                best_key = None
                for slot in frontier:
                    viable = candidates(slot)
                    if not viable:
                        return
                    assigned_neighbors = sum(
                        assignments[other_slot] >= 0
                        for _, other_slot in self._neighbors[slot]
                    )
                    key = (
                        (-assigned_neighbors, len(viable), slot)
                        if self.selection_strategy == "max_constraints"
                        else (len(viable), -assigned_neighbors, slot)
                    )
                    if best_key is None or key < best_key:
                        best_key = key
                        best_slot = slot
                        best_candidates = viable
                        if len(viable) == 1:
                            break

            assert best_candidates is not None
            next_frontier_base = set(frontier)
            next_frontier_base.remove(best_slot)
            for _, other_slot in self._neighbors[best_slot]:
                if assignments[other_slot] < 0:
                    next_frontier_base.add(other_slot)
            for code in best_candidates:
                assignments[best_slot] = code
                piece_index = self._piece_for_code[code]
                used[piece_index] = True
                search(filled + 1, frozenset(next_frontier_base))
                used[piece_index] = False
                assignments[best_slot] = -1
                if answer is not None or timed_out:
                    return

        previous_recursion_limit = sys.getrecursionlimit()
        required_recursion_limit = cell_count + 200
        if previous_recursion_limit < required_recursion_limit:
            sys.setrecursionlimit(required_recursion_limit)
        try:
            search(initially_filled, frozenset(initial_frontier))
        finally:
            if previous_recursion_limit < required_recursion_limit:
                sys.setrecursionlimit(previous_recursion_limit)
        elapsed = perf_counter() - started
        if answer is not None:
            assembly = self._decode(answer)
            self.puzzle.validate_assembly(assembly)
            return IndexedAdditionalSolutionResult(
                "feasible", assembly, elapsed, nodes
            )
        return IndexedAdditionalSolutionResult(
            "unknown" if timed_out else "infeasible", None, elapsed, nodes
        )
