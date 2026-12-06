"""Synthetic AIS scenario in the Gulf of Finland with injected behaviours of interest.

Everything here is made up: vessels, MMSIs, times and the cable route. The geography
is real enough to make maps readable. Routes run in water against the Natural Earth
1:10m coastline: an east-west traffic corridor down the middle of the gulf (eastbound
south of the centre line, westbound north of it), Helsinki-Tallinn ferries,
Vuosaari-Muuga ro-ro traffic, Kotka and Hanko departures. The cable is a straight-ish
line between the Tallinn and Espoo coasts and does not follow any real cable.

Ground truth MMSIs:
  DARK      = 230000001  eastbound, AIS off for 5 h mid-transit
  STS_A/B   = 230000002/3 ship-to-ship rendezvous (~2.7 h) south of Hanko
  CABLE     = 230000004  leaves Helsinki, then moves at 3 kn along the cable for ~12 h
  SPOOF     = 230000005  westbound; four positions jump ~65 km north, onto land
"""
import numpy as np
import pandas as pd

from .basemap import PORTS

LAT0, LON0 = 59.8, 24.8
DARK, STS_A, STS_B, CABLE, SPOOF = 230000001, 230000002, 230000003, 230000004, 230000005
INJECTED = {DARK: "injected: AIS gap", STS_A: "injected: ship-to-ship", STS_B: "injected: ship-to-ship",
            CABLE: "injected: slow transit over cable", SPOOF: "injected: position jumps"}

#: Synthetic cable (lat, lon), Tallinn coast -> Espoo coast. Not a real cable route.
CABLE_ROUTE = np.array([[59.465, 24.60], [59.70, 24.66], [59.95, 24.72], [60.165, 24.77]])

#: Centre line of the east-west corridor, west -> east (lat, lon).
CORRIDOR = np.array([[59.50, 22.50], [59.66, 23.40], [59.76, 24.30], [59.80, 25.00],
                     [59.86, 25.80], [59.86, 26.50], [59.72, 27.50]])
LANE_OFFSET_DEG = 0.02   # ~2.2 km either side of the centre line


ROUTES = {  # (lat, lon) waypoints, one direction; normal vessels may run them in reverse
    "ferry Helsinki-Tallinn": [PORTS["Helsinki"], (60.05, 24.93), (59.70, 24.80), (59.56, 24.70),
                               (59.49, 24.74), PORTS["Tallinn"]],
    "ro-ro Vuosaari-Muuga": [PORTS["Vuosaari"], (60.08, 25.22), (59.60, 25.02), PORTS["Muuga"]],
    "Kotka departure": [PORTS["Kotka"], (60.25, 26.85), (59.90, 26.40), *map(tuple, CORRIDOR[3::-1] + [LANE_OFFSET_DEG, 0])],
    "Hanko departure": [PORTS["Hanko"], (59.75, 23.03), (59.66, 23.00), (59.38, 22.50)],
}


def eastbound():
    return [tuple(p) for p in CORRIDOR - [LANE_OFFSET_DEG, 0]]


def westbound():
    return [tuple(p) for p in (CORRIDOR + [LANE_OFFSET_DEG, 0])[::-1]]


def _xy_to_latlon(x, y):
    return LAT0 + y / 110.574, LON0 + x / (111.320 * np.cos(np.radians(LAT0)))


def _latlon_to_xy(lat, lon):
    return (np.asarray(lon) - LON0) * 111.320 * np.cos(np.radians(LAT0)), (np.asarray(lat) - LAT0) * 110.574


def _xy(waypoints_latlon):
    lat, lon = np.asarray(waypoints_latlon, float).T
    return list(zip(*_latlon_to_xy(lat, lon)))


def _length_km(wp_xy):
    p = np.asarray(wp_xy)
    return np.hypot(*np.diff(p, axis=0).T).sum()


def _track(mmsi, waypoints_xy, speeds_kn, t0, interval_min, rng, drop=(), role=""):
    """Move along waypoints at per-leg speeds; returns AIS rows."""
    rows, t = [], pd.Timestamp(t0)
    for (a, b), v in zip(zip(waypoints_xy[:-1], waypoints_xy[1:]), speeds_kn):
        a, b = np.asarray(a, float), np.asarray(b, float)
        L = np.hypot(*(b - a)); hours = L / (max(v, 0.01) * 1.852)
        n = max(int(hours * 60 / interval_min), 1)
        cog = (np.degrees(np.arctan2(b[0] - a[0], b[1] - a[1]))) % 360
        for k in range(n):
            p = a + (b - a) * k / n + rng.normal(0, 0.02, 2)
            lat, lon = _xy_to_latlon(*p)
            if not any(s <= t < e for s, e in drop):
                rows.append((mmsi, t, lat, lon, max(v + rng.normal(0, 0.3), 0),
                             (cog + rng.normal(0, 3)) % 360, role))
            t += pd.Timedelta(minutes=interval_min)
    return rows


