from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ModeSpec:
    id: str
    label: str
    eta_hint: str
    abstract_limit: int
    priority_limit: int
    skip_tighten: bool = False
    skip_meta_overlap: bool = False

