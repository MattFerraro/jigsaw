from __future__ import annotations

import unittest

from dual_jigsaw.solver import ExactAnalyzer
from tests.helpers import grid_puzzle


class ExactAnalyzerTests(unittest.TestCase):
    def test_zero_solutions(self) -> None:
        result = ExactAnalyzer(grid_puzzle(broken=True)).analyze()
        self.assertTrue(result.search_complete)
        self.assertEqual("no_solutions", result.classification)

    def test_exactly_one_solution(self) -> None:
        result = ExactAnalyzer(grid_puzzle()).analyze()
        self.assertTrue(result.search_complete)
        self.assertEqual("exactly_one", result.classification)
        self.assertEqual(1, result.orbit_count)

    def test_exactly_two_solution_orbits(self) -> None:
        puzzle = grid_puzzle(interchangeable_interior=True)
        result = ExactAnalyzer(puzzle).analyze(max_orbits=3)
        self.assertTrue(result.search_complete)
        self.assertTrue(result.certifies_exactly_two)
        self.assertEqual(2, result.orbit_count)
        for solution in result.solutions:
            puzzle.validate_assembly(solution)

    def test_early_stop_after_third_orbit(self) -> None:
        puzzle = grid_puzzle(
            interchangeable_interior=True, interchangeable_top=True
        )
        result = ExactAnalyzer(puzzle).analyze(max_orbits=3)
        self.assertFalse(result.search_complete)
        self.assertEqual("at_least_3", result.classification)
        self.assertEqual(3, result.orbit_count)

    def test_complete_enumeration_finds_four_orbits(self) -> None:
        puzzle = grid_puzzle(
            interchangeable_interior=True, interchangeable_top=True
        )
        result = ExactAnalyzer(puzzle).analyze(max_orbits=None)
        self.assertTrue(result.search_complete)
        self.assertEqual("exactly_4", result.classification)
        self.assertEqual(4, result.orbit_count)

    def test_four_raw_rotations_collapse_to_one_orbit(self) -> None:
        puzzle = grid_puzzle(
            rows=2,
            columns=2,
            allowed_rotations=(0, 90, 180, 270),
            symmetries=("identity", "rotate_90", "rotate_180", "rotate_270"),
        )
        result = ExactAnalyzer(puzzle).analyze(max_orbits=None)
        self.assertEqual("exactly_one", result.classification)
        self.assertEqual(4, result.raw_solutions_visited)


if __name__ == "__main__":
    unittest.main()

