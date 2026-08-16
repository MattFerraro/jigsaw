"""Stable JSON serialization for puzzles and assemblies."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from .model import Assembly, Direction, Piece, Placement, Puzzle, ValidationError


def puzzle_from_dict(data: Mapping[str, Any]) -> Puzzle:
    try:
        rows = int(data["rows"])
        columns = int(data["columns"])
        raw_pieces = data["pieces"]
    except (KeyError, TypeError, ValueError) as error:
        raise ValidationError("puzzle JSON requires integer rows/columns and pieces") from error
    if not isinstance(raw_pieces, list):
        raise ValidationError("puzzle pieces must be a list")

    pieces = []
    for raw_piece in raw_pieces:
        if not isinstance(raw_piece, Mapping):
            raise ValidationError("each puzzle piece must be an object")
        try:
            piece_id = str(raw_piece["id"])
            sides = raw_piece["sides"]
        except KeyError as error:
            raise ValidationError("each piece requires id and sides") from error
        if not isinstance(sides, Mapping):
            raise ValidationError(f"piece {piece_id!r} sides must be an object")
        pieces.append(Piece.from_mapping(piece_id, {str(k): str(v) for k, v in sides.items()}))

    try:
        rotations = tuple(
            int(value) for value in data.get("allowed_rotations", [0, 90, 180, 270])
        )
        symmetries = tuple(str(value) for value in data.get("symmetries", ["identity"]))
    except (TypeError, ValueError) as error:
        raise ValidationError("allowed_rotations and symmetries must be lists") from error
    return Puzzle(rows, columns, tuple(pieces), rotations, symmetries)


def puzzle_to_dict(puzzle: Puzzle) -> dict[str, Any]:
    return {
        "rows": puzzle.rows,
        "columns": puzzle.columns,
        "allowed_rotations": list(puzzle.allowed_rotations),
        "symmetries": list(puzzle.symmetries),
        "pieces": [
            {
                "id": piece.id,
                "sides": {
                    direction.value: str(piece.connector(direction)) for direction in Direction
                },
            }
            for piece in puzzle.pieces
        ],
    }


def assembly_from_dict(data: Mapping[str, Any]) -> Assembly:
    try:
        rows = int(data["rows"])
        columns = int(data["columns"])
        raw_rows = data["cells"]
    except (KeyError, TypeError, ValueError) as error:
        raise ValidationError("assembly JSON requires rows, columns, and cells") from error
    if not isinstance(raw_rows, list) or len(raw_rows) != rows:
        raise ValidationError("assembly cells must contain exactly the declared number of rows")
    parsed_rows: list[list[Placement]] = []
    for raw_row in raw_rows:
        if not isinstance(raw_row, list) or len(raw_row) != columns:
            raise ValidationError("every assembly row must have the declared column count")
        parsed_row = []
        for raw_cell in raw_row:
            if not isinstance(raw_cell, Mapping) or "piece" not in raw_cell:
                raise ValidationError("every assembly cell requires a piece")
            parsed_row.append(
                Placement(str(raw_cell["piece"]), int(raw_cell.get("rotation", 0)))
            )
        parsed_rows.append(parsed_row)
    return Assembly.from_rows(parsed_rows)


def assembly_to_dict(assembly: Assembly) -> dict[str, Any]:
    return {
        "rows": assembly.rows,
        "columns": assembly.columns,
        "cells": [
            [
                {
                    "piece": assembly.at(row, column).piece,
                    "rotation": assembly.at(row, column).rotation,
                }
                for column in range(assembly.columns)
            ]
            for row in range(assembly.rows)
        ],
    }


def load_json(path: str | Path) -> Any:
    try:
        with Path(path).open("r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, json.JSONDecodeError) as error:
        raise ValidationError(f"cannot read JSON from {path}: {error}") from error


def load_puzzle(path: str | Path) -> Puzzle:
    data = load_json(path)
    if not isinstance(data, Mapping):
        raise ValidationError("puzzle JSON root must be an object")
    return puzzle_from_dict(data)


def load_assembly(path: str | Path) -> Assembly:
    data = load_json(path)
    if not isinstance(data, Mapping):
        raise ValidationError("assembly JSON root must be an object")
    return assembly_from_dict(data)
