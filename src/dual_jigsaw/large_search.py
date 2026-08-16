"""Heuristic target generation for large, freely rotatable puzzles."""

from __future__ import annotations

import random
from dataclasses import dataclass

from .metrics import NontrivialityReport, compare_assemblies
from .model import Assembly, Direction, Placement, ROTATIONS
from .synthesis import MaximalProfileSynthesis, synthesize_maximal_profiles


def boundary_directions(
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


def identity_assembly(rows: int, columns: int) -> Assembly:
    width = len(str(rows * columns - 1))
    return Assembly(
        rows,
        columns,
        tuple(
            Placement(f"p{slot:0{width}d}", 0) for slot in range(rows * columns)
        ),
    )


def _derangement(values: list[int], rng: random.Random) -> list[int]:
    if len(values) <= 1:
        return values.copy()
    shuffled = values.copy()
    for _ in range(100):
        rng.shuffle(shuffled)
        if all(slot != piece for slot, piece in zip(values, shuffled)):
            return shuffled.copy()
    # Sattolo's algorithm guarantees one cycle and hence no fixed point.
    shuffled = values.copy()
    for index in range(len(shuffled) - 1, 0, -1):
        other = rng.randrange(index)
        shuffled[index], shuffled[other] = shuffled[other], shuffled[index]
    return shuffled


def _fitting_rotations(
    local_flats: frozenset[Direction], global_flats: frozenset[Direction]
) -> tuple[int, ...]:
    return tuple(
        rotation
        for rotation in ROTATIONS
        if {direction.rotated(rotation) for direction in local_flats}
        == set(global_flats)
    )


def random_class_derangement(
    rows: int, columns: int, rng: random.Random
) -> Assembly:
    first = identity_assembly(rows, columns)
    slots_by_class = {0: [], 1: [], 2: []}
    flats_by_slot = []
    for slot in range(rows * columns):
        row, column = divmod(slot, columns)
        flats = boundary_directions(rows, columns, row, column)
        flats_by_slot.append(flats)
        slots_by_class[len(flats)].append(slot)

    order = [0] * (rows * columns)
    for flat_count, slots in slots_by_class.items():
        pieces = _derangement(slots, rng)
        for slot, piece in zip(slots, pieces):
            order[slot] = piece

    placements = []
    for slot, piece in enumerate(order):
        rotations = _fitting_rotations(flats_by_slot[piece], flats_by_slot[slot])
        if not rotations:
            raise AssertionError("class-preserving permutation has no fitting rotation")
        rotation = rng.choice(rotations)
        placements.append(Placement(first.cells[piece].piece, rotation))
    return Assembly(rows, columns, tuple(placements))


@dataclass(frozen=True, slots=True)
class LargeCandidate:
    sample: int
    synthesis: MaximalProfileSynthesis
    metrics: NontrivialityReport

    @property
    def score(self) -> tuple[float, ...]:
        return (
            1.0 if self.metrics.passes else 0.0,
            float(self.synthesis.profile_count),
            -float(self.synthesis.largest_component),
            -float(sum(size * size for size in self.synthesis.component_sizes)),
            self.metrics.adjacency_distance,
            self.metrics.piece_displacement,
            -self.metrics.largest_preserved_component_fraction,
        )


def sample_large_candidates(
    rows: int,
    columns: int,
    *,
    samples: int,
    seed: int,
    keep: int = 10,
    alpha: float = 0.80,
    delta: float = 0.70,
    gamma: float = 0.25,
) -> tuple[LargeCandidate, ...]:
    if rows < 3 or columns < 3:
        raise ValueError("large-puzzle search requires both dimensions at least three")
    if samples <= 0 or keep <= 0:
        raise ValueError("samples and keep must be positive")
    rng = random.Random(seed)
    first = identity_assembly(rows, columns)
    best: list[LargeCandidate] = []
    for sample in range(samples):
        second = random_class_derangement(rows, columns, rng)
        synthesis = synthesize_maximal_profiles(first, second)
        metrics = compare_assemblies(
            synthesis.puzzle,
            first,
            second,
            alpha=alpha,
            delta=delta,
            gamma=gamma,
        )
        candidate = LargeCandidate(sample, synthesis, metrics)
        best.append(candidate)
        best.sort(key=lambda item: item.score, reverse=True)
        del best[keep:]
    return tuple(best)


def _evaluate_candidate(
    first: Assembly,
    second: Assembly,
    sample: int,
    *,
    alpha: float,
    delta: float,
    gamma: float,
) -> LargeCandidate:
    synthesis = synthesize_maximal_profiles(first, second)
    metrics = compare_assemblies(
        synthesis.puzzle,
        first,
        second,
        alpha=alpha,
        delta=delta,
        gamma=gamma,
    )
    return LargeCandidate(sample, synthesis, metrics)


def _mutate_target(
    assembly: Assembly, rng: random.Random
) -> Assembly:
    rows, columns = assembly.rows, assembly.columns
    cells = list(assembly.cells)
    slots_by_class = {0: [], 1: [], 2: []}
    flats_by_piece = {}
    identity = identity_assembly(rows, columns)
    for slot in range(rows * columns):
        row, column = divmod(slot, columns)
        flats = boundary_directions(rows, columns, row, column)
        slots_by_class[len(flats)].append(slot)
        identity_piece = identity.cells[slot].piece
        flats_by_piece[identity_piece] = flats

    interior_slots = slots_by_class[0]
    if interior_slots and rng.random() < 0.35:
        slot = rng.choice(interior_slots)
        current = cells[slot]
        choices = [rotation for rotation in ROTATIONS if rotation != current.rotation]
        cells[slot] = Placement(current.piece, rng.choice(choices))
        return Assembly(rows, columns, tuple(cells))

    movable_classes = [slots for slots in slots_by_class.values() if len(slots) >= 2]
    slots = rng.choice(movable_classes)
    first_slot, second_slot = rng.sample(slots, 2)
    first_piece = cells[first_slot].piece
    second_piece = cells[second_slot].piece
    for destination, piece in (
        (first_slot, second_piece),
        (second_slot, first_piece),
    ):
        row, column = divmod(destination, columns)
        rotations = _fitting_rotations(
            flats_by_piece[piece],
            boundary_directions(rows, columns, row, column),
        )
        cells[destination] = Placement(piece, rng.choice(rotations))
    return Assembly(rows, columns, tuple(cells))


def optimize_large_candidate(
    rows: int,
    columns: int,
    *,
    iterations: int,
    seed: int,
    initial_samples: int = 100,
    alpha: float = 0.80,
    delta: float = 0.70,
    gamma: float = 0.25,
) -> LargeCandidate:
    """Hill-climb port-component structure using class-preserving mutations."""

    if iterations <= 0:
        raise ValueError("iterations must be positive")
    first = identity_assembly(rows, columns)
    current = sample_large_candidates(
        rows,
        columns,
        samples=initial_samples,
        seed=seed,
        keep=1,
        alpha=alpha,
        delta=delta,
        gamma=gamma,
    )[0]
    best = current
    rng = random.Random(seed ^ 0xD0A1_51A5)
    stagnation = 0
    for iteration in range(1, iterations + 1):
        proposal_assembly = _mutate_target(current.synthesis.second, rng)
        proposal = _evaluate_candidate(
            first,
            proposal_assembly,
            iteration,
            alpha=alpha,
            delta=delta,
            gamma=gamma,
        )
        if proposal.score > current.score:
            current = proposal
            stagnation = 0
            if proposal.score > best.score:
                best = proposal
        else:
            stagnation += 1
        if stagnation >= 500:
            restart_assembly = random_class_derangement(rows, columns, rng)
            current = _evaluate_candidate(
                first,
                restart_assembly,
                iteration,
                alpha=alpha,
                delta=delta,
                gamma=gamma,
            )
            stagnation = 0
    return best
