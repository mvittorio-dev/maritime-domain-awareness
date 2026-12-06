"""Gridded AIS products: traffic density and anomaly hotspot rasters.

All grids are north-up rasters in a projected CRS with square cells in metres
(default ETRS89 / TM35FIN, EPSG:3067, which covers the Gulf of Finland). Write them
with :func:`mda.geoout.write_geotiff`. Needs ``pip install ".[gis]"`` (pyproj and
rasterio come with geopandas/rasterio).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass
class Grid:
    """A north-up raster grid: top-left corner (x_min, y_max), cell size ``res`` (m), shape (rows, cols)."""
    x_min: float
    y_max: float
    res: float
    rows: int
    cols: int
    crs: str

    @property
    def transform(self):
        from rasterio.transform import from_origin
        return from_origin(self.x_min, self.y_max, self.res, self.res)

    @property
    def shape(self):
        return (self.rows, self.cols)

    @property
    def cell_km2(self):
        return (self.res / 1000) ** 2

    def index(self, x, y):
        """(row, col, inside) for projected coordinates."""
        col = np.floor((np.asarray(x) - self.x_min) / self.res).astype(int)
        row = np.floor((self.y_max - np.asarray(y)) / self.res).astype(int)
        inside = (row >= 0) & (row < self.rows) & (col >= 0) & (col < self.cols)
        return row, col, inside

    def extent_km(self):
        """matplotlib ``extent`` in km (left, right, bottom, top)."""
        return (self.x_min / 1000, (self.x_min + self.cols * self.res) / 1000,
                (self.y_max - self.rows * self.res) / 1000, self.y_max / 1000)


def project(lon, lat, crs="EPSG:3067"):
    """Longitude/latitude (EPSG:4326) to projected x, y in ``crs``."""
    from pyproj import Transformer
    tr = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
    return tr.transform(np.asarray(lon, float), np.asarray(lat, float))


def make_grid(bounds_lonlat, res_m=1000.0, crs="EPSG:3067"):
    """Grid covering a lon/lat box (lon_min, lat_min, lon_max, lat_max), edges snapped to ``res_m``."""
    lo0, la0, lo1, la1 = bounds_lonlat
    lon = np.r_[np.linspace(lo0, lo1, 50), np.full(50, lo1), np.linspace(lo1, lo0, 50), np.full(50, lo0)]
    lat = np.r_[np.full(50, la0), np.linspace(la0, la1, 50), np.full(50, la1), np.linspace(la1, la0, 50)]
    x, y = project(lon, lat, crs)
    x0, x1 = np.floor(x.min() / res_m) * res_m, np.ceil(x.max() / res_m) * res_m
    y0, y1 = np.floor(y.min() / res_m) * res_m, np.ceil(y.max() / res_m) * res_m
    return Grid(x0, y1, res_m, int(round((y1 - y0) / res_m)), int(round((x1 - x0) / res_m)), crs)


def _densify(x0, y0, x1, y1, w, step):
    """Split each segment into pieces of at most ``step``; return piece midpoints and weights."""
    L = np.hypot(x1 - x0, y1 - y0)
    n = np.maximum(np.ceil(L / step).astype(int), 1)
    seg = np.repeat(np.arange(len(L)), n)
    k = np.arange(n.sum()) - np.repeat(np.cumsum(n) - n, n)
    f = (k + 0.5) / n[seg]
    return x0[seg] + (x1 - x0)[seg] * f, y0[seg] + (y1 - y0)[seg] * f, (w / n)[seg], seg


def traffic_density(df, grid: Grid, max_gap_min=30.0, max_kn=50.0):
    """Vessel-hours and distinct vessels per cell from AIS positions.

    Each pair of consecutive fixes of one vessel is treated as a straight segment and its
    duration is shared out along the cells it crosses. Pairs further apart in time than
    ``max_gap_min`` (for example AIS gaps) are skipped, so time spent dark is not counted,
    and so are pairs implying more than ``max_kn`` (position jumps), which would otherwise
    paint a false track between a real and a spoofed position.

    Returns ``(hours, vessels)``: float32 and int32 arrays of ``grid.shape``.
    """
    d = df.sort_values(["mmsi", "timestamp"])
    x, y = project(d["lon"].to_numpy(), d["lat"].to_numpy(), grid.crs)
    m = d["mmsi"].to_numpy()
    ts = pd.DatetimeIndex(pd.to_datetime(d["timestamp"]))
    if ts.tz is not None:
        ts = ts.tz_convert(None)
    t = np.asarray((ts - pd.Timestamp("1970-01-01")) / pd.Timedelta(hours=1), float)
    dt = np.diff(t)
    kn = np.hypot(np.diff(x), np.diff(y)) / 1852 / np.where(dt > 0, dt, np.nan)
    ok = (m[1:] == m[:-1]) & (dt > 0) & (dt <= max_gap_min / 60) & (kn <= max_kn)
    px, py, w, seg = _densify(x[:-1][ok], y[:-1][ok], x[1:][ok], y[1:][ok], np.diff(t)[ok], grid.res / 4)
    r, c, inside = grid.index(px, py)
    hours = np.zeros(grid.shape, "float64")
    np.add.at(hours, (r[inside], c[inside]), w[inside])
    vessels = np.zeros(grid.shape, "int32")
    if inside.any():
        mm = m[:-1][ok][seg][inside]
        flat = pd.DataFrame({"m": mm, "cell": r[inside] * grid.cols + c[inside]}).drop_duplicates()
        cnt = flat.groupby("cell").size()
        vessels.flat[cnt.index.to_numpy()] = cnt.to_numpy()
    return hours.astype("float32"), vessels


def kernel_density(x, y, weights, grid: Grid, sigma_m=3000.0, per_km2=100.0):
    """Gaussian-smoothed sum of ``weights`` per ``per_km2`` (default: per 100 km²).

    The smoothing keeps the total: summing the result over all cells and multiplying by
    ``grid.cell_km2 / per_km2`` gives back ``sum(weights)`` (minus anything off the grid).
    """
    from scipy.ndimage import gaussian_filter
    r, c, inside = grid.index(x, y)
    h = np.zeros(grid.shape, "float64")
    np.add.at(h, (r[inside], c[inside]), np.asarray(weights, float)[inside])
    h = gaussian_filter(h, sigma_m / grid.res, mode="constant", truncate=4.0)
    return (h * per_km2 / grid.cell_km2).astype("float32")


def line_samples(lat1, lon1, lat2, lon2, weight, n=50):
    """Spread ``weight`` evenly over ``n`` points on the straight line between two positions."""
    f = (np.arange(n) + 0.5) / n
    return lat1 + (lat2 - lat1) * f, lon1 + (lon2 - lon1) * f, np.full(n, weight / n)


def land_mask(land_gdf, grid: Grid):
    """Boolean array, True where a cell's centre is on land."""
    from rasterio import features
    g = land_gdf.to_crs(grid.crs)
    return features.rasterize(((geom, 1) for geom in g.geometry), out_shape=grid.shape,
                              transform=grid.transform, fill=0, dtype="uint8").astype(bool)


def hotspot_polygons(density, grid: Grid, threshold, per_km2=100.0):
    """Connected patches of cells with ``density >= threshold`` as polygons.

    Each polygon gets ``area_km2``, ``peak`` (max density) and ``total`` (the weight inside
    it, in the units of the weights given to :func:`kernel_density`).
    """
    from scipy.ndimage import label

    from .geoout import polygons_from_labels
    lab, n = label(density >= threshold)
    polys = polygons_from_labels(lab, grid.transform, grid.crs)
    if not len(polys):
        return polys
    ids = polys["class_id"].to_numpy()
    polys = polys.rename(columns={"class_id": "patch_id"}).drop(columns=["class"])
    polys["area_km2"] = polys.pop("area_m2") / 1e6
    polys["peak"] = [float(density[lab == i].max()) for i in ids]
    polys["total"] = [float(density[lab == i].sum() * grid.cell_km2 / per_km2) for i in ids]
    return polys.sort_values("total", ascending=False).reset_index(drop=True)
