from __future__ import annotations

from .base import ModeSpec


MODE = ModeSpec(
    id="standard",
    label="Standard",
    eta_hint="3-6分钟",
    abstract_limit=30,
    priority_limit=8,
    skip_tighten=False,
    skip_meta_overlap=False,
)

