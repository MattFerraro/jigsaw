"""Global-difference metrics for two valid assemblies of one puzzle."""

from __future__ import annotations

from dataclasses import asdict, dataclass

from .model import Assembly, Puzzle


def adjacency_set(assembly: Assembly) -> frozenset[frozenset[str]]:
    edges: set[frozenset[str]] = set()
    for row in range(assembly.rows):
        for column in range(assembly.columns):
            here = assembly.at(row, column).piece
            if column + 1 < assembly.columns:
                edges.add(frozenset((here, assembly.at(row, column + 1).piece)))
            if row + 1 < assembly.rows:
                edges.add(frozenset((here, assembly.at(row + 1, column).piece)))
    return frozenset(edges)


def _largest_component_size(
    vertices: set[str], edges: frozenset[frozenset[str]]
) -> int:
    neighbors = {vertex: set() for vertex in vertices}
    for edge in edges:
        if len(edge) != 2:
            continue
        first, second = tuple(edge)
        neighbors[first].add(second)
        neighbors[second].add(first)
    largest = 0
    unseen = set(vertices)
    while unseen:
        root = unseen.pop()
        stack = [root]
        size = 0
        while stack:
            current = stack.pop()
            size += 1
            newly_seen = neighbors[current] & unseen
            unseen.difference_update(newly_seen)
            stack.extend(newly_seen)
        largest = max(largest, size)
    return largest


@dataclass(frozen=True, slots=True)
class NontrivialityReport:
    piece_displacement: float
    orientation_aware_displacement: float
    average_manhattan_displacement: float
    adjacency_distance: float
    shared_adjacencies: int
    shared_adjacency_fraction: float
    largest_preserved_component: int
    largest_preserved_component_fraction: float
    alignment_symmetry: str
    passes_piece_threshold: bool
    passes_adjacency_threshold: bool
    passes_component_threshold: bool

    @property
    def passes(self) -> bool:
        return (
            self.passes_piece_threshold
            and self.passes_adjacency_threshold
            and self.passes_component_threshold
        )

    def to_dict(self) -> dict[str, object]:
        result = asdict(self)
        result["passes"] = self.passes
        return result


def compare_assemblies(
    puzzle: Puzzle,
    first: Assembly,
    second: Assembly,
    *,
    alpha: float = 0.80,
    delta: float = 0.70,
    gamma: float = 0.25,
) -> NontrivialityReport:
    puzzle.validate_assembly(first)
    puzzle.validate_assembly(second)
    if not all(0 <= threshold <= 1 for threshold in (alpha, delta, gamma)):
        raise ValueError("alpha, delta, and gamma must lie in [0,1]")

    first_positions = first.position_map()
    first_orientations = first.orientation_map()
    first_edges = adjacency_set(first)
    vertices = set(first_positions)
    count = len(vertices)

    best: tuple[float, str, Assembly, float, float] | None = None
    for symmetry in puzzle.symmetries:
        aligned = puzzle.transform_assembly(second, symmetry)
        second_positions = aligned.position_map()
        second_orientations = aligned.orientation_map()
        displaced = sum(
            first_positions[piece] != second_positions[piece] for piece in vertices
        ) / count
        orientation_displaced = sum(
            first_positions[piece] != second_positions[piece]
            or first_orientations[piece] != second_orientations[piece]
            for piece in vertices
        ) / count
        average_manhattan = sum(
            abs(first_positions[piece][0] - second_positions[piece][0])
            + abs(first_positions[piece][1] - second_positions[piece][1])
            for piece in vertices
        ) / count
        candidate = (displaced, symmetry, aligned, orientation_displaced, average_manhattan)
        if best is None or candidate[:2] < best[:2]:
            best = candidate

    assert best is not None
    displaced, symmetry, aligned, orientation_displaced, average_manhattan = best
    second_edges = adjacency_set(aligned)
    shared = first_edges & second_edges
    union = first_edges | second_edges
    adjacency_distance = 0.0 if not union else 1.0 - len(shared) / len(union)
    largest_component = _largest_component_size(vertices, shared)
    component_fraction = largest_component / count
    shared_fraction = len(shared) / puzzle.internal_adjacency_count

    return NontrivialityReport(
        piece_displacement=displaced,
        orientation_aware_displacement=orientation_displaced,
        average_manhattan_displacement=average_manhattan,
        adjacency_distance=adjacency_distance,
        shared_adjacencies=len(shared),
        shared_adjacency_fraction=shared_fraction,
        largest_preserved_component=largest_component,
        largest_preserved_component_fraction=component_fraction,
        alignment_symmetry=symmetry,
        passes_piece_threshold=displaced >= alpha,
        passes_adjacency_threshold=adjacency_distance >= delta,
        passes_component_threshold=component_fraction <= gamma,
    )

