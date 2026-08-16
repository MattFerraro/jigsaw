from __future__ import annotations

import unittest

from dual_jigsaw.model import (
    Connector,
    Piece,
    Puzzle,
    ROTATIONS,
    ValidationError,
)
from tests.helpers import grid_puzzle, solved_assembly


class ConnectorTests(unittest.TestCase):
    def test_only_equal_opposite_polarities_mate(self) -> None:
        self.assertTrue(Connector.parse("x+").compatible_with(Connector.parse("x-")))
        self.assertFalse(Connector.parse("x+").compatible_with(Connector.parse("y-")))
        self.assertFalse(Connector.parse("x+").compatible_with(Connector.parse("x+")))
        self.assertFalse(Connector.parse("flat").compatible_with(Connector.parse("flat")))

    def test_rejects_invalid_connector_notation(self) -> None:
        for value in ("x", "+", "flat+", "has space+"):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                Connector.parse(value)


class ModelTests(unittest.TestCase):
    def test_four_way_rotation_is_the_default(self) -> None:
        fixed = grid_puzzle(rows=2, columns=2)
        rotatable = Puzzle(fixed.rows, fixed.columns, fixed.pieces)
        self.assertEqual(ROTATIONS, rotatable.allowed_rotations)

    def test_rejects_opposite_flat_sides(self) -> None:
        with self.assertRaisesRegex(ValidationError, "adjacent"):
            Piece.from_mapping(
                "bad", {"N": "flat", "E": "x+", "S": "flat", "W": "x-"}
            )

    def test_unique_grid_assembly_is_valid(self) -> None:
        puzzle = grid_puzzle()
        self.assertEqual((), puzzle.validation_errors(solved_assembly()))
        puzzle.validate_assembly(solved_assembly())

    def test_wrong_boundary_piece_is_invalid(self) -> None:
        assembly = solved_assembly()
        cells = list(assembly.cells)
        cells[0], cells[1] = cells[1], cells[0]
        errors = grid_puzzle().validation_errors(
            type(assembly)(assembly.rows, assembly.columns, tuple(cells))
        )
        self.assertTrue(any("incorrect flat sides" in error for error in errors))

    def test_fixed_orientation_cannot_declare_rotation_symmetry(self) -> None:
        base = grid_puzzle(rows=2, columns=2)
        with self.assertRaisesRegex(ValidationError, "preserve allowed_rotations"):
            Puzzle(
                base.rows,
                base.columns,
                base.pieces,
                (0,),
                ("identity", "rotate_180"),
            )

    def test_quarter_turn_orbit_is_valid(self) -> None:
        puzzle = grid_puzzle(
            rows=2,
            columns=2,
            allowed_rotations=(0, 90, 180, 270),
            symmetries=("identity", "rotate_90", "rotate_180", "rotate_270"),
        )
        assembly = solved_assembly(rows=2, columns=2)
        orbit = puzzle.orbit(assembly)
        self.assertEqual(4, len(orbit))
        for member in orbit:
            puzzle.validate_assembly(member)

    def test_corner_piece_can_rotate_into_every_corner_only(self) -> None:
        puzzle = grid_puzzle(
            allowed_rotations=ROTATIONS,
            symmetries=("identity",),
        )
        self.assertEqual((0,), puzzle.possible_rotations("p00", 0, 0))
        self.assertEqual((90,), puzzle.possible_rotations("p00", 0, 3))
        self.assertEqual((180,), puzzle.possible_rotations("p00", 2, 3))
        self.assertEqual((270,), puzzle.possible_rotations("p00", 2, 0))
        self.assertEqual((), puzzle.possible_rotations("p00", 0, 1))
        self.assertEqual((), puzzle.possible_rotations("p00", 1, 1))

    def test_boundary_and_interior_classes_remain_invariant(self) -> None:
        puzzle = grid_puzzle(
            allowed_rotations=ROTATIONS,
            symmetries=("identity",),
        )
        self.assertEqual((0,), puzzle.possible_rotations("p01", 0, 1))
        self.assertEqual((90,), puzzle.possible_rotations("p01", 1, 3))
        self.assertEqual((180,), puzzle.possible_rotations("p01", 2, 1))
        self.assertEqual((270,), puzzle.possible_rotations("p01", 1, 0))
        self.assertEqual((), puzzle.possible_rotations("p01", 1, 1))
        self.assertEqual(ROTATIONS, puzzle.possible_rotations("p11", 1, 1))
        self.assertEqual((), puzzle.possible_rotations("p11", 0, 1))

    def test_rejects_wrong_boundary_class_population(self) -> None:
        base = grid_puzzle(rows=2, columns=2)
        pieces = list(base.pieces)
        pieces[0] = Piece.from_mapping(
            "p00", {"N": "flat", "E": "top+", "S": "left+", "W": "other-"}
        )
        with self.assertRaisesRegex(ValidationError, "boundary-class populations"):
            Puzzle(2, 2, tuple(pieces))


if __name__ == "__main__":
    unittest.main()
