"""Write AIS tracks, detected events and gridded products as GIS files, and draw two maps.

    python examples/gis_outputs.py            # files in docs/sample_outputs, maps in docs/figures
    python examples/gis_outputs.py --quick    # smaller run into a temp folder (CI)

All AIS traffic, events and the cable route are SYNTHETIC (see mda/synthetic.py). The
coastline is real: Natural Earth 1:10m, public domain.

Outputs
  mda_events.gpkg              vector layers, EPSG:4326 (layer list in the README)
  mda_traffic_density.tif      EPSG:3067, 1 km cells; band 1 vessel-hours, band 2 distinct vessels
  mda_anomaly_hotspots.tif     EPSG:3067, 1 km cells; band 1 flagged hours per 100 km² (smoothed),
                               band 2 impossible-jump positions per cell
  mda_events_map.png           overview: traffic density, then hotspots and events
  mda_cable_incident.png       zoom on the slow transit over the cable
"""
import argparse
import pathlib
import tempfile

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.collections import LineCollection
from matplotlib.colors import LogNorm
from matplotlib.lines import Line2D

ap = argparse.ArgumentParser()
ap.add_argument("--quick", action="store_true", help="smaller run into a temp folder (CI)")
args = ap.parse_args()
ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = pathlib.Path(tempfile.mkdtemp()) if args.quick else ROOT / "docs" / "sample_outputs"
FIG = OUT if args.quick else ROOT / "docs" / "figures"
OUT.mkdir(parents=True, exist_ok=True)

import geopandas as gpd
from shapely.geometry import LineString

from mda import (add_kinematics, cable_proximity_events, clean_ais, detect_encounters, detect_gaps,
                 detect_loitering, detect_teleports, make_scenario, score_tracks, track_features)
from mda.basemap import AOI, GRID_CRS, draw_basemap, land, north_arrow, ports, scale_bar
from mda.geoout import write_geotiff, write_vector
from mda.gridding import (hotspot_polygons, kernel_density, land_mask, line_samples, make_grid, project,
                          traffic_density)
from mda.synthetic import CABLE, CABLE_ROUTE

BUFFER_KM = 1.0
TAGS = {"data": "SYNTHETIC AIS scenario (mda.synthetic); coastline Natural Earth 1:10m (public domain)",
        "producer": "maritime-domain-awareness examples/gis_outputs.py"}
WGS = "EPSG:4326"
C = {"gap": "#257de0", "enc": "#6a4ce2", "loit": "#f47230", "tele": "#ec4647", "cable": "#00b894"}

# ---------------------------------------------------------------- detections
ais = add_kinematics(clean_ais(make_scenario(n_normal=15 if args.quick else 40, seed=1)))
scores = score_tracks(track_features(ais))
rank = scores.rank(ascending=False, method="first").astype(int)
gaps = detect_gaps(ais)
tele = detect_teleports(ais)
enc = detect_encounters(ais)
loit = detect_loitering(ais, min_hours=2)
cab = cable_proximity_events(ais, CABLE_ROUTE, buffer_km=BUFFER_KM)
print(f"{len(ais):,} synthetic AIS messages, {ais.mmsi.nunique()} vessels; "
      f"{len(gaps)} gaps, {len(tele)} jumps, {len(enc)} encounters, {len(loit)} loitering, {len(cab)} cable transits")

# ---------------------------------------------------------------- vector layers (EPSG:4326)
tracks = gpd.GeoDataFrame(
    [{"mmsi": int(m), "role": t["role"].iloc[0], "n_positions": len(t), "start_utc": t.timestamp.min(),
      "end_utc": t.timestamp.max(), "anomaly_score": round(float(scores[m]), 4), "anomaly_rank": int(rank[m]),
      "geometry": LineString(zip(t.lon, t.lat))} for m, t in ais.groupby("mmsi") if len(t) > 1], crs=WGS)
positions = gpd.GeoDataFrame(ais[["mmsi", "timestamp", "lat", "lon", "sog", "cog", "role"]]
                             .rename(columns={"timestamp": "time_utc"}),
                             geometry=gpd.points_from_xy(ais.lon, ais.lat), crs=WGS)
