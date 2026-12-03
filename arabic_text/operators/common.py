"""Reporting shared by the operators."""

import bpy

from ..utils.fonts import FontOutcome


def report_outcome(operator: bpy.types.Operator, outcome: FontOutcome, quiet: bool) -> None:
    """Tell the user about font changes; `quiet` hides the routine 'font is fine' message."""
    if outcome.status == "ERROR":
        operator.report({"ERROR"}, outcome.message)
    elif outcome.status == "PARTIAL":
        operator.report({"WARNING"}, outcome.message)
    elif outcome.status == "FALLBACK" or outcome.changed or not quiet:
        operator.report({"INFO"}, outcome.message)
