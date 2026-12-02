"""Backward-compatible shim exporting Skill-Gap Analyzer."""

from ml_engine.preprocessing import FEATURE_NAMES, SKILL_FEATURE_NAMES
from ml_engine.recommenders.gap_analyzer import _format_vector, analyze_gaps

__all__ = ["FEATURE_NAMES", "SKILL_FEATURE_NAMES", "_format_vector", "analyze_gaps"]
