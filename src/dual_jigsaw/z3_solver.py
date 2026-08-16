"""Z3-backed exact assembly analyzer for large puzzle instances."""

from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter

from .model import Assembly, Direction, Placement, Puzzle, ROTATIONS

try:
    import z3
except ImportError:  # pragma: no cover - exercised only without optional dependency
    z3 = None


@dataclass(frozen=True, slots=True)
class Z3AnalysisResult:
    solutions: tuple[Assembly, ...]
    search_complete: bool
    status: str
    elapsed_seconds: float
    reason_unknown: str | None = None

    @property
    def orbit_count(self) -> int:
        return len(self.solutions)

    @property
    def classification(self) -> str:
        if self.search_complete:
            labels = {0: "no_solutions", 1: "exactly_one", 2: "exactly_two"}
            return labels.get(self.orbit_count, f"exactly_{self.orbit_count}")
        if self.status == "unknown":
            return f"unknown_after_{self.orbit_count}"
        return f"at_least_{self.orbit_count}"

    @property
    def certifies_exactly_two(self) -> bool:
        return self.search_complete and self.orbit_count == 2


class Z3ExactAnalyzer:
    """Finite-domain encoding using one piece-orientation state per board cell."""

    def __init__(self, puzzle: Puzzle, *, timeout_ms: int | None = None):
        if z3 is None:
            raise RuntimeError(
                "Z3 is not installed; install the optional 'solver' dependency"
            )
        if timeout_ms is not None and timeout_ms <= 0:
            raise ValueError("timeout_ms must be positive or None")
        self.puzzle = puzzle
        self.timeout_ms = timeout_ms
        self._piece_index = {
            piece.id: index for index, piece in enumerate(puzzle.pieces)
        }
        self._states = [
            z3.Int(f"cell_{row}_{column}")
            for row in range(puzzle.rows)
            for column in range(puzzle.columns)
        ]
        self._solver = z3.Solver()
        if timeout_ms is not None:
            self._solver.set(timeout=timeout_ms)
        self._connector_arrays = self._build_connector_arrays()
        self._add_base_constraints()

    @staticmethod
    def _rotation_index(rotation: int) -> int:
        return ROTATIONS.index(rotation)

    def _state_code(self, placement: Placement) -> int:
        return 4 * self._piece_index[placement.piece] + self._rotation_index(
            placement.rotation
        )

    def _decode_state(self, code: int) -> Placement:
        piece_index, rotation_index = divmod(code, 4)
        return Placement(
            self.puzzle.pieces[piece_index].id, ROTATIONS[rotation_index]
        )

    def _build_connector_arrays(self):
        profiles = sorted(
            {
                connector.profile
                for piece in self.puzzle.pieces
                for connector in piece.sides
                if not connector.is_flat
            }
        )
        profile_id = {profile: index + 1 for index, profile in enumerate(profiles)}
        arrays = {}
        for direction in Direction:
            array = z3.K(z3.IntSort(), z3.IntVal(0))
            for piece_index, piece in enumerate(self.puzzle.pieces):
                for rotation_index, rotation in enumerate(ROTATIONS):
                    connector = piece.exposed_connector(direction, rotation)
                    value = (
                        0
                        if connector.is_flat
                        else profile_id[connector.profile] * connector.polarity
                    )
                    array = z3.Store(
                        array, 4 * piece_index + rotation_index, z3.IntVal(value)
                    )
            arrays[direction] = array
        return arrays

    def _add_base_constraints(self) -> None:
        piece_expressions = []
        for slot, state in enumerate(self._states):
            row, column = divmod(slot, self.puzzle.columns)
            allowed = [
                self._state_code(placement)
                for placement in self.puzzle.possible_placements(row, column)
            ]
            self._solver.add(z3.Or(*(state == value for value in allowed)))
            piece_expressions.append(state / 4)
        self._solver.add(z3.Distinct(*piece_expressions))

        for row in range(self.puzzle.rows):
            for column in range(self.puzzle.columns):
                slot = row * self.puzzle.columns + column
                for direction, other_row, other_column in (
                    (Direction.EAST, row, column + 1),
                    (Direction.SOUTH, row + 1, column),
                ):
                    if (
                        other_row >= self.puzzle.rows
                        or other_column >= self.puzzle.columns
                    ):
                        continue
                    other_slot = other_row * self.puzzle.columns + other_column
                    first = z3.Select(
                        self._connector_arrays[direction], self._states[slot]
                    )
                    second = z3.Select(
                        self._connector_arrays[direction.opposite],
                        self._states[other_slot],
                    )
                    self._solver.add(first != 0, first + second == 0)

    def _model_assembly(self, model) -> Assembly:
        return Assembly(
            self.puzzle.rows,
            self.puzzle.columns,
            tuple(
                self._decode_state(model.eval(state, model_completion=True).as_long())
                for state in self._states
            ),
        )

    def _block_assembly(self, assembly: Assembly) -> None:
        self._solver.add(
            z3.Or(
                *(
                    state != self._state_code(placement)
                    for state, placement in zip(self._states, assembly.cells)
                )
            )
        )

    def analyze(self, max_orbits: int | None = 3) -> Z3AnalysisResult:
        if max_orbits is not None and max_orbits <= 0:
            raise ValueError("max_orbits must be positive or None")
        started = perf_counter()
        solutions = []
        seen = set()
        while True:
            status = self._solver.check()
            if status == z3.unsat:
                return Z3AnalysisResult(
                    tuple(solutions), True, "unsat", perf_counter() - started
                )
            if status == z3.unknown:
                return Z3AnalysisResult(
                    tuple(solutions),
                    False,
                    "unknown",
                    perf_counter() - started,
                    self._solver.reason_unknown(),
                )
            assembly = self._model_assembly(self._solver.model())
            self.puzzle.validate_assembly(assembly)
            canonical = self.puzzle.canonicalize(assembly)
            if canonical.encoding() not in seen:
                seen.add(canonical.encoding())
                solutions.append(canonical)
            for member in self.puzzle.orbit(assembly):
                self._block_assembly(member)
            if max_orbits is not None and len(solutions) >= max_orbits:
                return Z3AnalysisResult(
                    tuple(solutions), False, "limit", perf_counter() - started
                )

