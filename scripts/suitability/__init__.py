"""Researcher-coded suitability instrument, S_j.

Scores ATUS Tier 2 activities for technical suitability for large language
models, following Eloundou et al. (2023), with continuous rather than binary
scoring. S_j feeds the opportunity term O_ij = B_ij * S_j.

This measures POTENTIAL, not realized usage. See coding/rubric.md §0.
"""

__all__ = ["config", "roster", "prompts", "schema", "runner", "aggregate"]
