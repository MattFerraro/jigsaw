# Dual Jigsaw Analyzer

This is the executable combinatorial foundation of the dual-image jigsaw research specification. It has no external Python dependencies and models each placement as a physical piece plus one of four clockwise rotations:

- four-sided pieces with flat or polarized connector labels;
- fixed or quarter-turn piece orientations;
- exact boundary and internal-compatibility checking;
- exact backtracking enumeration;
- configurable whole-board rotational symmetry orbits;
- displacement, adjacency, and preserved-subassembly metrics;
- JSON input and output; and
- a command-line interface and regression suite.

The included `exact_two_trivial_3x4.json` fixture intentionally has exactly two assemblies produced by swapping its two interior pieces. It is a solver regression fixture, **not** a successful nontrivial research construction.

The featured `exact_two_nontrivial_rotatable_3x4.json` fixture is a successful research construction: it has exactly two solution orbits under free individual rotation and passes all configured nontriviality thresholds. Its intended assemblies are the adjacent `_a.json` and `_b.json` files.

## Quick start

From this directory:

```console
PYTHONPATH=src python3 -m dual_jigsaw analyze examples/exact_two_trivial_3x4.json
PYTHONPATH=src python3 -m dual_jigsaw analyze examples/exact_two_nontrivial_rotatable_3x4.json
PYTHONPATH=src python3 -m dual_jigsaw metrics examples/exact_two_nontrivial_rotatable_3x4.json examples/exact_two_nontrivial_rotatable_3x4_a.json examples/exact_two_nontrivial_rotatable_3x4_b.json
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

An editable installation also exposes the `dual-jigsaw` command:

```console
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -e '.[solver]'
dual-jigsaw analyze examples/exact_two_trivial_3x4.json --json
```

## Commands

```console
dual-jigsaw analyze PUZZLE [--max-orbits 3 | --all] [--json]
dual-jigsaw validate PUZZLE ASSEMBLY [--json]
dual-jigsaw metrics PUZZLE ASSEMBLY_A ASSEMBLY_B [--alpha .8 --delta .7 --gamma .25] [--json]
dual-jigsaw certify PUZZLE ASSEMBLY_A ASSEMBLY_B [--backend cp-sat|indexed] [--selection-strategy mrv|row_major|max_constraints] [--timeout SECONDS --workers N] [--json]
```

`analyze` defaults to stopping after a third solution orbit: exhausting the search with two orbits certifies “exactly two,” while finding a third is enough to reject the candidate. Use `--all` for complete enumeration.

`certify` uses the optional OR-Tools CP-SAT backend. It validates the two supplied
assemblies, blocks their complete declared symmetry orbits, and asks directly
whether any additional assembly exists. An `infeasible` result certifies exactly
two solution orbits in the encoded combinatorial model.

Select `--backend indexed` for the dependency-free connector-indexed search. It
is particularly effective when synthesis has assigned many selective profiles;
its timeout status is `unknown`, never a proof.

For the monolithic 1,000-piece research candidate, the checkpointed parallel
certifier can generate exact MRV or all-corner partitions and run the indexed
backend with row-major traversal:

```console
PYTHONPATH=src python3 scripts/certify_monolithic_candidate.py \
  examples/monolithic_25x40_candidate_parameters.json \
  --depth 3 --timeout 5 --workers 4 --selection-strategy row_major \
  --output examples/monolithic_25x40_partition_report.json
```

Use `--resume` to retain any branches already proved infeasible in a matching
hash-checked checkpoint while rerunning unresolved branches.

## Featured 10x10 result

`examples/exact_two_nontrivial_rotatable_10x10.json` is a maximally selective
100-piece construction with 39 connector profiles. Its two intended assemblies
are the adjacent `_a.json` and `_b.json` files, and its search and certification
metadata are recorded in `_report.json`.

```console
dual-jigsaw certify \
  examples/exact_two_nontrivial_rotatable_10x10.json \
  examples/exact_two_nontrivial_rotatable_10x10_a.json \
  examples/exact_two_nontrivial_rotatable_10x10_b.json \
  --workers 8 --json
