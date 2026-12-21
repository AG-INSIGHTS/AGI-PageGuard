from pageguard.stats import cp_upper


def test_m1_limits():
    assert cp_upper(8, 3000) <= 0.005
    assert cp_upper(9, 3000) > 0.005
    assert cp_upper(9, 3200) <= 0.005