gaps_g = gpd.GeoDataFrame(
    gaps.rename(columns={"start": "off_utc", "end": "on_utc"}).assign(
        implied_kn=lambda d: d.dark_distance_km / 1.852 / d.hours),
    geometry=[LineString([(r.lon_off, r.lat_off), (r.lon_on, r.lat_on)]) for r in gaps.itertuples()], crs=WGS)


def pts(d, rename=None):
    d = d.rename(columns=rename or {})
    return gpd.GeoDataFrame(d, geometry=gpd.points_from_xy(d.lon, d.lat), crs=WGS)


enc_g = pts(enc, {"start": "start_utc", "end": "end_utc"})
loit_g = pts(loit, {"start": "start_utc", "end": "end_utc"})
tele_g = pts(tele, {"timestamp": "time_utc"})
cab_g = pts(cab, {"start": "start_utc", "end": "end_utc"})
cab_paths = gpd.GeoDataFrame(
    cab.rename(columns={"start": "start_utc", "end": "end_utc"}).drop(columns=["lat", "lon"]),
    geometry=[LineString(zip(s.lon, s.lat)) for s in
              (ais[(ais.mmsi == r.mmsi) & ais.timestamp.between(r.start, r.end)] for r in cab.itertuples())],
    crs=WGS) if len(cab) else gpd.GeoDataFrame(geometry=[], crs=WGS)
cable = gpd.GeoDataFrame({"name": ["scenario cable (synthetic route)"],
                          "length_km": [float(gpd.GeoSeries([LineString(CABLE_ROUTE[:, ::-1])], crs=WGS)
                                              .to_crs(GRID_CRS).length.iloc[0] / 1000)]},
                         geometry=[LineString(CABLE_ROUTE[:, ::-1])], crs=WGS)
cable_zone = gpd.GeoDataFrame({"name": [f"cable protection zone ({BUFFER_KM:g} km each side)"],
                               "buffer_km": [BUFFER_KM]},
                              geometry=cable.to_crs(GRID_CRS).buffer(BUFFER_KM * 1000), crs=GRID_CRS).to_crs(WGS)
land_g = land()
land_g["source"] = "Natural Earth 1:10m (public domain)"

# ---------------------------------------------------------------- rasters (EPSG:3067, 1 km)
grid = make_grid(AOI, 1000.0, GRID_CRS)
hours, vessels = traffic_density(ais, grid)
on_land = land_mask(land_g, grid)
dens = np.stack([hours, vessels.astype("float32")])
dens[:, on_land] = -1
write_geotiff(OUT / "mda_traffic_density.tif", dens, grid.transform, GRID_CRS, nodata=-1,
              band_names=["vessel_hours", "distinct_vessels"],
              tags={**TAGS, "units_band1": "vessel-hours per 1 km cell over the scenario (~1 day)",
                    "units_band2": "number of distinct vessels per cell", "land": "nodata (-1)"})

# flagged hours: where detected behaviour took place, each event weighted by its duration
la, lo, w = [], [], []
for r in gaps.itertuples():   # time spent dark, spread along the straight off -> on line
    a, b, c = line_samples(r.lat_off, r.lon_off, r.lat_on, r.lon_on, r.hours)
    la.append(a); lo.append(b); w.append(c)
for d, col in ((enc, "minutes"), (loit, "hours")):
    if len(d):
        la.append(d.lat.to_numpy()); lo.append(d.lon.to_numpy())
        w.append(d[col].to_numpy() / (60 if col == "minutes" else 1))
for r in cab.itertuples():    # cable transit hours spread over its AIS fixes
    s = ais[(ais.mmsi == r.mmsi) & ais.timestamp.between(r.start, r.end)]
    la.append(s.lat.to_numpy()); lo.append(s.lon.to_numpy()); w.append(np.full(len(s), r.minutes / 60 / len(s)))
x, y = project(np.concatenate(lo), np.concatenate(la), GRID_CRS)
flagged = kernel_density(x, y, np.concatenate(w), grid, sigma_m=3000)
jumps = np.zeros(grid.shape, "float32")
tr_, tc_, ti_ = grid.index(*project(tele.lon.to_numpy(), tele.lat.to_numpy(), GRID_CRS))
np.add.at(jumps, (tr_[ti_], tc_[ti_]), 1)
write_geotiff(OUT / "mda_anomaly_hotspots.tif", np.stack([flagged, jumps]), grid.transform, GRID_CRS,
              band_names=["flagged_hours_per_100km2", "impossible_jump_positions"],
              tags={**TAGS, "units_band1": "hours of detected behaviour per 100 km2, Gaussian kernel sigma 3 km",
                    "units_band2": "count of positions implying > 50 kn"})
