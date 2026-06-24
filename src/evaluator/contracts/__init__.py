"""Pydantic contracts shared across every phase.

Nothing here performs I/O. The label enums in `labels.py` are the contract
(SPEC §6) — every label-producing call must produce one of these exact values.
"""
