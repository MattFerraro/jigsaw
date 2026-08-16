from __future__ import annotations

import unittest
from pathlib import Path

from dual_jigsaw.serialization import load_assembly, load_puzzle
from dual_jigsaw.synthesis import synthesize_maximal_profiles
from dual_jigsaw.cp_sat_solver import CpSatExactAnalyzer
from dual_jigsaw.z3_solver import Z3ExactAnalyzer
from dual_jigsaw.solver import ExactAnalyzer
from tests.helpers import grid_puzzle


ROOT = Path(__file__).resolve().parents[1]


class SynthesisAndZ3Tests(unittest.TestCase):
    def test_maximal_synthesis_reconstructs_exact_two_target(self) -> None:
        stem = ROOT / "examples" / "exact_two_nontrivial_rotatable_3x4"
        first = load_assembly(f"{stem}_a.json")
        second = load_assembly(f"{stem}_b.json")
        synthesis = synthesize_maximal_profiles(first, second)
        self.assertEqual(8, synthesis.profile_count)
        self.assertEqual(34, sum(synthesis.component_sizes))
        result = Z3ExactAnalyzer(synthesis.puzzle).analyze(max_orbits=3)
        self.assertTrue(result.certifies_exactly_two)

    def test_z3_analyzer_certifies_optimized_fixture(self) -> None:
        puzzle = load_puzzle(
            ROOT / "examples" / "exact_two_nontrivial_rotatable_3x4.json"
        )
        result = Z3ExactAnalyzer(puzzle).analyze(max_orbits=3)
        self.assertTrue(result.certifies_exactly_two)
        self.assertEqual(2, result.orbit_count)

    def test_cp_sat_direct_third_solution_query(self) -> None:
        stem = ROOT / "examples" / "exact_two_nontrivial_rotatable_3x4"
        puzzle = load_puzzle(stem.with_suffix(".json"))
        first = load_assembly(f"{stem}_a.json")
        second = load_assembly(f"{stem}_b.json")
        result = CpSatExactAnalyzer(puzzle).find_additional_solution((first, second))
        self.assertTrue(result.proves_no_additional_solution)

    def test_cp_sat_full_analysis(self) -> None:
        puzzle = load_puzzle(
            ROOT / "examples" / "exact_two_nontrivial_rotatable_3x4.json"
        )
        result = CpSatExactAnalyzer(puzzle).analyze(max_orbits=3)
        self.assertTrue(result.certifies_exactly_two)

    def test_cp_sat_exclusion_finds_known_additional_solution(self) -> None:
        puzzle = grid_puzzle(
            interchangeable_interior=True, interchangeable_top=True
        )
        known = ExactAnalyzer(puzzle).analyze(max_orbits=None).solutions
        self.assertEqual(4, len(known))
        result = CpSatExactAnalyzer(puzzle).find_additional_solution(known[:2])
        self.assertEqual("feasible", result.status)
        self.assertIsNotNone(result.additional_solution)


if __name__ == "__main__":
    unittest.main()
