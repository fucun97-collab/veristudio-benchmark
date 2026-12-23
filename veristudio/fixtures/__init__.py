"""Clean-room deterministic fixture builders."""
from .synthetic_kra import LayerSpec, write_cleanroom_kra, build_compliant_demo_kra, build_flattened_cheat_kra

__all__ = [
    "LayerSpec",
    "write_cleanroom_kra",
    "build_compliant_demo_kra",
    "build_flattened_cheat_kra",
]
