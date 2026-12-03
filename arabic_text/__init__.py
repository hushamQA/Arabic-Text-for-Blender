# SPDX-License-Identifier: GPL-3.0-or-later
"""Arabic Text: connected right-to-left Arabic, Persian and Urdu text objects in Blender.

Entry point: wiring only. Every module is registered in dependency order by `registry`.
"""

import importlib


def register() -> None:
    importlib.import_module(".registry", __package__).register_all()


def unregister() -> None:
    importlib.import_module(".registry", __package__).unregister_all()
