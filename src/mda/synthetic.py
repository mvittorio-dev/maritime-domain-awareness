"""Synthetic Gulf-of-Finland-style AIS scenario with injected behaviours of interest.

Ground truth MMSIs:
  DARK      = 230000001  goes dark for ~5 h mid-transit
  STS_A/B   = 230000002/3 ship-to-ship rendezvous (~3 h)
  CABLE     = 230000004  slow transit along an undersea cable route
  SPOOF     = 230000005  position jump (implied speed > 100 kn)
"""
import numpy as np
import pandas as pd

LAT0, LON0 = 59.8, 24.8
DARK, STS_A, STS_B, CABLE, SPOOF = 230000001, 230000002, 230000003, 230000004, 230000005
CABLE_ROUTE = np.array([[59.45, 24.55], [59.70, 24.70], [59.95, 24.85], [60.15, 25.00]])


def _xy_to_latlon(x, y):
    return LAT0 + y / 110.574, LON0 + x / (111.320 * np.cos(np.radians(LAT0)))


def _latlon_to_xy(lat, lon):
    return (lon - LON0) * 111.320 * np.cos(np.radians(LAT0)), (lat - LAT0) * 110.574


def _track(mmsi, waypoints_xy, speeds_kn, t0, interval_min, rng, drop=()):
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
                rows.append((mmsi, t, lat, lon, max(v + rng.normal(0, 0.3), 0), (cog + rng.normal(0, 3)) % 360))
            t += pd.Timedelta(minutes=interval_min)
    return rows


def make_scenario(n_normal=40, seed=0, t0="2025-01-10 00:00", interval_min=3):
    rng = np.random.default_rng(seed)
    T0 = pd.Timestamp(t0)
    rows = []
    for i in range(n_normal):  # east-west traffic separation scheme + north-south ferries
        start = T0 + pd.Timedelta(minutes=int(rng.integers(0, 600)))
        if i % 4 == 0:
            x = rng.normal(0, 8); wp = [(x, -40), (x + rng.normal(0, 3), 40)]
        else:
            y = rng.choice([-5, 5]) + rng.normal(0, 1.5); d = 1 if y < 0 else -1
            wp = [(-120 * d, y), (0, y + rng.normal(0, 1)), (120 * d, y)]
        v = rng.uniform(9, 18)
        rows += _track(230100000 + i, wp, [v] * (len(wp) - 1), start, interval_min, rng)
    # going dark
    rows += _track(DARK, [(-120, -6), (120, -6)], [12, 12], T0, interval_min, rng,
                   drop=[(T0 + pd.Timedelta(hours=4), T0 + pd.Timedelta(hours=9))])
    # ship-to-ship rendezvous ~25 km south of the lanes
    meet = np.array([30.0, -25.0])
    # both vessels drift ~0.3 km side by side for ~3 h (0.06 kn) before departing
    rows += _track(STS_A, [(-60, -40), meet, meet + (0.3, 0), (90, -45)], [11, 0.06, 11],
                   T0 + pd.Timedelta(hours=1), interval_min, rng)
    rows += _track(STS_B, [(80, 10), meet + (0, 0.2), meet + (0.3, 0.2), (100, 30)], [10, 0.06, 10],
                   T0 + pd.Timedelta(hours=1, minutes=40), interval_min, rng)
    # slow transit following the cable (0.3 km offset) — anchor-drag signature
    cx, cy = _latlon_to_xy(CABLE_ROUTE[:, 0], CABLE_ROUTE[:, 1])
    cab = np.column_stack([cx + 0.3, cy])
    wp = [(-100, -30), tuple(cab[0]), *map(tuple, cab[1:]), (60, 60)]
    rows += _track(CABLE, wp, [12, 3, 3, 3, 12], T0, interval_min, rng)
    # spoofing / MMSI sharing: a burst of positions 80 km away
    sp = _track(SPOOF, [(-100, 5), (100, 5)], [14, 14], T0, interval_min, rng)
    for k in range(60, 64):
        m, t, lat, lon, s, c = sp[k]; sp[k] = (m, t, lat + 0.7, lon, s, c)
    rows += sp
    df = pd.DataFrame(rows, columns=["mmsi", "timestamp", "lat", "lon", "sog", "cog"])
    return df.sort_values(["mmsi", "timestamp"]).reset_index(drop=True)
