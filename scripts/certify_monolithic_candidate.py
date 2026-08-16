#!/usr/bin/env python3
"""Checkpointed partition certification for the monolithic 25x40 candidate."""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

from dual_jigsaw.indexed_solver import IndexedExactAnalyzer
from dual_jigsaw.large_search import (
    coordinate_permutation_assembly,
    identity_assembly,
)
from dual_jigsaw.model import Placement
from dual_jigsaw.synthesis import synthesize_maximal_profiles


def _candidate(parameter_path: str | Path):
    path = Path(parameter_path)
    with path.open(encoding="utf-8") as handle:
        parameters = json.load(handle)
    rows = parameters["rows"]
    columns = parameters["columns"]
    first = identity_assembly(rows, columns)
    second = coordinate_permutation_assembly(
        rows,
        columns,
        tuple(parameters["row_permutation"]),
        tuple(parameters["column_permutation"]),
        rotations_by_slot={
            int(slot): rotation
            for slot, rotation in parameters["rotations_by_slot"].items()
        },
    )
    synthesis = synthesize_maximal_profiles(first, second)
    return parameters, synthesis


def _placement_dict(placement: Placement) -> dict[str, object]:
    return {"piece": placement.piece, "rotation": placement.rotation}


def _fixed_from_dict(data: dict[str, dict[str, object]]) -> dict[int, Placement]:
    return {
        int(slot): Placement(str(value["piece"]), int(value["rotation"]))
        for slot, value in data.items()
    }


def _generate_partitions(analyzer: IndexedExactAnalyzer, depth: int):
    active = [dict()]
    pruned = []
    for _ in range(depth):
        children = []
        for fixed in active:
            slot, candidates = analyzer.partition_frontier(fixed)
            if not candidates:
                pruned.append(fixed)
                continue
            for placement in candidates:
                child = dict(fixed)
                child[slot] = placement
                children.append(child)
        active = children
    return active, pruned


def _generate_corner_partitions(analyzer: IndexedExactAnalyzer):
    puzzle = analyzer.puzzle
    slots = (
        0,
        puzzle.columns - 1,
        (puzzle.rows - 1) * puzzle.columns,
        puzzle.rows * puzzle.columns - 1,
    )
    corner_pieces = tuple(
        piece for piece in puzzle.pieces if piece.boundary_class == "corner"
    )
    partitions = []
    for ordering in itertools.permutations(corner_pieces):
        fixed = {}
        valid = True
        for slot, piece in zip(slots, ordering):
            row, column = divmod(slot, puzzle.columns)
            rotations = puzzle.possible_rotations(piece.id, row, column)
            if len(rotations) != 1:
                valid = False
                break
            fixed[slot] = Placement(piece.id, rotations[0])
        if valid:
            partitions.append(fixed)
    return partitions, []


_WORKER_PARAMETER_PATH = ""
_WORKER_TIMEOUT = 0.0
_WORKER_SELECTION_STRATEGY = "mrv"


def _initialize_worker(
    parameter_path: str, timeout_seconds: float, selection_strategy: str
) -> None:
    global _WORKER_PARAMETER_PATH, _WORKER_TIMEOUT, _WORKER_SELECTION_STRATEGY
    _WORKER_PARAMETER_PATH = parameter_path
    _WORKER_TIMEOUT = timeout_seconds
    _WORKER_SELECTION_STRATEGY = selection_strategy


def _run_branch(task: tuple[int, dict[str, dict[str, object]]]):
    branch_id, fixed_data = task
    _, synthesis = _candidate(_WORKER_PARAMETER_PATH)
    result = IndexedExactAnalyzer(
        synthesis.puzzle,
        timeout_seconds=_WORKER_TIMEOUT,
        random_seed=branch_id + 1,
        selection_strategy=_WORKER_SELECTION_STRATEGY,
    ).find_additional_solution(
        (synthesis.first, synthesis.second),
        fixed_placements=_fixed_from_dict(fixed_data),
    )
    record: dict[str, object] = {
        "id": branch_id,
        "fixed_placements": fixed_data,
        "status": result.status,
        "elapsed_seconds": result.elapsed_seconds,
        "search_nodes": result.search_nodes,
    }
    if result.additional_solution is not None:
        record["additional_solution"] = [
            [placement.piece, placement.rotation]
            for placement in result.additional_solution.cells
        ]
    return record


