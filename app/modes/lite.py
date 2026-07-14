from __future__ import annotations

from .base import ModeSpec


MODE = ModeSpec(
    id="lite",
    label="Lite",
    eta_hint="1-2分钟",
    abstract_limit=0,
    priority_limit=6,
    skip_tighten=True,
    skip_meta_overlap=True,
)

