"""OR-Tools CP-SAT backend for large exact assembly queries."""

from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter

from .model import Assembly, Direction, Placement, Puzzle, ROTATIONS

try:
    from ortools.sat.python import cp_model
except ImportError:  # pragma: no cover - optional dependency
    cp_model = None


@dataclass(frozen=True, slots=True)
class AdditionalSolutionResult:
    status: str
    additional_solution: Assembly | None
    elapsed_seconds: float
    branches: int
    conflicts: int

    @property
    def proves_no_additional_solution(self) -> bool:
        return self.status == "infeasible"


@dataclass(frozen=True, slots=True)
class CpSatAnalysisResult:
    solutions: tuple[Assembly, ...]
    search_complete: bool
    status: str
    elapsed_seconds: float
    branches: int
    conflicts: int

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


class CpSatExactAnalyzer:
    """Encode each cell as one finite-domain piece-orientation state."""

    def __init__(
        self,
        puzzle: Puzzle,
        *,
        timeout_seconds: float | None = None,
        workers: int = 1,
        random_seed: int = 0,
    ):
        if cp_model is None:
            raise RuntimeError(
                "OR-Tools is not installed; install the optional 'solver' dependency"
            )
        if timeout_seconds is not None and timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive or None")
        if workers <= 0:
            raise ValueError("workers must be positive")
        self.puzzle = puzzle
        self.timeout_seconds = timeout_seconds
        self.workers = workers
        self.random_seed = random_seed
        self._piece_index = {
            piece.id: index for index, piece in enumerate(puzzle.pieces)
        }
        self._model = cp_model.CpModel()
        self._states = []
        self._pieces = []
        self._rotations = []
        self._connector_tables = self._build_connector_tables()
        self._build_model()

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

    def _build_connector_tables(self) -> dict[Direction, list[int]]:
        profiles = sorted(
            {
                connector.profile
                for piece in self.puzzle.pieces
                for connector in piece.sides
                if not connector.is_flat
            }
        )
        profile_id = {profile: index + 1 for index, profile in enumerate(profiles)}
        result = {direction: [] for direction in Direction}
        for piece in self.puzzle.pieces:
            for rotation in ROTATIONS:
                for direction in Direction:
                    connector = piece.exposed_connector(direction, rotation)
                    result[direction].append(
                        0
                        if connector.is_flat
                        else profile_id[connector.profile] * connector.polarity
                    )
        return result

    def _build_model(self) -> None:
        piece_count = len(self.puzzle.pieces)
        max_profile = max(
            abs(value)
            for table in self._connector_tables.values()
            for value in table
        )
        for slot in range(self.puzzle.rows * self.puzzle.columns):
            row, column = divmod(slot, self.puzzle.columns)
            allowed_states = sorted(
                {
                    self._state_code(placement)
                    for placement in self.puzzle.possible_placements(row, column)
                }
            )
            state = self._model.new_int_var_from_domain(
                cp_model.Domain.from_values(allowed_states), f"state_{row}_{column}"
            )
            piece = self._model.new_int_var(0, piece_count - 1, f"piece_{row}_{column}")
            rotation = self._model.new_int_var(0, 3, f"rotation_{row}_{column}")
            self._model.add(state == 4 * piece + rotation)
            self._states.append(state)
            self._pieces.append(piece)
            self._rotations.append(rotation)
        self._model.add_all_different(self._pieces)

        connectors: dict[tuple[int, Direction], object] = {}
        for slot, state in enumerate(self._states):
            for direction in Direction:
                connector = self._model.new_int_var(
                    -max_profile, max_profile, f"connector_{slot}_{direction.value}"
                )
                self._model.add_element(
                    state, self._connector_tables[direction], connector
                )
                connectors[slot, direction] = connector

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
                    other = other_row * self.puzzle.columns + other_column
                    self._model.add(
                        connectors[slot, direction]
                        + connectors[other, direction.opposite]
                        == 0
                    )
                    self._model.add(connectors[slot, direction] != 0)

    def _new_solver(self):
        solver = cp_model.CpSolver()
        if self.timeout_seconds is not None:
            solver.parameters.max_time_in_seconds = self.timeout_seconds
        solver.parameters.num_search_workers = self.workers
        solver.parameters.random_seed = self.random_seed
        return solver

    def _decode_solution(self, solver) -> Assembly:
        return Assembly(
            self.puzzle.rows,
            self.puzzle.columns,
            tuple(self._decode_state(solver.value(state)) for state in self._states),
        )

    def _block(self, assembly: Assembly) -> None:
        self._model.add_forbidden_assignments(
            self._states,
            [[self._state_code(placement) for placement in assembly.cells]],
        )

    def block_orbits(self, assemblies: tuple[Assembly, ...]) -> None:
        blocked = set()
        for assembly in assemblies:
            self.puzzle.validate_assembly(assembly)
            for member in self.puzzle.orbit(assembly):
                encoding = member.encoding()
                if encoding in blocked:
                    continue
                blocked.add(encoding)
                self._block(member)

    @staticmethod
    def _status_name(status: int) -> str:
        if status == cp_model.INFEASIBLE:
            return "infeasible"
        if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            return "feasible"
        return "unknown"

    def find_additional_solution(
        self, excluded: tuple[Assembly, ...]
    ) -> AdditionalSolutionResult:
        self.block_orbits(excluded)
        solver = self._new_solver()
        started = perf_counter()
        status = solver.solve(self._model)
        elapsed = perf_counter() - started
        name = self._status_name(status)
        solution = None
        if name == "feasible":
            solution = self._decode_solution(solver)
            self.puzzle.validate_assembly(solution)
        return AdditionalSolutionResult(
            name,
            solution,
            elapsed,
            solver.num_branches,
            solver.num_conflicts,
        )

    def analyze(self, max_orbits: int | None = 3) -> CpSatAnalysisResult:
        if max_orbits is not None and max_orbits <= 0:
            raise ValueError("max_orbits must be positive or None")
        solver = self._new_solver()
        started = perf_counter()
        solutions = []
        total_branches = 0
        total_conflicts = 0
        while True:
            status = solver.solve(self._model)
            total_branches += solver.num_branches
            total_conflicts += solver.num_conflicts
            name = self._status_name(status)
            if name == "infeasible":
                return CpSatAnalysisResult(
                    tuple(solutions),
                    True,
                    name,
                    perf_counter() - started,
                    total_branches,
                    total_conflicts,
                )
            if name == "unknown":
                return CpSatAnalysisResult(
                    tuple(solutions),
                    False,
                    name,
                    perf_counter() - started,
                    total_branches,
                    total_conflicts,
                )
            assembly = self._decode_solution(solver)
            self.puzzle.validate_assembly(assembly)
            canonical = self.puzzle.canonicalize(assembly)
            solutions.append(canonical)
            self.block_orbits((assembly,))
            if max_orbits is not None and len(solutions) >= max_orbits:
                return CpSatAnalysisResult(
                    tuple(solutions),
                    False,
                    "limit",
                    perf_counter() - started,
                    total_branches,
                    total_conflicts,
                )