def _write_manifest(path: Path, manifest: dict[str, object]) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=2, sort_keys=True)
        handle.write("\n")
    temporary.replace(path)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("parameters")
    parser.add_argument("--depth", type=int, default=2)
    parser.add_argument(
        "--strategy", choices=("mrv", "corners"), default="mrv"
    )
    parser.add_argument("--timeout", type=float, default=10.0)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument(
        "--selection-strategy",
        choices=("mrv", "row_major", "max_constraints"),
        default="row_major",
    )
    parser.add_argument("--output", required=True)
    parser.add_argument(
        "--resume",
        action="store_true",
        help="retain completed branches from a matching checkpoint",
    )
    args = parser.parse_args()
    if args.depth <= 0 or args.timeout <= 0 or args.workers <= 0:
        parser.error("depth, timeout, and workers must be positive")

    parameter_path = Path(args.parameters).resolve()
    output_path = Path(args.output).resolve()
    parameters, synthesis = _candidate(parameter_path)
    analyzer = IndexedExactAnalyzer(synthesis.puzzle)
    if args.strategy == "corners":
        partitions, pruned = _generate_corner_partitions(analyzer)
    else:
        partitions, pruned = _generate_partitions(analyzer, args.depth)
    parameter_hash = hashlib.sha256(parameter_path.read_bytes()).hexdigest()
    records = [
        {
            "id": index,
            "fixed_placements": {
                str(slot): _placement_dict(placement)
                for slot, placement in sorted(fixed.items())
            },
            "status": "pending",
        }
        for index, fixed in enumerate(partitions)
    ]
    records.extend(
        {
            "id": len(records) + index,
            "fixed_placements": {
                str(slot): _placement_dict(placement)
                for slot, placement in sorted(fixed.items())
            },
            "status": "infeasible",
            "elapsed_seconds": 0.0,
            "search_nodes": 0,
            "reason": "partition frontier has an empty viable domain",
        }
        for index, fixed in enumerate(pruned)
    )
    if args.resume and output_path.exists():
        with output_path.open(encoding="utf-8") as handle:
            previous = json.load(handle)
        if previous.get("candidate_sha256") != parameter_hash:
            raise ValueError("checkpoint candidate hash does not match parameters")
        if previous.get("partition_depth") != args.depth:
            raise ValueError("checkpoint partition depth does not match")
        if previous.get("partition_strategy") != args.strategy:
            raise ValueError("checkpoint partition strategy does not match")
        if previous.get("selection_strategy") != args.selection_strategy:
            raise ValueError("checkpoint selection strategy does not match")
        previous_by_fixed = {
            json.dumps(branch["fixed_placements"], sort_keys=True): branch
            for branch in previous["branches"]
        }
        for record in records:
            key = json.dumps(record["fixed_placements"], sort_keys=True)
            prior = previous_by_fixed.get(key)
            if prior and prior["status"] in ("infeasible", "feasible"):
                record.clear()
                record.update(prior)
    initial_counts = {
        status: sum(record["status"] == status for record in records)
        for status in ("pending", "infeasible", "feasible", "unknown")
    }
    manifest: dict[str, object] = {
        "schema_version": 1,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "candidate": str(parameter_path),
        "candidate_sha256": parameter_hash,
        "rows": parameters["rows"],
        "columns": parameters["columns"],
        "partition_depth": args.depth,
        "partition_strategy": args.strategy,
        "timeout_seconds_per_branch": args.timeout,
        "worker_count": args.workers,
        "selection_strategy": args.selection_strategy,
        "branches": records,
        "summary": {
            "total": len(records),
            **initial_counts,
            "certifies_exactly_two": initial_counts["infeasible"] == len(records),
        },
    }
    _write_manifest(output_path, manifest)

    tasks = [
        (record["id"], record["fixed_placements"])
        for record in records
        if record["status"] in ("pending", "unknown")
    ]
    by_id = {record["id"]: record for record in records}
    with ProcessPoolExecutor(
        max_workers=args.workers,
        initializer=_initialize_worker,
        initargs=(str(parameter_path), args.timeout, args.selection_strategy),
    ) as executor:
        futures = {executor.submit(_run_branch, task): task[0] for task in tasks}
        for future in as_completed(futures):
            result = future.result()
            by_id[result["id"]].clear()
            by_id[result["id"]].update(result)
            counts = {
                status: sum(record["status"] == status for record in records)
                for status in ("pending", "infeasible", "feasible", "unknown")
            }
            manifest["summary"] = {
                "total": len(records),
                **counts,
                "certifies_exactly_two": counts["infeasible"] == len(records),
            }
            _write_manifest(output_path, manifest)
            print(
                f"branch {result['id']}: {result['status']} "
                f"({result['search_nodes']} nodes, "
                f"{result['elapsed_seconds']:.3f}s)",
                flush=True,
            )

    return 0 if manifest["summary"]["certifies_exactly_two"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
