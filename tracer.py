"""
tracer.py — Lightweight trace collector.
Records every step, its inputs/outputs, and timing so the caller can
show exactly what happened without touching application logic.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any


@dataclass
class StepTrace:
    name: str
    status: str = "pending"          # pending | ok | error | skipped
    inputs: dict[str, Any] = field(default_factory=dict)
    outputs: dict[str, Any] = field(default_factory=dict)
    note: str = ""
    elapsed_s: float = 0.0
    _start: float = field(default_factory=time.time, repr=False)

    def finish(self, status: str = "ok", note: str = "") -> None:
        self.elapsed_s = round(time.time() - self._start, 2)
        self.status = status
        if note:
            self.note = note

    def to_dict(self) -> dict:
        return {
            "step": self.name,
            "status": self.status,
            "elapsed_s": self.elapsed_s,
            "inputs": self.inputs,
            "outputs": self.outputs,
            "note": self.note,
        }


class Tracer:
    """Accumulates StepTrace objects and can pretty-print a summary."""

    def __init__(self) -> None:
        self.steps: list[StepTrace] = []

    def start_step(self, name: str, **inputs) -> StepTrace:
        t = StepTrace(name=name, inputs=inputs)
        self.steps.append(t)
        return t

    def summary(self) -> list[dict]:
        return [s.to_dict() for s in self.steps]

    def pretty(self) -> str:
        lines = ["", "─" * 60, "  EXECUTION TRACE", "─" * 60]
        for i, s in enumerate(self.steps, 1):
            icon = {"ok": "✓", "error": "✗", "skipped": "⊘", "pending": "?"}.get(s.status, "?")
            lines.append(f"  {i}. [{icon}] {s.name}  ({s.elapsed_s}s)")
            if s.note:
                lines.append(f"        note : {s.note}")
            for k, v in s.outputs.items():
                # truncate long values for readability
                val = str(v)
                if len(val) > 120:
                    val = val[:117] + "..."
                lines.append(f"        {k:12s}: {val}")
        lines.append("─" * 60)
        return "\n".join(lines)
