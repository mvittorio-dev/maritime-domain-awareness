"""Demo: maritime domain awareness on a synthetic Gulf-of-Finland AIS scenario.

    python examples/demo.py [--quick]
"""
import argparse
import pathlib

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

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

fig, ax = plt.subplots(figsize=(10, 7))
for mmsi, t in ais.groupby("mmsi"):
    hot = mmsi in scores.head(5).index
    ax.plot(t.lon, t.lat, lw=1.6 if hot else .5, c="tab:red" if hot else "0.6", zorder=3 if hot else 1)
    if hot:
        ax.annotate(str(mmsi), (t.lon.iloc[len(t) // 2], t.lat.iloc[len(t) // 2]), fontsize=8, color="tab:red")
ax.plot(CABLE_ROUTE[:, 1], CABLE_ROUTE[:, 0], "b--", lw=2, label="undersea cable")
ax.set_xlabel("longitude"); ax.set_ylabel("latitude"); ax.legend()
ax.set_title("AIS tracks — red = top-5 anomaly scores")
fig.tight_layout(); fig.savefig(out / "mda.png", dpi=120)
print("saved", out / "mda.png")
