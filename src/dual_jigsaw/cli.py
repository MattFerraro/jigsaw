"""Command-line interface for the exact analyzer and metric checker."""

from __future__ import annotations

import argparse
import json
import sys
from typing import Sequence

from .metrics import compare_assemblies
from .model import Assembly, ValidationError
from .serialization import assembly_to_dict, load_assembly, load_puzzle
from .solver import ExactAnalyzer


def _analysis_dict(result: object) -> dict[str, object]:
    from .solver import AnalysisResult

    assert isinstance(result, AnalysisResult)
    return {
        "classification": result.classification,
        "certifies_exactly_two": result.certifies_exactly_two,
        "solution_orbits_found": result.orbit_count,
        "search_complete": result.search_complete,
        "raw_solutions_visited": result.raw_solutions_visited,
        "search_nodes": result.search_nodes,
        "elapsed_seconds": result.elapsed_seconds,
        "solutions": [assembly_to_dict(solution) for solution in result.solutions],
    }


def _format_assembly(assembly: Assembly) -> str:
    width = max(len(placement.piece) for placement in assembly.cells)
    lines = []
    for row in range(assembly.rows):
        values = []
        for column in range(assembly.columns):
            placement = assembly.at(row, column)
            suffix = "" if placement.rotation == 0 else f"@{placement.rotation}"
            values.append(f"{placement.piece}{suffix}".ljust(width + 4))
        lines.append(" ".join(values).rstrip())
    return "\n".join(lines)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dual-jigsaw", description="Exact analyzer for dual-assembly jigsaw puzzles"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    analyze = subparsers.add_parser("analyze", help="enumerate solution orbits")
    analyze.add_argument("puzzle")
    limit = analyze.add_mutually_exclusive_group()
    limit.add_argument("--max-orbits", type=int, default=3)
    limit.add_argument("--all", action="store_true", help="enumerate all solution orbits")
    analyze.add_argument("--json", action="store_true", dest="as_json")

    validate = subparsers.add_parser("validate", help="validate one proposed assembly")
    validate.add_argument("puzzle")
    validate.add_argument("assembly")
    validate.add_argument("--json", action="store_true", dest="as_json")

    metrics = subparsers.add_parser("metrics", help="compare two valid assemblies")
    metrics.add_argument("puzzle")
    metrics.add_argument("assembly_a")
    metrics.add_argument("assembly_b")
    metrics.add_argument("--alpha", type=float, default=0.80)
    metrics.add_argument("--delta", type=float, default=0.70)
    metrics.add_argument("--gamma", type=float, default=0.25)
    metrics.add_argument("--json", action="store_true", dest="as_json")

    certify = subparsers.add_parser(
        "certify", help="exclude two intended solution orbits with an exact backend"
    )
    certify.add_argument("puzzle")
    certify.add_argument("assembly_a")
    certify.add_argument("assembly_b")
    certify.add_argument(
        "--backend", choices=("cp-sat", "indexed"), default="cp-sat"
    )
    certify.add_argument("--timeout", type=float, default=None)
    certify.add_argument("--workers", type=int, default=1)
    certify.add_argument("--seed", type=int, default=0)
    certify.add_argument(
        "--selection-strategy",
        choices=("mrv", "row_major", "max_constraints"),
        default="mrv",
        help="indexed-backend cell selection strategy",
    )
    certify.add_argument("--json", action="store_true", dest="as_json")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    try:
        puzzle = load_puzzle(args.puzzle)
        if args.command == "analyze":
            max_orbits = None if args.all else args.max_orbits
            result = ExactAnalyzer(puzzle).analyze(max_orbits=max_orbits)
            data = _analysis_dict(result)
            if args.as_json:
                print(json.dumps(data, indent=2, sort_keys=True))
            else:
                print(f"classification: {result.classification}")
                print(f"solution orbits found: {result.orbit_count}")
                print(f"search complete: {str(result.search_complete).lower()}")
                print(f"search nodes: {result.search_nodes}")
                print(f"elapsed seconds: {result.elapsed_seconds:.6f}")
                for number, solution in enumerate(result.solutions, 1):
                    print(f"\nsolution orbit {number} (canonical representative)")
                    print(_format_assembly(solution))
            return 0

        if args.command == "validate":
            assembly = load_assembly(args.assembly)
            errors = puzzle.validation_errors(assembly)
            data = {"valid": not errors, "errors": list(errors)}
            if args.as_json:
                print(json.dumps(data, indent=2, sort_keys=True))
            elif errors:
                print("invalid")
                for error in errors:
                    print(f"- {error}")
            else:
                print("valid")
            return 0 if not errors else 1

        if args.command == "certify":
            first = load_assembly(args.assembly_a)
            second = load_assembly(args.assembly_b)
            puzzle.validate_assembly(first)
            puzzle.validate_assembly(second)
            if puzzle.canonicalize(first) == puzzle.canonicalize(second):
                raise ValidationError("the two intended assemblies are symmetry-equivalent")
            if args.backend == "indexed":
                from .indexed_solver import IndexedExactAnalyzer

                result = IndexedExactAnalyzer(
                    puzzle,
                    timeout_seconds=args.timeout,
                    random_seed=args.seed,
                    selection_strategy=args.selection_strategy,
                ).find_additional_solution((first, second))
                statistics = {"search_nodes": result.search_nodes}
            else:
                from .cp_sat_solver import CpSatExactAnalyzer

                result = CpSatExactAnalyzer(
                    puzzle,
                    timeout_seconds=args.timeout,
                    workers=args.workers,
                    random_seed=args.seed,
                ).find_additional_solution((first, second))
                statistics = {
                    "branches": result.branches,
                    "conflicts": result.conflicts,
                }
            data = {
                "backend": args.backend,
                "status": result.status,
                "certifies_exactly_two": result.proves_no_additional_solution,
                "elapsed_seconds": result.elapsed_seconds,
                **statistics,
                "additional_solution": (
                    None
                    if result.additional_solution is None
                    else assembly_to_dict(result.additional_solution)
                ),
            }
            if args.as_json:
                print(json.dumps(data, indent=2, sort_keys=True))
            else:
                for key, value in data.items():
                    if key != "additional_solution":
                        print(f"{key}: {value}")
            if result.proves_no_additional_solution:
                return 0
            return 1 if result.additional_solution is not None else 2

        first = load_assembly(args.assembly_a)
        second = load_assembly(args.assembly_b)
        report = compare_assemblies(
            puzzle,
            first,
            second,
            alpha=args.alpha,
            delta=args.delta,
            gamma=args.gamma,
        )
        data = report.to_dict()
        if args.as_json:
            print(json.dumps(data, indent=2, sort_keys=True))
        else:
            for key, value in data.items():
                print(f"{key}: {value}")
        return 0 if report.passes else 2
    except (ValidationError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
