from __future__ import annotations

from .base import ModeSpec
from .deep import MODE as DEEP_MODE
from .lite import MODE as LITE_MODE
from .standard import MODE as STANDARD_MODE


MODE_REGISTRY = {
    LITE_MODE.id: LITE_MODE,
    STANDARD_MODE.id: STANDARD_MODE,
    DEEP_MODE.id: DEEP_MODE,
}


def get_mode_spec(mode: str) -> ModeSpec:
    key = (mode or "").strip().lower()
    return MODE_REGISTRY.get(key, STANDARD_MODE)

