"""Basemap for the Gulf of Finland scenario and helpers for map figures.

The land and coastline files in ``mda/data`` are Natural Earth 1:10m layers
(``ne_10m_land``, ``ne_10m_minor_islands``, ``ne_10m_coastline``, public domain),
clipped to 22.3-27.7 E, 59.1-60.7 N. At this scale the coast is generalised to
roughly 1 km, so small islands of the Finnish archipelago are missing. Good
enough for a regional overview map; not for navigation or harbour-scale work.

Port positions are approximate harbour entrances of real ports, moved a little
offshore so they sit in water at Natural Earth resolution.
"""
from __future__ import annotations

import pathlib

import numpy as np

DATA = pathlib.Path(__file__).resolve().parent / "data"
LAND_FILE = DATA / "gulf_of_finland_land_ne10m.geojson"
COAST_FILE = DATA / "gulf_of_finland_coastline_ne10m.geojson"

#: Map area (lon_min, lat_min, lon_max, lat_max) of the scenario, EPSG:4326.
AOI = (22.5, 59.15, 27.5, 60.55)
#: Projected CRS for grids and maps: ETRS89 / TM35FIN (metres; near north-up over the gulf).
GRID_CRS = "EPSG:3067"

#: Approximate harbour entrances (lat, lon), placed in water at Natural Earth resolution.
PORTS = {
    "Helsinki": (60.140, 24.930),
    "Vuosaari": (60.180, 25.200),
    "Tallinn": (59.462, 24.765),
    "Muuga": (59.525, 24.960),
    "Kotka": (60.420, 26.930),
    "Hanko": (59.800, 22.960),
}


def land(path=None):
    """Natural Earth land polygons (incl. minor islands) for the Gulf of Finland, EPSG:4326."""
    import geopandas as gpd
    return gpd.read_file(path or LAND_FILE)


def coastline(path=None):
    """Natural Earth coastline lines for the Gulf of Finland, EPSG:4326."""
    import geopandas as gpd
    return gpd.read_file(path or COAST_FILE)


def ports():
    """Port points as a GeoDataFrame (EPSG:4326)."""
    import geopandas as gpd
    names = list(PORTS)
    lat, lon = np.array([PORTS[n] for n in names]).T
    return gpd.GeoDataFrame({"name": names, "lat": lat, "lon": lon,
                             "note": "approximate harbour entrance"},
                            geometry=gpd.points_from_xy(lon, lat), crs="EPSG:4326")


def on_land(lat, lon, land_gdf=None):
    """Boolean array: which (lat, lon) points fall on Natural Earth land."""
    import shapely
    geom = shapely.union_all((land_gdf if land_gdf is not None else land()).geometry.values)
    return shapely.contains_xy(geom, np.asarray(lon, float), np.asarray(lat, float))


def scale_bar(ax, length_km, x=0.04, y=0.05, units_per_km=1.0, color="0.15"):
    """Draw a simple scale bar on an axis whose data units are km (or metres with units_per_km=1000)."""
    x0, x1 = ax.get_xlim(); y0, y1 = ax.get_ylim()
    sx = x0 + x * (x1 - x0); sy = y0 + y * (y1 - y0)
    L = length_km * units_per_km
    ax.plot([sx, sx + L], [sy, sy], color=color, lw=3, solid_capstyle="butt", zorder=20)
    ax.text(sx + L / 2, sy + 0.012 * (y1 - y0), f"{length_km:g} km", ha="center", va="bottom",
            fontsize=8, color=color, zorder=20)


def north_arrow(ax, x=0.965, y=0.86, color="0.15"):
    """North arrow in axes coordinates (the grid CRS is within ~2 degrees of north-up here)."""
    ax.annotate("N", xy=(x, y + 0.08), xytext=(x, y), xycoords="axes fraction", ha="center",
                va="center", fontsize=10, color=color, zorder=20,
                arrowprops=dict(arrowstyle="-|>", color=color, lw=1.5))


SEA = "#eef3f7"
LAND = "#dcd8cc"
COAST = "#8a8577"


def draw_basemap(ax, crs=GRID_CRS, land_gdf=None, graticule=(0.5, 0.25), label_ports=True, km=True):
    """Sea background, Natural Earth land, a lon/lat graticule and port labels, drawn in ``crs``.

    With ``km=True`` map units are kilometres (projected metres / 1000). Call after the
    axis limits are set so the graticule labels land on the frame.
    """
    from shapely.affinity import scale
    s = 1 / 1000 if km else 1.0
    g = (land_gdf if land_gdf is not None else land()).to_crs(crs)
    g = g.set_geometry(g.geometry.apply(lambda geom: scale(geom, s, s, origin=(0, 0))))
    ax.set_facecolor(SEA)
    g.plot(ax=ax, color=LAND, edgecolor=COAST, lw=0.5, zorder=2)
    x0, x1 = ax.get_xlim(); y0, y1 = ax.get_ylim()
    from pyproj import Transformer
    tr = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    dlon, dlat = graticule
    for lon in np.arange(20, 32, dlon):
        lat = np.linspace(58.5, 61.5, 100)
        x, y = tr.transform(np.full_like(lat, lon), lat)
        ax.plot(np.asarray(x) * s, np.asarray(y) * s, color="0.55", lw=0.35, ls=(0, (4, 4)), zorder=2.5)
        xb = np.interp(y0, np.asarray(y) * s, np.asarray(x) * s)
        if x0 < xb < x1:
            ax.text(xb, y0, f"{lon:g}°E", ha="center", va="bottom", fontsize=7, color="0.35", zorder=21)
    for lat in np.arange(58.5, 61.5, dlat):
        lon = np.linspace(20, 32, 200)
        x, y = tr.transform(lon, np.full_like(lon, lat))
        ax.plot(np.asarray(x) * s, np.asarray(y) * s, color="0.55", lw=0.35, ls=(0, (4, 4)), zorder=2.5)
        yb = np.interp(x0, np.asarray(x) * s, np.asarray(y) * s)
        if y0 < yb < y1:
            ax.text(x0, yb, f" {lat:g}°N", ha="left", va="center", fontsize=7, color="0.35", zorder=21)
    ax.set_xlim(x0, x1); ax.set_ylim(y0, y1)
    if label_ports:
        p = ports().to_crs(crs)
        for name, geom in zip(p["name"], p.geometry):
            if x0 < geom.x * s < x1 and y0 < geom.y * s < y1:
                ax.plot(geom.x * s, geom.y * s, "s", ms=4, color="0.25", zorder=6)
                ax.annotate(name, (geom.x * s, geom.y * s), xytext=(4, 4), textcoords="offset points",
                            fontsize=8, color="0.2", zorder=21)
    ax.set_aspect("equal")
    return ax