```

## Connector notation

- `flat` is a boundary edge.
- `name+` and `name-` are complementary connector polarities.
- Only equal names with opposite polarities mate.

Rotations in JSON are clockwise degrees chosen from `0`, `90`, `180`, and `270`. Flipping is not supported.

## Puzzle JSON

```json
{
  "rows": 2,
  "columns": 2,
  "allowed_rotations": [0, 90, 180, 270],
  "symmetries": ["identity"],
  "pieces": [
    {
      "id": "nw",
      "sides": {"N": "flat", "E": "top+", "S": "left+", "W": "flat"}
    }
  ]
}
```

There must be exactly `rows * columns` pieces, and every piece must declare `N`, `E`, `S`, and `W`.
The formal interchange definitions are in `schemas/puzzle.schema.json` and
`schemas/assembly.schema.json`; cross-field invariants such as the piece count and
symmetry-group closure are additionally enforced by the Python model.

Supported symmetry names are `identity`, `rotate_90`, `rotate_180`, and `rotate_270`. The selected transformations must form a group, preserve the rectangle, and preserve `allowed_rotations`. Consequently, the initial fixed-orientation model normally uses only `identity`; a freely rotatable square may use all four rotations.

Four-way individual rotation is the default when `allowed_rotations` is omitted. A
piece's `N/E/S/W` connectors are immutable local sides; the `rotation` stored in an
assembly placement maps those local sides into global board directions. Flat-edge
signatures therefore enforce the physical classes automatically:

- a two-flat corner piece may enter any corner in its unique fitting rotation;
- a one-flat boundary piece may enter any non-corner boundary cell with its flat
  side rotated outward; and
- a zero-flat interior piece may use any rotation, but only in an interior cell.

The model also checks that the input contains exactly four corner pieces,
`2*rows + 2*columns - 8` boundary pieces, and `(rows - 2)*(columns - 2)` interior
pieces.

Try the rotatable example:

```console
PYTHONPATH=src python3 -m dual_jigsaw analyze examples/rotatable_unique_2x2.json --all
```

It has four raw assemblies related by whole-puzzle rotation, which correctly form
one solution orbit.

## Assembly JSON

```json
{
  "rows": 2,
  "columns": 2,
  "cells": [
    [
      {"piece": "nw", "rotation": 0},
      {"piece": "ne", "rotation": 0}
    ],
    [
      {"piece": "sw", "rotation": 0},
      {"piece": "se", "rotation": 0}
    ]
  ]
}
```

## Current scope

This release covers the combinatorial pipeline through large-instance
certification: formal models, free individual rotation, maximal-profile
synthesis from prescribed assemblies, heuristic large-target generation, the
reference backtracker, and Z3, CP-SAT, and connector-indexed exact-analysis
backends. The indexed backend propagates exact complementary-profile demands
over a connected frontier and is the preferred diagnostic for highly selective
large instances.

The first 1,000-piece experiments are documented in `findings.md`. They establish
that candidate generation and metric evaluation scale easily, but they do not
yet establish an exact-two 1,000-piece construction. The strongest current
search stress test is one monolithic 25x40 coordinate-coupled system—not a
composition of smaller puzzles—and remains explicitly uncertified after bounded
partitioned search. Visualization showed that it preserves complete row and
column partitions, so it is not accepted as a final physical design.

The next phase is a scan-driven artwork pipeline: treat a stained natural wood
panel as the exact configuration-A image, then optimize a genuinely nonseparable
configuration B so the same fixed wood patches approximate a low-detail portrait
or landscape through tone, texture, and rotated grain direction. The detailed
optimization model and staged implementation milestones are recorded under
**Next steps: use natural wood grain as image A and optimize image B** in
`findings.md`. The project does not yet generate physical connector geometry or
model fabrication tolerances.
