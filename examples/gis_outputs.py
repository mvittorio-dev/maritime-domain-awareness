"""Write AIS tracks and detected events as GIS layers and draw a map.

    python examples/gis_outputs.py            # files in docs/sample_outputs, map in docs/figures
    python examples/gis_outputs.py --quick    # small run into a temp folder

Outputs (synthetic traffic in the Gulf of Finland, EPSG:4326):
  mda_events.gpkg  layers: tracks (one line per vessel, with anomaly score and rank),
                   ais_gaps (where AIS went off and came back), encounters (ship-to-ship
                   meetings), loitering, teleports (impossible jumps), cable (the route)
"""
import argparse
import pathlib
import tempfile

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument("--quick", action="store_true", help="small run into a temp folder (CI)")
args = ap.parse_args()
ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = pathlib.Path(tempfile.mkdtemp()) if args.quick else ROOT / "docs" / "sample_outputs"
FIG = OUT if args.quick else ROOT / "docs" / "figures"
OUT.mkdir(parents=True, exist_ok=True)
TAGS = {"synthetic": "true", "source": ROOT.name, "note": "synthetic demo data with a made-up location"}

import geopandas as gpd
from shapely.geometry import LineString, Point

from mda import (add_kinematics, clean_ais, detect_encounters, detect_gaps, detect_loitering,
                 detect_teleports, make_scenario, score_tracks, track_features)
from mda.geoout import write_vector
from mda.synthetic import CABLE_ROUTE

ais = add_kinematics(clean_ais(make_scenario(n_normal=15 if args.quick else 40, seed=1)))
scores = score_tracks(track_features(ais))
rank = scores.rank(ascending=False).astype(int)
tracks = gpd.GeoDataFrame(
    [{"mmsi": int(m), "points": len(t), "start": str(t.timestamp.min()), "end": str(t.timestamp.max()),
      "anomaly_score": float(scores.get(m, np.nan)), "rank": int(rank.get(m, 0)),
      "geometry": LineString(zip(t.lon, t.lat))} for m, t in ais.groupby("mmsi") if len(t) > 1], crs="EPSG:4326")
gaps = detect_gaps(ais)
gaps_g = gpd.GeoDataFrame(gaps.astype({"start": str, "end": str}),
                          geometry=[LineString([(r.lon_off, r.lat_off), (r.lon_on, r.lat_on)]) for r in gaps.itertuples()],
                          crs="EPSG:4326")
pt = lambda d: gpd.GeoDataFrame(d.astype({c: str for c in d.columns if "time" in c or c in ("start", "end")}),
                                geometry=gpd.points_from_xy(d.lon, d.lat), crs="EPSG:4326")
enc, loit, tele = pt(detect_encounters(ais)), pt(detect_loitering(ais, min_hours=2)), pt(detect_teleports(ais))
cable = gpd.GeoDataFrame({"name": ["cable (scenario)"]}, geometry=[LineString(CABLE_ROUTE[:, ::-1])], crs="EPSG:4326")
path = OUT / "mda_events.gpkg"
for name, layer in [("tracks", tracks), ("ais_gaps", gaps_g), ("encounters", enc), ("loitering", loit),
                    ("teleports", tele), ("cable", cable)]:
    if len(layer):
        write_vector(layer, path, name)

fig, ax = plt.subplots(figsize=(11, 7))
tracks.plot(ax=ax, color="0.7", lw=0.6)
tracks[tracks["rank"] <= 5].plot(ax=ax, color="tab:red", lw=1.8, label="top-5 anomaly scores")
cable.plot(ax=ax, color="tab:blue", ls="--", lw=2, label="undersea cable")
if len(gaps_g):
    gaps_g.plot(ax=ax, color="black", ls=":", lw=1.5, label="AIS gap (off → on)")
for g, m, c, lab in [(enc, "D", "tab:purple", "ship-to-ship encounter"), (loit, "o", "tab:orange", "loitering"),
                     (tele, "x", "black", "impossible jump")]:
    if len(g):
        g.plot(ax=ax, marker=m, color=c, markersize=60, label=lab, zorder=4)
ax.set_aspect(1 / np.cos(np.radians(60))); ax.legend(loc="lower left", fontsize=8)
ax.set_xlabel("longitude"); ax.set_ylabel("latitude")
ax.set_title("Synthetic AIS scenario, Gulf of Finland (coastline not drawn)", fontsize=11)
fig.tight_layout(); fig.savefig(FIG / "mda_events_map.png", dpi=120)
print("wrote", sorted(p.name for p in OUT.iterdir()))
