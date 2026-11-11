"""Plugin entry point loaded by the Hermes host.

The host discovers ``__init__.py`` at the plugin root and calls ``register(ctx)``.
Registration logic lives in the ``simready`` subpackage; this module exposes a
``register`` that adds the plugin root to ``sys.path`` (host loaders do not always
do so) and delegates to the subpackage.
"""

from __future__ import annotations

__all__ = ["register"]


def register(ctx):
    import sys
    from pathlib import Path

    _HERE = Path(__file__).resolve().parent
    if str(_HERE) not in sys.path:
        sys.path.insert(0, str(_HERE))

    from simready import register as _register

    return _register(ctx)
