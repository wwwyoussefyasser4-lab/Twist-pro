# -*- coding: utf-8 -*-
"""Conservative Android emulator detection based on strong system markers."""
import os
from pathlib import Path

_EMULATOR_MARKERS = (
    "ro.kernel.qemu=1",
    "ro.boot.qemu=1",
    "ro.hardware=ranchu",
    "ro.hardware=goldfish",
    "sdk_gphone",
    "emulator64",
    "goldfish",
    "ranchu",
    "vbox86",
    "genymotion",
)

_FACT_FILES = (
    "/system/build.prop",
    "/vendor/build.prop",
    "/product/build.prop",
    "/odm/build.prop",
    "/proc/cpuinfo",
    "/proc/tty/drivers",
)
_MARKER_DEVICES = (
    "/dev/qemu_pipe",
    "/dev/goldfish_pipe",
    "/dev/socket/qemud",
    "/dev/socket/baseband_genyd",
)


def emulator_markers_present(facts):
    """Return true only for strong emulator-specific identifiers."""
    text = "\n".join(str(item) for item in facts if item).lower()
    return any(marker in text for marker in _EMULATOR_MARKERS)


def is_android_emulator():
    """Inspect readable Android build/system markers; do not infer from CPU ABI alone."""
    override = os.environ.get("TWIST_FORCE_EMULATOR", "").strip().lower()
    if override in {"1", "true", "yes"}:
        return True

    facts = []
    for name in _FACT_FILES:
        try:
            facts.append(Path(name).read_text(encoding="utf-8", errors="ignore")[:256_000])
        except (OSError, PermissionError):
            pass
    if emulator_markers_present(facts):
        return True

    return any(os.path.exists(name) for name in _MARKER_DEVICES)
