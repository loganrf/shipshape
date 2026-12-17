"""The code that moved to marinekit (docs/marinekit.md): the old Shipshape names still work."""

import marinekit.assembly
import marinekit.cfd
import marinekit.compare
import marinekit.criteria
import marinekit.damage
import marinekit.hydrostatics
import marinekit.loading
import marinekit.stability

from shipshape import assembly, cfd, compare, criteria, damage, hydrostatics, lightship, loading, stability


def test_moved_modules_are_the_marinekit_modules():
    assert loading is marinekit.loading
    assert assembly is marinekit.assembly
    assert cfd is marinekit.cfd


def test_moved_names_are_the_marinekit_objects():
    assert hydrostatics.Hull is marinekit.hydrostatics.Hull
    assert hydrostatics._split_at is marinekit.hydrostatics._split_at
    assert stability.equilibrium is marinekit.stability.equilibrium
    assert stability.Floater is marinekit.stability.Floater
    assert criteria.Spline is marinekit.criteria.Spline
    assert damage.floodable_length is marinekit.damage.floodable_length
    assert compare.Baseline is marinekit.compare.Baseline


def test_lightship_prefix_is_the_one_that_marinekit_knows():
    # marinekit.assembly and marinekit.compare take the estimate items out by this prefix.
    assert lightship.PREFIX == marinekit.assembly.LIGHTSHIP_PREFIX
