"""shipshape: naval architecture on SolidCraft's exact B-rep.

The Python prototype (phases 1 and 2) of the SolidCraft marine architecture plugin: hull form
setup, upright hydrostatics, weights and tanks, equilibrium, GZ, KN and criteria, validated
against closed forms.
"""

from .cad import Cad, CadError
from .frame import AxisMap
from .hullform import PlaneSet, Principal, setup, update
from .hydrostatics import Hull, Row, bonjean, upright
from .loading import Condition, Item, Loading, Tank
from .stability import condition_stability, equilibrium, gz_curve, kn_table

__version__ = "0.2.0"

__all__ = ["AxisMap", "Cad", "CadError", "Condition", "Hull", "Item", "Loading", "PlaneSet", "Principal", "Row",
           "Tank", "bonjean", "condition_stability", "equilibrium", "gz_curve", "kn_table", "setup", "update", "upright"]
