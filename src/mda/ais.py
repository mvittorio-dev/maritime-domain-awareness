"""AIS cleaning and kinematic checks.

Expected columns (MarineCadastre / Danish Maritime Authority style, rename as needed):
``mmsi, timestamp, lat, lon, sog`` (knots) and optionally ``cog``, ``heading``.
"""
import numpy as np
import pandas as pd

from .geo import KM_PER_NM, haversine_km


def clean_ais(df):
    """Drop invalid MMSIs, impossible coordinates and exact duplicates; sort by vessel/time."""
    d = df.copy()
    d["timestamp"] = pd.to_datetime(d["timestamp"])
    d = d[d["lat"].between(-90, 90) & d["lon"].between(-180, 180)]
    d = d[~((d["lat"] == 0) & (d["lon"] == 0))]
    d = d[d["mmsi"].astype(str).str.len() == 9]
    return d.drop_duplicates(["mmsi", "timestamp"]).sort_values(["mmsi", "timestamp"]).reset_index(drop=True)


def add_kinematics(df):
    """Per-message time gap (min), distance (km) and implied speed (knots) from previous fix."""
    d = df.copy()
    g = d.groupby("mmsi")
    d["dt_min"] = g["timestamp"].diff().dt.total_seconds() / 60
    d["dist_km"] = haversine_km(g["lat"].shift(), g["lon"].shift(), d["lat"], d["lon"])
    d["implied_kn"] = d["dist_km"] / KM_PER_NM / (d["dt_min"] / 60)
    return d


def detect_gaps(df, min_gap_hours=2.0, min_sog_before=1.0):
    """'Going dark' candidates: transmission gaps longer than ``min_gap_hours`` while
    the vessel was underway. Reports where it vanished/reappeared and the distance
    covered while dark (large distance = deliberate transit while dark).

    Note: gaps also occur from poor terrestrial/satellite coverage. Compare against
    the gap rate of *other* vessels in the same area before drawing conclusions.
    """
    d = add_kinematics(df) if "dt_min" not in df else df
    prev_sog = d.groupby("mmsi")["sog"].shift()
    m = (d["dt_min"] >= 60 * min_gap_hours) & (prev_sog >= min_sog_before)
    g = d.groupby("mmsi")
    ev = pd.DataFrame({
        "mmsi": d["mmsi"], "start": g["timestamp"].shift(), "end": d["timestamp"],
        "lat_off": g["lat"].shift(), "lon_off": g["lon"].shift(),
        "lat_on": d["lat"], "lon_on": d["lon"],
        "hours": d["dt_min"] / 60, "dark_distance_km": d["dist_km"],
    })[m]
    return ev.reset_index(drop=True)


def detect_teleports(df, max_kn=50.0, min_km=0.0):
    """Physically impossible jumps (implied speed > ``max_kn``): GNSS spoofing/jamming,
    MMSI sharing between vessels, or manipulated positions.

    ``min_km`` ignores jumps shorter than that distance. Real feeds merged from several
    receivers often hold fixes one or two seconds apart that differ by tens of metres;
    those imply high speeds but are timing and rounding noise, not spoofing. A value of
    0.5-1 km removes them.
    """
    d = add_kinematics(df) if "implied_kn" not in df else df
    return d[(d["implied_kn"] > max_kn) & (d["dt_min"] > 0) & (d["dist_km"] >= min_km)][
        ["mmsi", "timestamp", "lat", "lon", "implied_kn", "dist_km"]].reset_index(drop=True)
