"""Demo: maritime domain awareness on a synthetic Gulf-of-Finland AIS scenario.

    python examples/demo.py [--quick]
"""
import argparse
import pathlib

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from mda import (add_kinematics, cable_proximity_events, clean_ais, detect_encounters, detect_gaps,
                 detect_loitering, detect_teleports, make_scenario, score_tracks, track_features)
from mda.synthetic import CABLE_ROUTE

ap = argparse.ArgumentParser(); ap.add_argument("--quick", action="store_true")
args = ap.parse_args()
out = pathlib.Path("outputs"); out.mkdir(exist_ok=True)

ais = add_kinematics(clean_ais(make_scenario(n_normal=15 if args.quick else 40, seed=1)))
print(f"{len(ais):,} AIS messages from {ais.mmsi.nunique()} vessels\n")
print("AIS gaps while underway:\n", detect_gaps(ais).to_string(float_format="%.2f"), "\n")
print("Impossible jumps:\n", detect_teleports(ais).to_string(float_format="%.2f"), "\n")
print("Loitering:\n", detect_loitering(ais, min_hours=2).to_string(float_format="%.2f"), "\n")
print("Ship-to-ship encounters:\n", detect_encounters(ais).to_string(float_format="%.2f"), "\n")
cab = cable_proximity_events(ais, CABLE_ROUTE)
print("Slow transits over undersea cable:\n", cab.to_string(float_format="%.2f"), "\n")
scores = score_tracks(track_features(ais))
print("Top-5 anomalous tracks:\n", scores.head().round(3).to_string())

fig, ax = plt.subplots(figsize=(11, 6.2))
try:   # Natural Earth coastline if geopandas is installed (pip install ".[gis]")
    from mda.basemap import COAST, LAND, SEA, land
    land().plot(ax=ax, color=LAND, edgecolor=COAST, lw=0.5, zorder=0)
    ax.set_facecolor(SEA)
except ImportError:
    pass
for mmsi, t in ais.groupby("mmsi"):
    hot = mmsi in scores.head(5).index
    ax.plot(t.lon, t.lat, lw=1.6 if hot else .5, c="tab:red" if hot else "0.6", zorder=3 if hot else 1)
    if hot:
        ax.annotate(str(mmsi), (t.lon.iloc[len(t) // 2], t.lat.iloc[len(t) // 2]), fontsize=8, color="tab:red")
ax.plot(CABLE_ROUTE[:, 1], CABLE_ROUTE[:, 0], "--", color="0.1", lw=1.5, label="scenario cable (synthetic)")
ax.plot([], [], c="tab:red", lw=1.6, label="top-5 anomaly scores"); ax.plot([], [], c="0.6", lw=0.5, label="other tracks")
ax.set_xlim(22.5, 27.5); ax.set_ylim(59.15, 60.55); ax.set_aspect(1 / np.cos(np.radians(59.9)))
ax.set_xlabel("longitude (°E)"); ax.set_ylabel("latitude (°N)"); ax.legend(loc="lower right", fontsize=8)
ax.set_title("Synthetic AIS tracks in the Gulf of Finland (coastline: Natural Earth). Red = top-5 anomaly scores",
             fontsize=10)
fig.tight_layout(); fig.savefig(out / "mda.png", dpi=120)
print("saved", out / "mda.png")