def make_scenario(n_normal=40, seed=0, t0="2025-01-10 00:00", interval_min=3):
    """Synthetic AIS messages (mmsi, timestamp, lat, lon, sog, cog, role) for about one day."""
    rng = np.random.default_rng(seed)
    T0 = pd.Timestamp(t0)
    rows = []
    for i in range(n_normal):
        kind = i % 10
        start = T0 + pd.Timedelta(minutes=int(rng.integers(0, 720)))
        if kind <= 3:
            role, wp, v = "through traffic", eastbound() if rng.random() < 0.5 else westbound(), rng.uniform(10, 15)
        elif kind <= 6:
            role, v = "ferry Helsinki-Tallinn", rng.uniform(20, 26)
            wp = ROUTES[role][::-1] if rng.random() < 0.5 else ROUTES[role]
        else:
            role = ["ro-ro Vuosaari-Muuga", "Kotka departure", "Hanko departure"][kind - 7]
            wp, v = ROUTES[role], rng.uniform(12, 17)
            if role == "ro-ro Vuosaari-Muuga" and rng.random() < 0.5:
                wp = wp[::-1]
        wp = [wp[0]] + [(la + rng.normal(0, 0.004), lo + rng.normal(0, 0.008)) for la, lo in wp[1:-1]] + [wp[-1]]
        wxy = _xy(wp)
        rows += _track(230100000 + i, wxy, [v] * (len(wxy) - 1), start, interval_min, rng, role=role)

    # going dark: eastbound at 12 kn, AIS off from hour 4 to hour 9
    wxy = _xy(eastbound())
    rows += _track(DARK, wxy, [12] * (len(wxy) - 1), T0, interval_min, rng, role=INJECTED[DARK],
                   drop=[(T0 + pd.Timedelta(hours=4), T0 + pd.Timedelta(hours=9))])

    # ship-to-ship rendezvous south of Hanko: both arrive at T0 + 6 h and drift ~0.3 km for ~2.7 h
    meet_t = T0 + pd.Timedelta(hours=6)
    m = np.array(_latlon_to_xy(59.48, 23.10))
    a_in = _xy([(59.22, 22.50)])
    a_out = _xy(eastbound()[1:4])
    wa = [a_in[0], tuple(m), tuple(m + (0.3, 0)), *a_out]
    b_in = _xy(westbound()[3:6])
    wb = [*b_in, tuple(m + (0, 0.2)), tuple(m + (0.3, 0.2)), _xy([(59.30, 22.50)])[0]]
    ta = (meet_t - pd.Timedelta(hours=_length_km(wa[:2]) / (11 * 1.852))).round("min")
    tb = (meet_t - pd.Timedelta(hours=_length_km(wb[:4]) / (13 * 1.852))).round("min")
    rows += _track(STS_A, wa, [11, 0.06] + [11] * (len(wa) - 3), ta, interval_min, rng, role=INJECTED[STS_A])
    rows += _track(STS_B, wb, [13, 13, 13, 0.06, 11], tb, interval_min, rng, role=INJECTED[STS_B])

    # slow transit along the cable (0.3 km east of it), Espoo side -> Tallinn side, at 3 kn
    cx, cy = _latlon_to_xy(CABLE_ROUTE[:, 0], CABLE_ROUTE[:, 1])
    cab = np.column_stack([cx + 0.3, cy])[::-1]
    on = cab[0] + (cab[1] - cab[0]) * 0.2           # join ~4 km off the Finnish coast
    off = cab[-1] + (cab[-2] - cab[-1]) * 0.15      # leave ~4 km off the Estonian coast
    wp = [*_xy([PORTS["Helsinki"], (60.08, 24.84)]), tuple(on), *map(tuple, cab[1:-1]), tuple(off),
          *_xy([(59.62, 24.20), (59.68, 23.42), (59.52, 22.50)])]
    rows += _track(CABLE, wp, [12, 12, 3, 3, 3, 12, 12, 12], T0 + pd.Timedelta(hours=2), interval_min, rng,
                   role=INJECTED[CABLE])

    # spoofing / MMSI sharing: westbound, four consecutive fixes ~65 km to the north (on land)
    wxy = _xy(westbound())
    sp = _track(SPOOF, wxy, [14] * (len(wxy) - 1), T0, interval_min, rng, role=INJECTED[SPOOF])
    for k in range(60, 64):
        mm, t, lat, lon, s, c, r = sp[k]; sp[k] = (mm, t, lat + 0.6, lon, s, c, r)
    rows += sp
    df = pd.DataFrame(rows, columns=["mmsi", "timestamp", "lat", "lon", "sog", "cog", "role"])
    return df.sort_values(["mmsi", "timestamp"]).reset_index(drop=True)
