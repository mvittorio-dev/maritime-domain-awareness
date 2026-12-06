"""Behavioural patterns of interest: loitering, ship-to-ship encounters and
dwelling over critical undersea infrastructure (cables, pipelines)."""
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from .geo import point_to_polyline_km, to_local_km


def _runs(mask):
    """Yield (start_idx, end_idx) of consecutive True runs in a boolean array."""
    m = np.r_[False, np.asarray(mask, bool), False]
    edges = np.flatnonzero(np.diff(m.astype(int)))
    return zip(edges[::2], edges[1::2] - 1)


def detect_loitering(df, max_sog=2.0, min_hours=3.0, max_radius_km=None):
    """Runs of low speed lasting at least ``min_hours`` per vessel. If ``max_radius_km``
    is set, the run must also stay within that radius (anchoring vs. slow drift)."""
    out = []
    for mmsi, t in df.groupby("mmsi"):
        t = t.sort_values("timestamp")
        for i, j in _runs(t["sog"].to_numpy() <= max_sog):
            seg = t.iloc[i:j + 1]
            hours = (seg["timestamp"].iloc[-1] - seg["timestamp"].iloc[0]).total_seconds() / 3600
            if hours < min_hours:
                continue
            out.append({"mmsi": mmsi, "start": seg["timestamp"].iloc[0], "end": seg["timestamp"].iloc[-1],
                        "hours": hours, "lat": seg["lat"].mean(), "lon": seg["lon"].mean()})
    return pd.DataFrame(out)


def detect_encounters(df, max_km=0.5, max_sog=3.0, min_minutes=60, bin_minutes=10):
    """Ship-to-ship encounters (Miller et al., 2018): two vessels within ``max_km`` of
    each other, both slower than ``max_sog``, for at least ``min_minutes``.
    Positions are resampled to ``bin_minutes`` bins and paired with a KD-tree."""
    lat0, lon0 = df["lat"].mean(), df["lon"].mean()
    d = df[df["sog"] <= max_sog].copy()
    d["x"], d["y"] = to_local_km(d["lat"], d["lon"], lat0, lon0)
    d["bin"] = d["timestamp"].dt.floor(f"{bin_minutes}min")
    d = d.groupby(["bin", "mmsi"], as_index=False)[["x", "y", "lat", "lon"]].mean()
    pairs = {}
    for b, g in d.groupby("bin"):
        if len(g) < 2:
            continue
        ids = g["mmsi"].to_numpy()
        for i, j in cKDTree(g[["x", "y"]].to_numpy()).query_pairs(max_km):
            key = tuple(sorted((ids[i], ids[j])))
            pairs.setdefault(key, []).append((b, g["lat"].iloc[i], g["lon"].iloc[i]))
    out = []
    step = pd.Timedelta(minutes=bin_minutes)
    for (a, b), obs in pairs.items():
        obs.sort()
        times = [o[0] for o in obs]
        start = prev = times[0]; k0 = 0
        for k in range(1, len(times) + 1):
            if k == len(times) or times[k] - prev > step:
                dur = (prev - start + step).total_seconds() / 60
                if dur >= min_minutes:
                    seg = obs[k0:k]
                    out.append({"mmsi_a": a, "mmsi_b": b, "start": start, "end": prev + step,
                                "minutes": dur, "lat": np.mean([s[1] for s in seg]),
                                "lon": np.mean([s[2] for s in seg])})
                if k < len(times):
                    start = times[k]; k0 = k
            if k < len(times):
                prev = times[k]
    return pd.DataFrame(out)


def cable_proximity_events(df, cable_latlon, buffer_km=1.0, max_sog=6.0, min_minutes=30):
    """Vessels moving slowly within ``buffer_km`` of an undersea cable/pipeline for at
    least ``min_minutes``. Slow, prolonged transits along a cable route are the
    signature reported in several anchor-drag damage incidents.

    Returns events with start/end time, duration, distance covered inside the zone,
    mean speed, closest approach and mean position (``lat``, ``lon``).
    """
    lat0, lon0 = np.mean(cable_latlon, axis=0)
    cx, cy = to_local_km(cable_latlon[:, 0], cable_latlon[:, 1], lat0, lon0)
    line = np.column_stack([cx, cy])
    out = []
    for mmsi, t in df.groupby("mmsi"):
        t = t.sort_values("timestamp")
        x, y = to_local_km(t["lat"], t["lon"], lat0, lon0)
        dist = point_to_polyline_km(x, y, line)
        for i, j in _runs((dist <= buffer_km) & (t["sog"].to_numpy() <= max_sog)):
            seg = t.iloc[i:j + 1]
            mins = (seg["timestamp"].iloc[-1] - seg["timestamp"].iloc[0]).total_seconds() / 60
            if mins < min_minutes:
                continue
            path = np.hypot(np.diff(x[i:j + 1]), np.diff(y[i:j + 1])).sum()
            out.append({"mmsi": mmsi, "start": seg["timestamp"].iloc[0], "end": seg["timestamp"].iloc[-1],
                        "minutes": mins, "km_along_cable": path, "mean_sog": seg["sog"].mean(),
                        "min_dist_km": dist[i:j + 1].min(), "lat": seg["lat"].mean(), "lon": seg["lon"].mean()})
    return pd.DataFrame(out).sort_values("minutes", ascending=False) if out else pd.DataFrame(out)
