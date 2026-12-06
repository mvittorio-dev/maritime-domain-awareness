import pathlib

import numpy as np
import pandas as pd
import pytest

gpd = pytest.importorskip("geopandas")
rasterio = pytest.importorskip("rasterio")

from mda import add_kinematics, cable_proximity_events, clean_ais, detect_teleports, make_scenario
from mda.basemap import AOI, GRID_CRS, PORTS, land, on_land
from mda.geoout import write_geotiff
from mda.gridding import hotspot_polygons, kernel_density, land_mask, make_grid, project, traffic_density
from mda.synthetic import CABLE, CABLE_ROUTE, SPOOF

ROOT = pathlib.Path(__file__).resolve().parents[1]
AIS = add_kinematics(clean_ais(make_scenario(n_normal=15, seed=2)))
LAND = land()


def test_basemap_files():
    assert len(LAND) > 5 and LAND.crs.to_epsg() == 4326
    lon0, lat0, lon1, lat1 = LAND.total_bounds
    assert 22 < lon0 < lon1 < 28 and 59 < lat0 < lat1 < 61
    lat, lon = np.array(list(PORTS.values())).T
    assert not on_land(lat, lon, LAND).any()
    assert on_land([60.3, 59.3], [25.0, 26.0], LAND).all()       # Finnish and Estonian mainland


def test_synthetic_tracks_stay_in_water():
    bad = AIS[on_land(AIS.lat, AIS.lon, LAND)]
    assert set(bad.mmsi) == {SPOOF} and len(bad) == 4              # only the spoofed fixes are on land


def test_grid_and_density():
    grid = make_grid(AOI, 1000.0, GRID_CRS)
    assert grid.res == 1000 and 100 < grid.rows < 250 and 200 < grid.cols < 400
    hours, vessels = traffic_density(AIS, grid)
    # total equals the time between consecutive fixes <= 30 min apart, without the spoofed jumps
    d = AIS.sort_values(["mmsi", "timestamp"])
    dt = d.groupby("mmsi")["timestamp"].diff().dt.total_seconds() / 3600
    ok = (dt > 0) & (dt <= 0.5) & (d["implied_kn"] <= 50)
    assert hours.sum() == pytest.approx(dt[ok].sum(), rel=0.01)
    assert vessels.max() <= AIS.mmsi.nunique() and vessels.max() >= 5
    lm = land_mask(LAND, grid)
    assert 0.3 < lm.mean() < 0.7
    assert hours[lm].sum() < 0.01 * hours.sum()                   # almost no traffic on land


def test_kernel_density_keeps_total_and_hotspots():
    grid = make_grid(AOI, 1000.0, GRID_CRS)
    x, y = project([24.0, 24.0, 26.0], [59.7, 59.7, 59.9], GRID_CRS)
    dens = kernel_density(x, y, [2.0, 1.0, 1.0], grid, sigma_m=3000)
    assert dens.sum() * grid.cell_km2 / 100 == pytest.approx(4.0, rel=1e-3)
    hot = hotspot_polygons(dens, grid, threshold=1.0)
    assert len(hot) == 2 and hot["total"].iloc[0] > hot["total"].iloc[1]
    assert hot.crs.to_epsg() == 3067


def test_geotiff_roundtrip(tmp_path):
    grid = make_grid(AOI, 2000.0, GRID_CRS)
    hours, _ = traffic_density(AIS, grid)
    p = write_geotiff(tmp_path / "d.tif", hours, grid.transform, GRID_CRS, band_names=["vessel_hours"])
    with rasterio.open(p) as r:
        assert r.crs.to_epsg() == 3067 and r.res == (2000.0, 2000.0)
        assert r.descriptions == ("vessel_hours",)
        np.testing.assert_allclose(r.read(1), hours)


def test_teleport_min_km():
    a = pd.DataFrame({"mmsi": [123456789] * 3, "timestamp": pd.to_datetime(["2020-01-01 00:00:00",
                      "2020-01-01 00:00:02", "2020-01-01 00:10:00"]),
                      "lat": [57.0, 57.0008, 57.5], "lon": [11.0, 11.0, 11.0], "sog": [5, 5, 5]})
    assert len(detect_teleports(a)) == 2                       # 89 m in 2 s and 55 km in 10 min
    assert len(detect_teleports(a, min_km=0.5)) == 1


def test_cable_event_has_times_and_position():
    c = cable_proximity_events(AIS, CABLE_ROUTE).iloc[0]
    assert c.mmsi == CABLE and c.end > c.start and 59.4 < c.lat < 60.2 and 24.5 < c.lon < 24.9


def test_real_ais_sample():
    p = ROOT / "data" / "dma_ais_gothenburg_20170705.csv.gz"
    d = pd.read_csv(p, parse_dates=["timestamp"])
    assert {"mmsi", "timestamp", "lat", "lon", "sog", "cog", "ship_type"} <= set(d.columns)
    assert d.mmsi.nunique() == 100 and len(d) > 80000
    assert d.timestamp.dt.date.astype(str).unique().tolist() == ["2017-07-05"]
    assert d.lat.between(57.6, 57.75).all() and d.lon.between(11.75, 11.95).all()