HOT = 1.0
hot = hotspot_polygons(flagged, grid, HOT).to_crs(WGS)
hot = hot.rename(columns={"peak": "peak_h_per_100km2", "total": "flagged_hours"})
hot["threshold_h_per_100km2"] = HOT

path = OUT / "mda_events.gpkg"
path.unlink(missing_ok=True)
layers = [("land_natural_earth", land_g), ("ports", ports()), ("cable", cable), ("cable_zone", cable_zone),
          ("tracks", tracks), ("ais_positions", positions), ("ais_gaps", gaps_g), ("encounters", enc_g),
          ("loitering", loit_g), ("teleports", tele_g), ("cable_transits", cab_g),
          ("cable_transit_paths", cab_paths), ("hotspots", hot)]
for name, layer in layers:
    if len(layer):
        write_vector(layer, path, name)

# ---------------------------------------------------------------- map 1: overview
s = 1 / 1000
pg = lambda g: g.to_crs(GRID_CRS).set_geometry(g.to_crs(GRID_CRS).geometry.scale(s, s, origin=(0, 0)))
ext = grid.extent_km()
fig, axes = plt.subplots(2, 1, figsize=(12, 12.6))
for ax in axes:
    ax.set_xlim(ext[0] + 15, ext[1] - 5); ax.set_ylim(ext[2] + 5, ext[3] - 5)

ax = axes[0]
draw_basemap(ax)
h = np.ma.masked_where((hours <= 0) | on_land, hours)
im = ax.imshow(h, extent=ext, cmap="viridis", norm=LogNorm(vmin=0.005, vmax=max(float(hours.max()), 0.1)),
               interpolation="nearest", zorder=3)
pg(cable).plot(ax=ax, color="0.1", lw=1.4, ls="--", zorder=5)
fig.colorbar(im, ax=ax, shrink=0.8, pad=0.01, label="vessel-hours per 1 km cell (log scale)")
ax.set_title("A. Where the traffic is: AIS vessel-hours per km² (synthetic, about one day)", loc="left", fontsize=11)
ax.legend(handles=[Line2D([], [], color="0.1", ls="--", label="scenario cable (synthetic)")],
          loc="lower right", bbox_to_anchor=(1, 0.04), fontsize=8, framealpha=0.9)

ax = axes[1]
draw_basemap(ax)
f = np.ma.masked_less(flagged, 0.05)
im = ax.imshow(f, extent=ext, cmap="magma_r", norm=LogNorm(vmin=0.05, vmax=float(flagged.max())),
               interpolation="bilinear", alpha=0.85, zorder=3)
fig.colorbar(im, ax=ax, shrink=0.8, pad=0.01, label="flagged hours per 100 km² (log scale)")
pg(tracks).plot(ax=ax, color="0.55", lw=0.3, zorder=3.5)
pg(cable_zone).plot(ax=ax, facecolor="none", edgecolor="0.1", lw=0.8, zorder=5)
pg(cable).plot(ax=ax, color="0.1", lw=1.0, ls="--", zorder=5)
if len(hot):
    pg(hot).plot(ax=ax, facecolor="none", edgecolor="black", lw=1.0, zorder=5.5)
if len(gaps_g):
    pg(gaps_g).plot(ax=ax, color=C["gap"], lw=2.2, ls=(0, (1.5, 1.5)), zorder=6)
for g, m, c in ((enc_g, "D", C["enc"]), (loit_g, "o", C["loit"]), (tele_g, "X", C["tele"]), (cab_g, "^", C["cable"])):
    if len(g):
        pg(g).plot(ax=ax, marker=m, color=c, markersize=70, edgecolor="white", linewidth=0.8, zorder=7)
if len(cab_paths):
    pg(cab_paths).plot(ax=ax, color=C["cable"], lw=2.4, zorder=6)


