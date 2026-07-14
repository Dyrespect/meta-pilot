from __future__ import annotations

from .base import ModeSpec


MODE = ModeSpec(
    id="deep",
    label="Deep",
    eta_hint="8-15分钟",
    abstract_limit=80,
    priority_limit=12,
    skip_tighten=False,
    skip_meta_overlap=False,
)

