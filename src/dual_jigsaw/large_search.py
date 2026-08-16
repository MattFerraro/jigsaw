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


def _short_chunk_lengths(total: int, maximum: int) -> tuple[int, ...]:
    """Partition a line into chunks no longer than maximum, avoiding singletons."""

    if total < 2:
        raise ValueError("the interior width must be at least two")
    if maximum < 2:
        raise ValueError("chunk_width must be at least two")
    quotient, remainder = divmod(total, maximum)
    if remainder == 0:
        return (maximum,) * quotient
    if remainder == 1 and quotient:
        return (maximum,) * (quotient - 1) + (maximum - 1, 2)
    return (maximum,) * quotient + (remainder,)


def structured_chunk_derangement(
    rows: int,
    columns: int,
    *,
    chunk_width: int = 4,
    seed: int = 0,
    reverse_probability: float = 0.5,
) -> Assembly:
    """Construct a class-correct target from deranged short interior chunks.

    Consecutive pieces inside each chunk retain their intended adjacency.  A
    chunk may also be reversed, in which case every member is rotated 180
    degrees.  Chunks of equal length are deranged as units; boundary and corner
    pieces are deranged separately.  The resulting target therefore has high
    displacement while its deliberately preserved adjacency components remain
    bounded by ``chunk_width`` absent accidental contacts.
    """

    if rows < 3 or columns < 4:
        raise ValueError("structured chunk generation requires at least a 3x4 board")
    if not 0.0 <= reverse_probability <= 1.0:
        raise ValueError("reverse_probability must lie in [0, 1]")
    rng = random.Random(seed)
    first = identity_assembly(rows, columns)
    target: list[Placement | None] = [None] * (rows * columns)

    lengths = _short_chunk_lengths(columns - 2, chunk_width)
    chunks_by_length: dict[int, list[tuple[int, ...]]] = {}
    for row in range(1, rows - 1):
        column = 1
        for length in lengths:
            chunk = tuple(row * columns + offset for offset in range(column, column + length))
            chunks_by_length.setdefault(length, []).append(chunk)
            column += length

    for chunks in chunks_by_length.values():
        source_order = _derangement(list(range(len(chunks))), rng)
        for destination_index, source_index in enumerate(source_order):
            destination = chunks[destination_index]
            source = chunks[source_index]
            reverse = rng.random() < reverse_probability
            if reverse:
                source = tuple(reversed(source))
            rotation = 180 if reverse else 0
            for destination_slot, source_slot in zip(destination, source):
                target[destination_slot] = Placement(
                    first.cells[source_slot].piece, rotation
                )

    flats_by_slot = []
    boundary_slots_by_class = {1: [], 2: []}
    for slot in range(rows * columns):
        row, column = divmod(slot, columns)
        flats = boundary_directions(rows, columns, row, column)
        flats_by_slot.append(flats)
        if flats:
            boundary_slots_by_class[len(flats)].append(slot)

    for slots in boundary_slots_by_class.values():
        source_slots = _derangement(slots, rng)
        for destination_slot, source_slot in zip(slots, source_slots):
            rotations = _fitting_rotations(
                flats_by_slot[source_slot], flats_by_slot[destination_slot]
            )
            target[destination_slot] = Placement(
                first.cells[source_slot].piece, rng.choice(rotations)
            )

    if any(placement is None for placement in target):
        raise AssertionError("structured construction did not populate every cell")
    return Assembly(rows, columns, tuple(target))  # type: ignore[arg-type]


def coordinate_permutation_assembly(
    rows: int,
    columns: int,
    row_permutation: tuple[int, ...],
    column_permutation: tuple[int, ...],
    *,
    rotations_by_slot: dict[int, int] | None = None,
) -> Assembly:
    """Build one monolithic target from coupled row/column coordinates.

    The outer row and column indices remain fixed, which preserves all true
    boundary classes.  Optional quarter turns are restricted to interior target
    cells; they couple horizontal and vertical physical-port systems.
    """

    if sorted(row_permutation) != list(range(rows)):
        raise ValueError("row_permutation must be a permutation of all row indices")
    if sorted(column_permutation) != list(range(columns)):
        raise ValueError(
            "column_permutation must be a permutation of all column indices"
        )
    if (
        row_permutation[0] != 0
        or row_permutation[-1] != rows - 1
        or column_permutation[0] != 0
        or column_permutation[-1] != columns - 1
    ):
        raise ValueError("coordinate permutations must fix all four outer indices")
    rotations = rotations_by_slot or {}
    for slot, rotation in rotations.items():
        if not 0 <= slot < rows * columns:
            raise ValueError(f"rotation slot {slot} is outside the board")
        row, column = divmod(slot, columns)
        if row in (0, rows - 1) or column in (0, columns - 1):
            raise ValueError("coordinate coupling rotations must be interior")
        if rotation not in ROTATIONS:
            raise ValueError(f"invalid coupling rotation {rotation}")

    first = identity_assembly(rows, columns)
    return Assembly(
        rows,
        columns,
        tuple(
            Placement(
                first.at(row_permutation[row], column_permutation[column]).piece,
                rotations.get(row * columns + column, 0),
            )
            for row in range(rows)
            for column in range(columns)
        ),
    )


