"""shipshape: naval architecture on SolidCraft's exact B-rep.

The Python prototype (phase 1) of the SolidCraft marine architecture plugin: hull form setup
and upright hydrostatics, validated against closed forms.
"""

from .cad import Cad, CadError
from .frame import AxisMap
from .hullform import PlaneSet, Principal, setup, update
from .hydrostatics import Hull, Row, bonjean, upright

__version__ = "0.1.0"

__all__ = ["AxisMap", "Cad", "CadError", "Hull", "PlaneSet", "Principal", "Row", "bonjean", "setup", "update", "upright"]
