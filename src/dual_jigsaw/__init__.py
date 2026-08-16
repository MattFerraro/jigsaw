"""Exact combinatorial tools for dual-assembly jigsaw research."""

from .metrics import NontrivialityReport, compare_assemblies
from .cp_sat_solver import (
    AdditionalSolutionResult,
    CpSatAnalysisResult,
    CpSatExactAnalyzer,
)
from .model import (
    Assembly,
    Connector,
    Direction,
    Piece,
    Placement,
    Puzzle,
    ROTATIONS,
    ValidationError,
)
from .solver import AnalysisResult, ExactAnalyzer
from .synthesis import MaximalProfileSynthesis, synthesize_maximal_profiles

__all__ = [
    "AnalysisResult",
    "AdditionalSolutionResult",
    "Assembly",
    "Connector",
    "CpSatAnalysisResult",
    "CpSatExactAnalyzer",
    "Direction",
    "ExactAnalyzer",
    "NontrivialityReport",
    "MaximalProfileSynthesis",
    "Piece",
    "Placement",
    "Puzzle",
    "ROTATIONS",
    "ValidationError",
    "compare_assemblies",
    "synthesize_maximal_profiles",
]

__version__ = "0.3.0"