def note(ax, lon, lat, text, dx, dy):
    X, Y = project([lon], [lat], GRID_CRS)
    ax.annotate(text, (X[0] * s, Y[0] * s), xytext=(dx, dy), textcoords="offset points", fontsize=7.5,
                ha="left", va="center", zorder=22, color="0.1",
                bbox=dict(boxstyle="round,pad=0.3", fc="white", ec="0.6", lw=0.5, alpha=0.92),
                arrowprops=dict(arrowstyle="-", color="0.4", lw=0.6))


hhmm = lambda t: pd.Timestamp(t).strftime("%d %b %H:%M")
for r in gaps.itertuples():
    note(ax, (r.lon_off + r.lon_on) / 2, (r.lat_off + r.lat_on) / 2,
         f"MMSI {r.mmsi}: AIS off {hhmm(r.start)}, on {hhmm(r.end)} UTC\n"
         f"{r.hours:.1f} h dark, {r.dark_distance_km:.0f} km covered", 10, -45)
for r in enc.itertuples():
    note(ax, r.lon, r.lat, f"{r.mmsi_a} + {r.mmsi_b} side by side\n{hhmm(r.start)} to {hhmm(r.end)}, "
         f"{r.minutes / 60:.1f} h, both < 3 kn", 18, 40)
if len(tele):
    r = tele.iloc[0]
    note(ax, r.lon, r.lat, f"MMSI {r.mmsi}: positions jump ~65 km\ninland and back ({r.implied_kn:.0f} kn implied)", 15, 22)
for r in cab.itertuples():
    note(ax, r.lon, r.lat, f"MMSI {r.mmsi}: {r.minutes / 60:.1f} h at {r.mean_sog:.1f} kn\n"
         f"inside cable zone, {r.km_along_cable:.0f} km (see zoom)", -175, 30)
ax.set_title("B. What to look at: detected events and where flagged time concentrates", loc="left", fontsize=11)
handles = [Line2D([], [], color=C["gap"], lw=2.2, ls=(0, (1.5, 1.5)), label="AIS gap (off to on, straight line)"),
           Line2D([], [], marker="D", ls="", color=C["enc"], mec="white", ms=8, label="ship-to-ship encounter"),
           Line2D([], [], marker="o", ls="", color=C["loit"], mec="white", ms=8, label="loitering (< 2 kn, >= 2 h)"),
           Line2D([], [], marker="X", ls="", color=C["tele"], mec="white", ms=9, label="impossible jump (> 50 kn)"),
           Line2D([], [], marker="^", ls="-", lw=2.4, color=C["cable"], mec="white", ms=8,
                  label="slow transit in cable zone"),
           Line2D([], [], color="0.1", lw=0.8, label=f"cable zone ({BUFFER_KM:g} km each side)"),
           Line2D([], [], color="black", lw=1.0, label=f"hotspot outline (>= {HOT:g} h per 100 km²)"),
           Line2D([], [], color="0.55", lw=0.6, label="all tracks")]
ax.legend(handles=handles, loc="lower right", bbox_to_anchor=(1, 0.04), fontsize=7.5, framealpha=0.92, ncol=2)
for ax in axes:
    ax.set_xlabel("ETRS-TM35FIN easting (km)", fontsize=8); ax.set_ylabel("northing (km)", fontsize=8)
    ax.tick_params(labelsize=7)
    scale_bar(ax, 50, x=0.03, y=0.06); north_arrow(ax)
fig.suptitle("Synthetic AIS scenario on the real Gulf of Finland coastline (EPSG:3067). "
             "Vessels, events and cable are made up.", fontsize=10, y=0.995, color="0.25")
fig.tight_layout(rect=(0, 0, 1, 0.985))
fig.savefig(FIG / "mda_events_map.png", dpi=130)
plt.close(fig)

