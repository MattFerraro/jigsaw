#!/usr/bin/env python3
"""Render the monolithic candidate's two intended assemblies as color grids."""

from __future__ import annotations

import argparse
import html
import json
from pathlib import Path

from dual_jigsaw.large_search import (
    coordinate_permutation_assembly,
    identity_assembly,
)


def _piece_colors(rows: int, columns: int) -> dict[str, str]:
    """A unique, orderly left-to-right HSL gradient for the identity grid."""

    first = identity_assembly(rows, columns)
    colors = {}
    for row in range(rows):
        lightness = 43.0 + 14.0 * row / max(rows - 1, 1)
        for column in range(columns):
            hue = 225.0 - 205.0 * column / max(columns - 1, 1)
            piece = first.at(row, column).piece
            colors[piece] = f"hsl({hue:.6f} 78% {lightness:.6f}%)"
    if len(set(colors.values())) != rows * columns:
        raise AssertionError("piece colors are not unique")
    return colors


def _svg(assembly, colors: dict[str, str], title: str, cell_size: int) -> str:
    width = assembly.columns * cell_size
    height = assembly.rows * cell_size
    gap = max(cell_size * 0.025, 0.25)
    square_size = cell_size - 2 * gap
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" '
            f'height="{height}" viewBox="0 0 {width} {height}" '
            'shape-rendering="geometricPrecision">'
        ),
        f"  <title>{html.escape(title)}</title>",
        (
            "  <desc>One thousand uniquely colored physical pieces arranged "
            "on a 25 by 40 grid.</desc>"
        ),
        "  <style>",
        "    svg { background: #f7f7f5; }",
        "    rect { stroke: #111827; stroke-opacity: 0.22; stroke-width: 0.35; }",
        "  </style>",
        '  <g id="pieces">',
    ]
    for slot, placement in enumerate(assembly.cells):
        row, column = divmod(slot, assembly.columns)
        x = column * cell_size + gap
        y = row * cell_size + gap
        piece_number = int(placement.piece[1:]) + 1
        lines.append(
            (
                f'    <rect id="piece-{piece_number}" '
                f'data-piece="{html.escape(placement.piece)}" '
                f'data-rotation="{placement.rotation}" '
                f'x="{x:.3f}" y="{y:.3f}" '
                f'width="{square_size:.3f}" height="{square_size:.3f}" '
                f'fill="{colors[placement.piece]}" />'
            )
        )
    lines.extend(("  </g>", "</svg>", ""))
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("parameters")
    parser.add_argument("output_directory")
    parser.add_argument("--cell-size", type=int, default=20)
    args = parser.parse_args()
    if args.cell_size <= 0:
        parser.error("cell size must be positive")

    parameter_path = Path(args.parameters)
    output_directory = Path(args.output_directory)
    with parameter_path.open(encoding="utf-8") as handle:
        parameters = json.load(handle)
    rows = int(parameters["rows"])
    columns = int(parameters["columns"])
    first = identity_assembly(rows, columns)
    second = coordinate_permutation_assembly(
        rows,
        columns,
        tuple(parameters["row_permutation"]),
        tuple(parameters["column_permutation"]),
        rotations_by_slot={
            int(slot): int(rotation)
            for slot, rotation in parameters["rotations_by_slot"].items()
        },
    )
    colors = _piece_colors(rows, columns)
    output_directory.mkdir(parents=True, exist_ok=True)
    (output_directory / "configuration-a.svg").write_text(
        _svg(first, colors, "Configuration A — ordered physical-piece colors", args.cell_size),
        encoding="utf-8",
    )
    (output_directory / "configuration-b.svg").write_text(
        _svg(second, colors, "Configuration B — the same colors rearranged", args.cell_size),
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
