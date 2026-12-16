"""Moved to marinekit (Shipshape 0.7.0): ``marinekit.units``. This name stays, as the same module."""

import sys

import marinekit.units as _module

sys.modules[__name__] = _module
