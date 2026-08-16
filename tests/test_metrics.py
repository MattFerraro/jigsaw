from __future__ import annotations

import unittest

from dual_jigsaw.metrics import adjacency_set, compare_assemblies
from tests.helpers import grid_puzzle, solved_assembly, swap


class MetricTests(unittest.TestCase):
    def test_identical_assembly_has_zero_distances(self) -> None:
        puzzle = grid_puzzle()
        assembly = solved_assembly()
        report = compare_assemblies(puzzle, assembly, assembly)
        self.assertEqual(0.0, report.piece_displacement)
        self.assertEqual(0.0, report.adjacency_distance)
        self.assertEqual(puzzle.internal_adjacency_count, report.shared_adjacencies)
        self.assertFalse(report.passes)

    def test_two_piece_swap_is_correctly_rejected_as_trivial(self) -> None:
        puzzle = grid_puzzle(interchangeable_interior=True)
        first = solved_assembly()
        second = swap(first, (1, 1), (1, 2))
        puzzle.validate_assembly(second)
        report = compare_assemblies(puzzle, first, second)
        self.assertAlmostEqual(2 / 12, report.piece_displacement)
        self.assertGreater(report.shared_adjacencies, 0)
        self.assertFalse(report.passes_piece_threshold)
        self.assertFalse(report.passes)

    def test_adjacency_set_has_board_edge_count(self) -> None:
        puzzle = grid_puzzle()
        self.assertEqual(
            puzzle.internal_adjacency_count, len(adjacency_set(solved_assembly()))
        )


if __name__ == "__main__":
    unittest.main()

