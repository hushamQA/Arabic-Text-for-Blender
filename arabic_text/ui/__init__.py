"""User interface: sidebar panels, header indicator, Add menu entry."""

from ..utils.registration import register_classes, unregister_classes
from . import menus, panels


def register() -> None:
    register_classes(panels.CLASSES)
    menus.register()


def unregister() -> None:
    menus.unregister()
    unregister_classes(panels.CLASSES)
