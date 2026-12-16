from datetime import date

from app.services.points import apply_daily_cap, bag_points, next_streak, streak_bonus


def test_bag_points_multipliers(cfg):
    assert bag_points(1, "pickup", False, cfg) == 15
    assert bag_points(1, "micropoint", False, cfg) == 12
    assert bag_points(10, "pickup", True, cfg) == 180  # 100 * 1.5 * 1.2
    assert bag_points(0, "pickup", True, cfg) == 0


def test_daily_cap(cfg):
    assert apply_daily_cap(100, 0, cfg) == 100
    assert apply_daily_cap(100, 250, cfg) == 50
    assert apply_daily_cap(100, 300, cfg) == 0
    assert apply_daily_cap(100, 999, cfg) == 0


def test_streak():
    today = date(2026, 12, 15)
    assert next_streak(None, 0, today) == 1
    assert next_streak(date(2026, 12, 14), 6, today) == 7
    assert next_streak(date(2026, 12, 15), 7, today) == 7
    assert next_streak(date(2026, 12, 10), 6, today) == 1


def test_streak_bonus(cfg):
    assert streak_bonus(6, 7, cfg) == 50
    assert streak_bonus(7, 7, cfg) == 0
    assert streak_bonus(13, 14, cfg) == 50
    assert streak_bonus(2, 3, cfg) == 0
