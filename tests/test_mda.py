from mda import (add_kinematics, cable_proximity_events, clean_ais, detect_encounters, detect_gaps,
                 detect_teleports, make_scenario, score_tracks, track_features)
from mda.synthetic import CABLE, CABLE_ROUTE, DARK, SPOOF, STS_A, STS_B

AIS = add_kinematics(clean_ais(make_scenario(n_normal=15, seed=2)))


def test_gap():
    g = detect_gaps(AIS)
    assert set(g.mmsi) == {DARK} and 4.5 < g.hours.iloc[0] < 5.5 and g.dark_distance_km.iloc[0] > 80


def test_teleport():
    assert set(detect_teleports(AIS).mmsi) == {SPOOF}


def test_encounter():
    e = detect_encounters(AIS)
    assert len(e) == 1 and {e.mmsi_a.iloc[0], e.mmsi_b.iloc[0]} == {STS_A, STS_B} and e.minutes.iloc[0] >= 60


def test_cable():
    c = cable_proximity_events(AIS, CABLE_ROUTE)
    assert c.mmsi.iloc[0] == CABLE and c.km_along_cable.iloc[0] > 50
    assert CABLE not in set(c.mmsi.iloc[1:])


def test_anomaly_ranking():
    top = score_tracks(track_features(AIS)).head(6).index
    assert len({DARK, SPOOF, CABLE, STS_A, STS_B} & set(top)) >= 4
