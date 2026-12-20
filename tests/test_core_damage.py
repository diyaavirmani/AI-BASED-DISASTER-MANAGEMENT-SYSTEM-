from src.core.damage import (
    MIN_SHARE_FOR_LEVEL_PCT,
    DamageClass,
    building_shares,
    damage_label,
    overall_level,
)


def test_classes_match_bright_labels():
    assert [(c.value, c.label) for c in DamageClass] == [
        (0, "background"), (1, "intact"), (2, "damaged"), (3, "destroyed"),
    ]


def test_damage_label_handles_bad_values():
    assert damage_label(3) == "destroyed"
    assert damage_label("2") == "damaged"
    assert damage_label(7) == "unknown"
    assert damage_label(None) == "unknown"


def test_building_shares_ignore_background():
    shares = building_shares(30.0, 15.0, 5.0)  # the other 50% is background
    assert shares == {"intact": 60.0, "damaged": 30.0, "destroyed": 10.0}


def test_building_shares_none_without_buildings():
    assert building_shares(0.0, 0.0, 0.0) is None
    assert building_shares(None, None, None) is None


def test_overall_level_picks_most_severe_class_above_threshold():
    assert overall_level(80.0, 10.0, 10.0) == DamageClass.DESTROYED
    assert overall_level(85.0, 15.0, 0.0) == DamageClass.DAMAGED
    # A few stray destroyed pixels do not label the whole zone
    small = MIN_SHARE_FOR_LEVEL_PCT / 2
    assert overall_level(100.0 - small, 0.0, small) == DamageClass.INTACT
    assert overall_level(0.0, 0.0, 0.0) == DamageClass.BACKGROUND
