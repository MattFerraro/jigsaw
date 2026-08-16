from __future__ import annotations

import unittest
import json
from pathlib import Path

from dual_jigsaw.cp_sat_solver import CpSatExactAnalyzer
from dual_jigsaw.metrics import compare_assemblies
from dual_jigsaw.serialization import load_assembly, load_puzzle
from dual_jigsaw.synthesis import synthesize_maximal_profiles


ROOT = Path(__file__).resolve().parents[1]


class LargeCandidateTests(unittest.TestCase):
    def test_10x10_candidate_metrics_and_exactness(self) -> None:
        stem = ROOT / "examples" / "exact_two_nontrivial_rotatable_10x10"
        puzzle = load_puzzle(stem.with_suffix(".json"))
        first = load_assembly(f"{stem}_a.json")
        second = load_assembly(f"{stem}_b.json")
        reconstructed = synthesize_maximal_profiles(first, second)
        self.assertEqual(puzzle, reconstructed.puzzle)
        self.assertEqual(39, reconstructed.profile_count)
        self.assertEqual(4, len(puzzle.orbit(first)))
        self.assertEqual(4, len(puzzle.orbit(second)))
        report = compare_assemblies(puzzle, first, second)
        self.assertTrue(report.passes)
        self.assertAlmostEqual(0.94, report.piece_displacement)
        self.assertAlmostEqual(0.9349112426035503, report.adjacency_distance)
        self.assertEqual(4, report.largest_preserved_component)
        profiles = {
            connector.profile
            for piece in puzzle.pieces
            for connector in piece.sides
            if not connector.is_flat
        }
        self.assertEqual(39, len(profiles))
        exact = CpSatExactAnalyzer(
            puzzle, timeout_seconds=30, workers=8, random_seed=2
        ).find_additional_solution((first, second))
        self.assertTrue(exact.proves_no_additional_solution)
        with Path(f"{stem}_report.json").open(encoding="utf-8") as handle:
            saved_report = json.load(handle)
        self.assertTrue(saved_report["exactness"]["proves_exactly_two_orbits"])


if __name__ == "__main__":
    unittest.main()
