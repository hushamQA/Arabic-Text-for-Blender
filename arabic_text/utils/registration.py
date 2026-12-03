"""Class registration with rollback and best-effort reverse unregistration."""

import logging
from collections.abc import Iterable

import bpy

log = logging.getLogger(__name__)


def unregister_classes(classes: Iterable[type]) -> None:
    """Best-effort reverse unregister: one failure never leaves the rest registered."""
    for cls in reversed(tuple(classes)):
        if not cls.is_registered:
            continue
        try:
            bpy.utils.unregister_class(cls)
        except (RuntimeError, ValueError):
            log.exception("could not unregister %s", cls.__name__)


def register_classes(classes: Iterable[type]) -> None:
    """Register in order; roll back the classes already registered if one fails."""
    done: list[type] = []
    try:
        for cls in classes:
            if cls.is_registered:
                continue
            bpy.utils.register_class(cls)
            done.append(cls)
    except Exception:
        unregister_classes(done)
        raise
