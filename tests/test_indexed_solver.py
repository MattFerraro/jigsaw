from __future__ import annotations

import unittest
from pathlib import Path

from dual_jigsaw.indexed_solver import IndexedExactAnalyzer
from dual_jigsaw.serialization import load_assembly, load_puzzle
from dual_jigsaw.solver import ExactAnalyzer
from tests.helpers import grid_puzzle


ROOT = Path(__file__).resolve().parents[1]


class IndexedSolverTests(unittest.TestCase):
    def test_certifies_saved_exact_two_candidate(self) -> None:
        stem = ROOT / "examples" / "exact_two_nontrivial_rotatable_10x10"
        puzzle = load_puzzle(stem.with_suffix(".json"))
        first = load_assembly(f"{stem}_a.json")
        second = load_assembly(f"{stem}_b.json")
        result = IndexedExactAnalyzer(puzzle).find_additional_solution(
            (first, second), fixed_placements={0: first.cells[0]}
        )
        self.assertTrue(result.proves_no_additional_solution)

    def test_finds_a_known_third_orbit(self) -> None:
        puzzle = grid_puzzle(
            interchangeable_interior=True, interchangeable_top=True
        )
        known = ExactAnalyzer(puzzle).analyze(max_orbits=None).solutions
        result = IndexedExactAnalyzer(puzzle).find_additional_solution(known[:2])
        self.assertEqual("feasible", result.status)
        self.assertIsNotNone(result.additional_solution)


if __name__ == "__main__":
    unittest.main()
