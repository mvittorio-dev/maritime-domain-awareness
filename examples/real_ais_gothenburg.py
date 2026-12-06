"""Run the detectors on one day of REAL AIS data: the port of Gothenburg, 5 July 2017.

    python examples/real_ais_gothenburg.py            # files in docs/sample_outputs, map in docs/figures
    python examples/real_ais_gothenburg.py --quick    # same, into a temp folder (CI)

Data: data/dma_ais_gothenburg_20170705.csv.gz, 84,702 positions from 100 vessels.
Contains data from the Danish Maritime Authority, used under the conditions for the use
of Danish public data. Subset prepared by the MovingPandas project (see data/README.md).

The point of this example is base rates. A busy harbour is full of slow vessels next to
each other (tugs, pilots, moored tankers, ferries at berth), so the open-sea detectors fire
constantly. That is what they should do on these rules, and it is why real use needs a
port mask, per-area base rates and a second look before anything is called suspicious.

Outputs
  gothenburg_real_ais_density.tif   EPSG:3006 (SWEREF99 TM), 100 m cells; vessel-hours, distinct vessels
  gothenburg_real_ais_events.gpkg   tracks, ais_gaps, encounters, loitering, teleports (EPSG:4326)
  real_ais_gothenburg.png           density map and detections
"""
import argparse
import textwrap
import pathlib
import tempfile

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LogNorm
from matplotlib.lines import Line2D

ap = argparse.ArgumentParser()
ap.add_argument("--quick", action="store_true", help="write into a temp folder (CI)")
args = ap.parse_args()
ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = pathlib.Path(tempfile.mkdtemp()) if args.quick else ROOT / "docs" / "sample_outputs"
FIG = OUT if args.quick else ROOT / "docs" / "figures"
OUT.mkdir(parents=True, exist_ok=True)

import geopandas as gpd
from shapely.geometry import LineString

from mda import (add_kinematics, clean_ais, detect_encounters, detect_gaps, detect_loitering,
                 detect_teleports)
from mda.basemap import north_arrow, scale_bar
from mda.geoout import write_geotiff, write_vector
from mda.gridding import make_grid, project, traffic_density

CRS = "EPSG:3006"   # SWEREF99 TM, the Swedish national grid
WGS = "EPSG:4326"
SERVICE = {"Pilot", "Tug", "SAR", "Law enforcement", "Diving", "Other", "Undefined", "Spare 2"}
SMALL = {"Pleasure", "Sailing"}
C = {"gap": "#257de0", "enc": "#6a4ce2", "loit": "#f47230", "tele": "#ec4647"}

raw = pd.read_csv(ROOT / "data" / "dma_ais_gothenburg_20170705.csv.gz", parse_dates=["timestamp"])
ais = add_kinematics(clean_ais(raw.dropna(subset=["sog"])))
types = ais.groupby("mmsi")["ship_type"].agg(lambda s: s.mode().iloc[0])
print(f"{len(ais):,} real AIS positions from {ais.mmsi.nunique()} vessels, "
      f"{ais.timestamp.min()} to {ais.timestamp.max()}")

gaps = detect_gaps(ais, min_gap_hours=1)
tele_all = detect_teleports(ais)
tele = detect_teleports(ais, min_km=0.5)
loit = detect_loitering(ais, min_hours=2)
enc = detect_encounters(ais)
enc["type_a"], enc["type_b"] = enc.mmsi_a.map(types), enc.mmsi_b.map(types)
enc["kind"] = np.where(enc.type_a.isin(SERVICE) | enc.type_b.isin(SERVICE), "involves pilot/tug/SAR/other",
                       np.where(enc.type_a.isin(SMALL) & enc.type_b.isin(SMALL), "leisure craft only",
                                "commercial vessels only"))
loit["ship_type"] = loit.mmsi.map(types)
summary = pd.DataFrame({
    "detector": ["AIS gaps >= 1 h while underway", "jumps > 50 kn (any distance)", "jumps > 50 kn and >= 0.5 km",
                 "loitering < 2 kn for >= 2 h", "encounters < 0.5 km, < 3 kn, >= 60 min"],
    "events": [len(gaps), len(tele_all), len(tele), len(loit), len(enc)],
    "vessels": [gaps.mmsi.nunique(), tele_all.mmsi.nunique(), tele.mmsi.nunique(), loit.mmsi.nunique(),
                len(set(enc.mmsi_a) | set(enc.mmsi_b))]})
print(summary.to_string(index=False))
print("\nEncounters by kind:\n", enc.kind.value_counts().to_string())

# ---------------------------------------------------------------- raster
lon0, lat0, lon1, lat1 = ais.lon.min(), ais.lat.min(), ais.lon.max(), ais.lat.max()
grid = make_grid((lon0 - 0.003, lat0 - 0.002, lon1 + 0.003, lat1 + 0.002), 100.0, CRS)
hours, vessels = traffic_density(ais, grid, max_gap_min=30)
write_geotiff(OUT / "gothenburg_real_ais_density.tif", np.stack([hours, vessels.astype("float32")]),
              grid.transform, CRS, band_names=["vessel_hours", "distinct_vessels"],
              tags={"data": "REAL AIS. Contains data from the Danish Maritime Authority (5 July 2017, Gothenburg)",
                    "units_band1": "vessel-hours per 100 m cell over one day",
                    "units_band2": "number of distinct vessels per cell",
                    "producer": "maritime-domain-awareness examples/real_ais_gothenburg.py"})

