"""Damage classes shared by the model, the database, the API and the planner.

The segmentation model is trained on BRIGHT, whose label masks use:

    0  background (not a building)
    1  intact building
    2  damaged building
    3  destroyed building

Older code in this repo called these "no damage / minor / major / destroyed"
or "none / minor / moderate / severe / extreme". Those names were wrong
(class 1 is an undamaged building, and class 0 is not a building at all), so
everything now goes through this module.
"""

from enum import IntEnum
from typing import Dict, Optional


class DamageClass(IntEnum):
    BACKGROUND = 0
    INTACT = 1
    DAMAGED = 2
    DESTROYED = 3

    @property
    def label(self) -> str:
        return self.name.lower()


BUILDING_CLASSES = (DamageClass.INTACT, DamageClass.DAMAGED, DamageClass.DESTROYED)

# A zone counts as "damaged" or "destroyed" overall when at least this share
# of its building pixels is in that class. 10% is a starting guess, not a
# tuned value; it stops a handful of stray pixels from labelling a whole zone.
MIN_SHARE_FOR_LEVEL_PCT = 10.0


def damage_label(value) -> str:
    """Label for a class number, or "unknown" for anything else."""
    try:
        return DamageClass(int(value)).label
    except (TypeError, ValueError):
        return "unknown"


def building_shares(
    pct_intact: Optional[float],
    pct_damaged: Optional[float],
    pct_destroyed: Optional[float],
) -> Optional[Dict[str, float]]:
    """Turn shares of all pixels into shares of building pixels (0-100).

    Returns None when there are no building pixels, because a breakdown of
    zero buildings means nothing.
    """
    intact = pct_intact or 0.0
    damaged = pct_damaged or 0.0
    destroyed = pct_destroyed or 0.0
    total = intact + damaged + destroyed
    if total <= 0:
        return None
    return {
        "intact": intact / total * 100,
        "damaged": damaged / total * 100,
        "destroyed": destroyed / total * 100,
    }


def overall_level(
    pct_intact: Optional[float],
    pct_damaged: Optional[float],
    pct_destroyed: Optional[float],
) -> DamageClass:
    """One damage class for a whole assessment.

    The most severe class that covers at least MIN_SHARE_FOR_LEVEL_PCT of the
    building pixels; INTACT if neither damaged nor destroyed reaches it;
    BACKGROUND if there are no building pixels at all.
    """
    shares = building_shares(pct_intact, pct_damaged, pct_destroyed)
    if shares is None:
        return DamageClass.BACKGROUND
    if shares["destroyed"] >= MIN_SHARE_FOR_LEVEL_PCT:
        return DamageClass.DESTROYED
    if shares["damaged"] >= MIN_SHARE_FOR_LEVEL_PCT:
        return DamageClass.DAMAGED
    return DamageClass.INTACT
