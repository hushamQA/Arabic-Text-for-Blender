"""Operators (thin controllers): typing modal and one-shot actions."""

from ..utils.registration import register_classes, unregister_classes
from . import actions, typing

CLASSES = (*typing.CLASSES, *actions.CLASSES)


def register() -> None:
    register_classes(CLASSES)


def unregister() -> None:
    unregister_classes(CLASSES)