# ---------------------------------------------------------------- vectors
tracks = gpd.GeoDataFrame(
    [{"mmsi": int(m), "ship_type": types[m], "n_positions": len(t), "start": t.timestamp.min(),
      "end": t.timestamp.max(), "geometry": LineString(zip(t.lon, t.lat))}
     for m, t in ais.groupby("mmsi") if len(t) > 1], crs=WGS)
gaps_g = gpd.GeoDataFrame(gaps.assign(ship_type=gaps.mmsi.map(types)),
                          geometry=[LineString([(r.lon_off, r.lat_off), (r.lon_on, r.lat_on)])
                                    for r in gaps.itertuples()], crs=WGS)
pts = lambda d: gpd.GeoDataFrame(d, geometry=gpd.points_from_xy(d.lon, d.lat), crs=WGS)
path = OUT / "gothenburg_real_ais_events.gpkg"
path.unlink(missing_ok=True)
for name, layer in [("tracks", tracks), ("ais_gaps", gaps_g), ("encounters", pts(enc)),
                    ("loitering", pts(loit)), ("teleports", pts(tele.assign(ship_type=tele.mmsi.map(types))))]:
    if len(layer):
        write_vector(layer, path, name)

# ---------------------------------------------------------------- figure
ext = grid.extent_km()
fig, axes = plt.subplots(1, 2, figsize=(14, 7.0))
ax = axes[0]
ax.set_facecolor("#f4f4f2")
h = np.ma.masked_less_equal(hours, 0)
im = ax.imshow(h, extent=ext, cmap="viridis", norm=LogNorm(vmin=max(float(h.min()), 1e-4), vmax=float(h.max())),
               interpolation="nearest")
fig.colorbar(im, ax=ax, shrink=0.8, pad=0.01, label="vessel-hours per 100 m cell (log scale)")
ax.set_title("A. Real AIS traffic density, Gothenburg, 5 July 2017", loc="left", fontsize=10.5)

ax = axes[1]
ax.set_facecolor("#f4f4f2")
im = ax.imshow(h, extent=ext, cmap="Greys", norm=LogNorm(vmin=max(float(h.min()), 1e-4), vmax=float(h.max())),
               interpolation="nearest", alpha=0.6)
fig.colorbar(im, ax=ax, shrink=0.8, pad=0.01, label="vessel-hours per 100 m cell (log scale)")
s = 1 / 1000
P = lambda d: project(d.lon.to_numpy(), d.lat.to_numpy(), CRS)
for d, m, c, ms in ((loit, "o", C["loit"], 40), (enc, "D", C["enc"], 30), (tele, "X", C["tele"], 70)):
    if len(d):
        x, y = P(d)
        ax.scatter(np.asarray(x) * s, np.asarray(y) * s, marker=m, s=ms, color=c, edgecolor="white", lw=0.6,
                   zorder=5, alpha=0.85)
if len(gaps):
    x, y = project(gaps.lon_off.to_numpy(), gaps.lat_off.to_numpy(), CRS)
    ax.scatter(np.asarray(x) * s, np.asarray(y) * s, marker="s", s=22, color=C["gap"], edgecolor="white",
               lw=0.5, zorder=4, alpha=0.85)
n_serv = int((enc.kind == "involves pilot/tug/SAR/other").sum())
n_comm = int((enc.kind == "commercial vessels only").sum())
n_leis = int((enc.kind == "leisure craft only").sum())
fig.text(0.06, 0.015,
         "   ".join(f"{r.detector}: {r.events} events ({r.vessels} vessels)." for r in list(summary.itertuples())[:3]) + "\n"
         + "   ".join(f"{r.detector}: {r.events} events ({r.vessels} vessels)." for r in list(summary.itertuples())[3:])
         + "\n" + textwrap.fill(f"Of the {len(enc)} encounters, {n_serv} involve a pilot, tug, SAR or other service craft, {n_comm} are "
           f"between commercial ships and {n_leis} between leisure boats. Most gaps sit on the edges of the extract "
           "(west side and north-east corner), where vessels leave the covered area and come back later.", 185),
         fontsize=8, va="bottom", color="0.15")
ax.legend(handles=[Line2D([], [], marker="D", ls="", color=C["enc"], mec="white", ms=7, label="encounter"),
                   Line2D([], [], marker="o", ls="", color=C["loit"], mec="white", ms=7, label="loitering"),
                   Line2D([], [], marker="s", ls="", color=C["gap"], mec="white", ms=7, label="AIS gap (where it went quiet)"),
                   Line2D([], [], marker="X", ls="", color=C["tele"], mec="white", ms=8, label="jump > 50 kn and >= 0.5 km")],
          loc="upper left", fontsize=7.5, framealpha=0.92)
ax.set_title("B. What the open-sea detectors flag inside a port", loc="left", fontsize=10.5)
for ax in axes:
    ax.set_xlim(ext[0], ext[1]); ax.set_ylim(ext[2], ext[3]); ax.set_aspect("equal")
    ax.set_xlabel("SWEREF99 TM easting (km)", fontsize=8); ax.set_ylabel("northing (km)", fontsize=8)
    ax.tick_params(labelsize=7)
    scale_bar(ax, 1, x=0.05, y=0.04); north_arrow(ax, x=0.94, y=0.1)
fig.suptitle("Real AIS. Contains data from the Danish Maritime Authority. No coastline drawn: Natural Earth is "
             "too coarse at harbour scale, so the traffic itself traces the fairway.", fontsize=8.5, color="0.3")
fig.tight_layout(rect=(0, 0.1, 1, 0.97))
fig.savefig(FIG / "real_ais_gothenburg.png", dpi=130)
plt.close(fig)
print("\nwrote", [p.name for p in (OUT / "gothenburg_real_ais_density.tif", path, FIG / "real_ais_gothenburg.png")])
