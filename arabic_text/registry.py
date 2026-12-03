"""Ordered register/unregister of every sub-module, with rollback and clean reload."""

import importlib
import logging
import sys
from types import ModuleType

log = logging.getLogger(__name__)

# dependency order: data definitions -> operators -> UI. Unregister runs in exact reverse.
_MODULE_NAMES = ("properties", "preferences", "operators", "handlers", "utils.keymaps", "ui")


class RegistryState:
    """Own registration state across entry-point reloads."""

    modules: list[ModuleType] = []
    active = False


def register_all() -> None:
    if RegistryState.active:
        return
    try:
        for name in _MODULE_NAMES:
            module = importlib.import_module(f".{name}", __package__)
            RegistryState.modules.append(module)  # include partial registration in rollback
            module.register()
        RegistryState.active = True
    except Exception:
        log.exception("registration failed, rolling back")
        unregister_all()
        raise


def unregister_all() -> None:
    RegistryState.active = False
    while RegistryState.modules:
        module = RegistryState.modules.pop()
        try:
            module.unregister()
        except Exception:
            log.exception("unregister failed: %s", module.__name__)
    _purge_submodules()


def _purge_submodules() -> None:
    # forces a fresh import of every sub-module on re-enable (no stale code after edits)
    prefix = f"{__package__}."
    for name in [m for m in sys.modules if m.startswith(prefix)]:
        del sys.modules[name]
    root = sys.modules.get(__package__)
    if root is not None:
        for name, value in tuple(vars(root).items()):
            if isinstance(value, ModuleType) and value.__name__.startswith(prefix):
                delattr(root, name)
