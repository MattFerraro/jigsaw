from __future__ import annotations

import io
import json
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from dual_jigsaw.cli import main
from dual_jigsaw.serialization import (
    assembly_from_dict,
    assembly_to_dict,
    load_assembly,
    load_puzzle,
    puzzle_from_dict,
    puzzle_to_dict,
)
from dual_jigsaw.solver import ExactAnalyzer
from tests.helpers import grid_puzzle, solved_assembly


ROOT = Path(__file__).resolve().parents[1]


class SerializationAndCliTests(unittest.TestCase):
    def test_json_schemas_are_well_formed_json(self) -> None:
        for name in ("puzzle.schema.json", "assembly.schema.json"):
            with (ROOT / "schemas" / name).open(encoding="utf-8") as handle:
                schema = json.load(handle)
            self.assertEqual("https://json-schema.org/draft/2020-12/schema", schema["$schema"])

    def test_puzzle_round_trip(self) -> None:
        puzzle = grid_puzzle(interchangeable_interior=True)
        self.assertEqual(puzzle, puzzle_from_dict(puzzle_to_dict(puzzle)))

    def test_assembly_round_trip(self) -> None:
        assembly = solved_assembly()
        self.assertEqual(assembly, assembly_from_dict(assembly_to_dict(assembly)))

    def test_example_is_exactly_two(self) -> None:
        puzzle = load_puzzle(ROOT / "examples" / "exact_two_trivial_3x4.json")
        result = ExactAnalyzer(puzzle).analyze()
        self.assertTrue(result.certifies_exactly_two)

    def test_rotatable_example_has_one_orbit_from_four_raw_solutions(self) -> None:
        puzzle = load_puzzle(ROOT / "examples" / "rotatable_unique_2x2.json")
        result = ExactAnalyzer(puzzle).analyze(max_orbits=None)
        self.assertEqual("exactly_one", result.classification)
        self.assertEqual(4, result.raw_solutions_visited)

    def test_nontrivial_rotatable_3x4_candidate(self) -> None:
        stem = ROOT / "examples" / "exact_two_nontrivial_rotatable_3x4"
        puzzle = load_puzzle(stem.with_suffix(".json"))
        first = load_assembly(f"{stem}_a.json")
        second = load_assembly(f"{stem}_b.json")
        result = ExactAnalyzer(puzzle).analyze(max_orbits=3)
        self.assertTrue(result.certifies_exactly_two)
        self.assertEqual(4, result.raw_solutions_visited)
        expected = {
            puzzle.canonicalize(first).encoding(),
            puzzle.canonicalize(second).encoding(),
        }
        self.assertEqual(expected, {solution.encoding() for solution in result.solutions})
        from dual_jigsaw.metrics import compare_assemblies

        report = compare_assemblies(puzzle, first, second)
        self.assertTrue(report.passes)
        self.assertAlmostEqual(10 / 12, report.piece_displacement)
        self.assertEqual(1, report.shared_adjacencies)
        self.assertAlmostEqual(2 / 12, report.largest_preserved_component_fraction)
        self.assertEqual(
            {"c0", "c1"},
            {
                connector.profile
                for piece in puzzle.pieces
                for connector in piece.sides
                if not connector.is_flat
            },
        )

    def test_omitted_rotation_field_defaults_to_all_four(self) -> None:
        data = puzzle_to_dict(grid_puzzle(rows=2, columns=2))
        del data["allowed_rotations"]
        self.assertEqual((0, 90, 180, 270), puzzle_from_dict(data).allowed_rotations)

    def test_cli_json_output(self) -> None:
        output = io.StringIO()
        with redirect_stdout(output):
            exit_code = main(
                [
                    "analyze",
                    str(ROOT / "examples" / "exact_two_trivial_3x4.json"),
                    "--json",
                ]
            )
        self.assertEqual(0, exit_code)
        data = json.loads(output.getvalue())
        self.assertEqual("exactly_two", data["classification"])
        self.assertTrue(data["certifies_exactly_two"])

    def test_cli_indexed_certification(self) -> None:
        stem = ROOT / "examples" / "exact_two_nontrivial_rotatable_3x4"
        output = io.StringIO()
        with redirect_stdout(output):
            exit_code = main(
                [
                    "certify",
                    str(stem.with_suffix(".json")),
                    f"{stem}_a.json",
                    f"{stem}_b.json",
                    "--backend",
                    "indexed",
                    "--json",
                ]
            )
        self.assertEqual(0, exit_code)
        data = json.loads(output.getvalue())
        self.assertEqual("indexed", data["backend"])
        self.assertTrue(data["certifies_exactly_two"])
        self.assertIn("search_nodes", data)


if __name__ == "__main__":
    unittest.main()