class _PortComponentEvaluator:
    """Fast union-find scorer for the two induced physical-port matchings."""

    def __init__(self, first: Assembly):
        self.first = first
        self.piece_index = {
            placement.piece: index for index, placement in enumerate(first.cells)
        }
        self.port_count = 4 * len(first.cells)
        self.base_parent = list(range(self.port_count))
        self.nonflat_ports: set[int] = set()
        self._add_matching(self.base_parent, first)

    def _port(self, placement: Placement, global_direction: Direction) -> int:
        local_direction = global_direction.rotated(-placement.rotation)
        return 4 * self.piece_index[placement.piece] + local_direction.index

    @staticmethod
    def _find(parent: list[int], item: int) -> int:
        while parent[item] != item:
            parent[item] = parent[parent[item]]
            item = parent[item]
        return item

    def _union(self, parent: list[int], first: int, second: int) -> None:
        first_root = self._find(parent, first)
        second_root = self._find(parent, second)
        if first_root != second_root:
            parent[second_root] = first_root

    def _add_matching(self, parent: list[int], assembly: Assembly) -> None:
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
                    first_port = self._port(here, direction)
                    second_port = self._port(there, direction.opposite)
                    self.nonflat_ports.add(first_port)
                    self.nonflat_ports.add(second_port)
                    self._union(parent, first_port, second_port)

    def score(self, second: Assembly) -> tuple[tuple[int, int, int], tuple[int, ...]]:
        parent = self.base_parent.copy()
        self._add_matching(parent, second)
        sizes: dict[int, int] = {}
        for port in self.nonflat_ports:
            root = self._find(parent, port)
            sizes[root] = sizes.get(root, 0) + 1
        component_sizes = tuple(sizes.values())
        return (
            (
                len(component_sizes),
                -max(component_sizes, default=0),
                -sum(size * size for size in component_sizes),
            ),
            component_sizes,
        )


def optimize_structured_candidate(
    rows: int,
    columns: int,
    *,
    iterations: int,
    seed: int,
    chunk_width: int = 4,
    max_component_target: int = 64,
    alpha: float = 0.80,
    delta: float = 0.70,
    gamma: float = 0.25,
) -> LargeCandidate:
    """Hill-climb port structure while retaining a strongly displaced target.

    Large port components are reduced to ``max_component_target`` before the
    search maximizes the total profile count.  Mutations mix whole-chunk swaps
    with occasional individual interior and boundary-class swaps.
    """

    if iterations <= 0:
        raise ValueError("iterations must be positive")
    if max_component_target < 2:
        raise ValueError("max_component_target must be at least two")
    first = identity_assembly(rows, columns)
    current = structured_chunk_derangement(
        rows, columns, chunk_width=chunk_width, seed=seed
    )
    evaluator = _PortComponentEvaluator(first)
    current_stats, _ = evaluator.score(current)
    best = current
    best_stats = current_stats
    rng = random.Random(seed ^ 0x5EED_C4C4)

    lengths = _short_chunk_lengths(columns - 2, chunk_width)
    chunks_by_length: dict[int, list[tuple[int, ...]]] = {}
    for row in range(1, rows - 1):
        column = 1
        for length in lengths:
            chunks_by_length.setdefault(length, []).append(
                tuple(
                    row * columns + offset
                    for offset in range(column, column + length)
                )
            )
            column += length
    movable_buckets = [
        chunks for chunks in chunks_by_length.values() if len(chunks) >= 2
    ]
    interior_slots = [
        row * columns + column
        for row in range(1, rows - 1)
        for column in range(1, columns - 1)
    ]
    boundary_slots_by_class = {1: [], 2: []}
    flats_by_piece = {}
    for slot, placement in enumerate(first.cells):
        row, column = divmod(slot, columns)
        flats = boundary_directions(rows, columns, row, column)
        flats_by_piece[placement.piece] = flats
        if flats:
            boundary_slots_by_class[len(flats)].append(slot)

    def objective(stats: tuple[int, int, int]) -> tuple[int, int, int, int]:
        profiles, negative_largest, negative_sum_squares = stats
        largest = -negative_largest
        return (
            -max(largest - max_component_target, 0),
            profiles,
            -largest,
            negative_sum_squares,
        )

    for _ in range(iterations):
        cells = list(current.cells)
        mutation = rng.random()
        if mutation < 0.70:
            chunks = rng.choice(movable_buckets)
            first_chunk, second_chunk = rng.sample(chunks, 2)
            first_values = [cells[slot] for slot in first_chunk]
            second_values = [cells[slot] for slot in second_chunk]
            for slot, placement in zip(first_chunk, second_values):
                cells[slot] = placement
            for slot, placement in zip(second_chunk, first_values):
                cells[slot] = placement
        elif mutation < 0.90:
            first_slot, second_slot = rng.sample(interior_slots, 2)
            first_piece = cells[first_slot].piece
            second_piece = cells[second_slot].piece
            cells[first_slot] = Placement(second_piece, rng.choice(ROTATIONS))
            cells[second_slot] = Placement(first_piece, rng.choice(ROTATIONS))
        else:
            slots = rng.choice(list(boundary_slots_by_class.values()))
            first_slot, second_slot = rng.sample(slots, 2)
            first_piece = cells[first_slot].piece
            second_piece = cells[second_slot].piece
            for destination, piece in (
                (first_slot, second_piece),
                (second_slot, first_piece),
            ):
                row, column = divmod(destination, columns)
                fitting = _fitting_rotations(
                    flats_by_piece[piece],
                    boundary_directions(rows, columns, row, column),
                )
                cells[destination] = Placement(piece, rng.choice(fitting))
        proposal = Assembly(rows, columns, tuple(cells))
        proposal_stats, _ = evaluator.score(proposal)
        if objective(proposal_stats) > objective(current_stats):
            current = proposal
            current_stats = proposal_stats
            if objective(proposal_stats) > objective(best_stats):
                best = proposal
                best_stats = proposal_stats

    return _evaluate_candidate(
        first,
        best,
        iterations,
        alpha=alpha,
        delta=delta,
        gamma=gamma,
    )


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