# ---------------------------------------------------------------- map 2: zoom on the cable incident
fig, ax = plt.subplots(figsize=(10, 10.5))
cz = pg(cable_zone).total_bounds
ax.set_xlim(cz[0] - 25, cz[2] + 25); ax.set_ylim(cz[1] - 6, cz[3] + 6)
draw_basemap(ax, graticule=(0.25, 0.1))
pg(cable_zone).plot(ax=ax, facecolor="#00b89422", edgecolor="#00876c", lw=0.8, zorder=4)
pg(cable).plot(ax=ax, color="0.1", lw=1.3, ls="--", zorder=5)
pg(tracks[tracks.mmsi != CABLE]).plot(ax=ax, color="0.55", lw=0.5, zorder=4.5)
v = ais[ais.mmsi == CABLE].sort_values("timestamp")
if len(v):
    X, Y = project(v.lon.to_numpy(), v.lat.to_numpy(), GRID_CRS)
    P = np.column_stack([X * s, Y * s])
    lc = LineCollection(np.stack([P[:-1], P[1:]], axis=1), cmap="viridis", norm=plt.Normalize(0, 14), lw=3,
                        zorder=6)
    lc.set_array(v.sog.to_numpy()[1:]); ax.add_collection(lc)
    fig.colorbar(lc, ax=ax, shrink=0.6, pad=0.01, label=f"speed over ground of MMSI {CABLE} (kn)")
    lim = lambda p: ax.get_xlim()[0] < p[0] < ax.get_xlim()[1] and ax.get_ylim()[0] < p[1] < ax.get_ylim()[1]
    tt = v.timestamp.to_numpy()
    for r in cab.itertuples():   # time marks only while the vessel is inside the zone
        marks = [(r.start, "enters zone "), *[(t, "") for t in pd.date_range(r.start.ceil("2h"), r.end, freq="2h")
                                              if (t - r.start) > pd.Timedelta("40min") and (r.end - t) > pd.Timedelta("40min")],
                 (r.end, "leaves zone ")]
        for t, lab in marks:
            k = min(int(np.searchsorted(tt, pd.Timestamp(t).to_datetime64())), len(P) - 1)
            if lim(P[k]):
                ax.plot(*P[k], "o", ms=4, color="black", zorder=7)
                ax.annotate(lab + pd.Timestamp(t).strftime("%H:%M"), P[k], xytext=(8, 0), textcoords="offset points",
                            fontsize=7.5, va="center", zorder=22,
                            bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.85))
for r in cab.itertuples():
    ax.text(0.02, 0.80,
            f"MMSI {r.mmsi}: slow transit inside the\n{BUFFER_KM:g} km cable zone, {hhmm(r.start)} to {hhmm(r.end)} UTC\n"
            f"{r.minutes / 60:.1f} h at {r.mean_sog:.1f} kn mean, {r.km_along_cable:.0f} km covered,\n"
            f"closest {r.min_dist_km * 1000:.0f} m from the cable.\n\n"
            "Ferries cross the zone at 20+ kn within\nminutes and are not flagged.\n\n"
            "Next steps: compare with the operator's\nfault log for this window; ask for SAR or\n"
            "radar coverage and the vessel's AIS history.",
            transform=ax.transAxes, va="top", fontsize=7.8, zorder=30,
            bbox=dict(boxstyle="round,pad=0.5", fc="white", ec="0.5", lw=0.6))
ax.legend(handles=[Line2D([], [], color="0.1", ls="--", label="scenario cable (synthetic route)"),
                   plt.Rectangle((0, 0), 1, 1, fc="#00b89422", ec="#00876c", label=f"{BUFFER_KM:g} km cable zone"),
                   Line2D([], [], color="0.55", lw=0.6, label="other vessels"),
                   Line2D([], [], marker="o", ls="", color="black", ms=4, label="position in zone, every 2 h (UTC)")],
          loc="lower right", fontsize=8, framealpha=0.92)
ax.set_xlabel("ETRS-TM35FIN easting (km)", fontsize=8); ax.set_ylabel("northing (km)", fontsize=8)
ax.tick_params(labelsize=7)
scale_bar(ax, 10, x=0.04, y=0.04); north_arrow(ax, x=0.95, y=0.84)
ax.set_title("Slow transit along the cable between the Espoo and Tallinn coasts (synthetic scenario)", fontsize=11)
fig.tight_layout()
fig.savefig(FIG / "mda_cable_incident.png", dpi=130)
plt.close(fig)
print("wrote", sorted(p.name for p in OUT.iterdir() if p.suffix in (".gpkg", ".tif")),
      "and", [p.name for p in (FIG / "mda_events_map.png", FIG / "mda_cable_incident.png")])
