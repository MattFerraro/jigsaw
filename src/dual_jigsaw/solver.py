"""Dependency-free exact analyzer with boundary filtering and dynamic MRV search."""

from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter

from .model import Assembly, Connector, Direction, Placement, Puzzle


@dataclass(frozen=True, slots=True)
class AnalysisResult:
    solutions: tuple[Assembly, ...]
    search_complete: bool
    raw_solutions_visited: int
    search_nodes: int
    elapsed_seconds: float
    max_orbits: int | None

    @property
    def orbit_count(self) -> int:
        return len(self.solutions)

    @property
    def classification(self) -> str:
        if self.search_complete:
            labels = {0: "no_solutions", 1: "exactly_one", 2: "exactly_two"}
            return labels.get(self.orbit_count, f"exactly_{self.orbit_count}")
        return f"at_least_{self.orbit_count}"

    @property
    def certifies_exactly_two(self) -> bool:
        return self.search_complete and self.orbit_count == 2


class ExactAnalyzer:
    """Enumerate solution orbits for one fixed puzzle instance."""

    def __init__(self, puzzle: Puzzle):
        self.puzzle = puzzle
        self._pieces = puzzle.piece_by_id
        self._domains = self._build_boundary_domains()

    def _build_boundary_domains(self) -> tuple[tuple[Placement, ...], ...]:
        domains: list[tuple[Placement, ...]] = []
        for index in range(self.puzzle.rows * self.puzzle.columns):
            row, column = divmod(index, self.puzzle.columns)
            boundary = self.puzzle.boundary_directions(row, column)
            candidates = []
            for piece in self.puzzle.pieces:
                for rotation in self.puzzle.allowed_rotations:
                    placement = Placement(piece.id, rotation)
                    if all(
                        piece.exposed_connector(direction, rotation).is_flat
                        == (direction in boundary)
                        for direction in Direction
                    ):
                        candidates.append(placement)
            domains.append(tuple(candidates))
        return tuple(domains)

    def _connector(self, placement: Placement, direction: Direction) -> Connector:
        return self._pieces[placement.piece].exposed_connector(direction, placement.rotation)

    def _fits_assigned_neighbors(
        self,
        index: int,
        placement: Placement,
        assignments: list[Placement | None],
    ) -> bool:
        row, column = divmod(index, self.puzzle.columns)
        neighbors = (
            (Direction.NORTH, row - 1, column),
            (Direction.EAST, row, column + 1),
            (Direction.SOUTH, row + 1, column),
            (Direction.WEST, row, column - 1),
        )
        for direction, other_row, other_column in neighbors:
            if not (0 <= other_row < self.puzzle.rows and 0 <= other_column < self.puzzle.columns):
                continue
            other = assignments[other_row * self.puzzle.columns + other_column]
            if other is None:
                continue
            first = self._connector(placement, direction)
            second = self._connector(other, direction.opposite)
            if not first.compatible_with(second):
                return False
        return True

    def analyze(self, max_orbits: int | None = 3) -> AnalysisResult:
        if max_orbits is not None and max_orbits <= 0:
            raise ValueError("max_orbits must be positive or None")

        started = perf_counter()
        assignments: list[Placement | None] = [None] * len(self._domains)
        used: set[str] = set()
        canonical_solutions: dict[tuple[tuple[str, int], ...], Assembly] = {}
        raw_solutions = 0
        nodes = 0
        stopped_early = False

        def viable_domain(index: int) -> list[Placement]:
            return [
                placement
                for placement in self._domains[index]
                if placement.piece not in used
                and self._fits_assigned_neighbors(index, placement, assignments)
            ]

        def search() -> None:
            nonlocal raw_solutions, nodes, stopped_early
            if stopped_early:
                return
            nodes += 1

            unassigned = [index for index, value in enumerate(assignments) if value is None]
            if not unassigned:
                raw_solutions += 1
                assembly = Assembly(
                    self.puzzle.rows,
                    self.puzzle.columns,
                    tuple(value for value in assignments if value is not None),
                )
                canonical = self.puzzle.canonicalize(assembly)
                canonical_solutions.setdefault(canonical.encoding(), canonical)
                if max_orbits is not None and len(canonical_solutions) >= max_orbits:
                    stopped_early = True
                return

            best_index = -1
            best_domain: list[Placement] | None = None
            for index in unassigned:
                domain = viable_domain(index)
                if not domain:
                    return
                if best_domain is None or len(domain) < len(best_domain):
                    best_index = index
                    best_domain = domain
                    if len(domain) == 1:
                        break

            assert best_domain is not None
            for placement in best_domain:
                assignments[best_index] = placement
                used.add(placement.piece)
                search()
                used.remove(placement.piece)
                assignments[best_index] = None
                if stopped_early:
                    return

        search()
        solutions = tuple(
            canonical_solutions[key] for key in sorted(canonical_solutions)
        )
        return AnalysisResult(
            solutions=solutions,
            search_complete=not stopped_early,
            raw_solutions_visited=raw_solutions,
            search_nodes=nodes,
            elapsed_seconds=perf_counter() - started,
            max_orbits=max_orbits,
        )
