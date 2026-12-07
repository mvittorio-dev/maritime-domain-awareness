# maritime-domain-awareness

AIS analytics for maritime domain awareness. It flags vessels going dark, impossible position jumps (possible spoofing), loitering, ship-to-ship meetings and slow transits over undersea cables and pipelines, then ranks tracks by anomaly score.

![CI](https://github.com/mvittorio-dev/maritime-domain-awareness/actions/workflows/ci.yml/badge.svg)
![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)

![demo](docs/figures/mda.png)

## Background

Since 2022, damage to Baltic Sea power and telecom cables and gas pipelines has made critical undersea infrastructure protection a NATO priority (e.g. the *Baltic Sentry* activity launched in 2025). The same analytics serve sanctions enforcement against "shadow fleet" oil transfers, illegal fishing (IUU) control, and search and rescue.

AIS data is public in many regions. What is often missing are simple detectors whose logic an analyst can check and explain to a decision-maker. This repo tries to fill that gap.

## Detectors

| Function | Behaviour | Typical relevance |
|---|---|---|
| `detect_gaps` | Transmission gaps while underway, with distance travelled while dark | Sanctions evasion, IUU fishing, covert activity |
| `detect_teleports` | Implied speed > 50 kn | GNSS spoofing/jamming, MMSI sharing, falsified positions |
| `detect_loitering` | Prolonged low speed away from port | Waiting for transfers, surveillance, drifting |
| `detect_encounters` | Two vessels within 500 m, both slow, ≥ 60 min (KD-tree, time-binned) | Ship-to-ship transfers |
| `cable_proximity_events` | Slow transit within 1 km of a cable or pipeline polyline, with km covered along the route | Anchor-drag signature linked to cable damage |
| `track_features` + `score_tracks` | Isolation Forest on per-track behaviour features | Triage: what should an analyst look at first? |

Demo output on the synthetic Gulf of Finland scenario: every injected behaviour is found, with no false positives, and the five injected vessels rank in the top five anomaly scores.

```
Slow transits over undersea cable:
       mmsi               start                 end  minutes  km_along_cable  mean_sog  min_dist_km
  230000004 2025-01-10 02:36:00 2025-01-10 14:57:00   741.00           69.28      3.02         0.24
```

The scenario is synthetic: vessels, MMSIs, times, events and the cable route are made up. It is laid out on the real coastline (Natural Earth 1:10m) so that it reads like the real place: an east-west traffic corridor down the middle of the gulf, Helsinki-Tallinn ferries, Vuosaari-Muuga ro-ro traffic and departures from Kotka and Hanko, all in water. A test checks that every synthetic position is at sea except the four deliberately spoofed ones. For what the detectors do on real data, see [Real AIS example](#real-ais-example-gothenburg-2017).

## Quick start

```bash
pip install -e ".[dev]"
python examples/demo.py
```

```python
import pandas as pd
from mda import clean_ais, add_kinematics, detect_gaps, cable_proximity_events
ais = add_kinematics(clean_ais(pd.read_csv("ais.csv")))   # mmsi,timestamp,lat,lon,sog,cog
dark = detect_gaps(ais, min_gap_hours=3)
```

## Free AIS sources

More detail, including licences, in [`data/README.md`](data/README.md).

- **Danish Maritime Authority**: full historical AIS for Danish waters, covering the western Baltic and Kattegat
- **Fintraffic Digitraffic**: live AIS for Finnish waters, including the Gulf of Finland (CC BY 4.0)
- **NOAA / BOEM MarineCadastre.gov**: US coastal AIS
- **Norwegian Coastal Administration**: open data
- **Global Fishing Watch**: fishing activity, encounters and SAR vessel detections, with a free API
- **EMODnet Human Activities**: monthly vessel density rasters for European seas (1 km, CC BY 4.0), a ready-made base rate
- Cable routes: TeleGeography Submarine Cable Map and EMODnet Human Activities

## Responsible use

These detectors flag behaviour that warrants a closer look. They do not establish intent or wrongdoing. AIS gaps often have innocent causes such as coverage holes, equipment faults or legitimate security practice. Always compare against the base rate in the same area and corroborate with other sources (SAR imagery, radar, port records) before drawing conclusions.

## Maps and GIS files

`python examples/gis_outputs.py` runs the detectors on the synthetic scenario and writes standard GIS files to [`docs/sample_outputs/`](docs/sample_outputs/) and two maps to `docs/figures/`. It needs `pip install -e ".[gis]"` (geopandas, rasterio, pyarrow, shapely). Copies of all outputs are committed, so you can open them without running anything.

### Overview map

![overview map](docs/figures/mda_events_map.png)

Panel A is the traffic density raster: hours vessels spent in each 1 km cell over about one day. The corridor down the middle of the gulf and the ferry routes between Helsinki and Tallinn stand out; empty water is left blank. This is the base rate. An event in a busy lane means something different from the same event in empty water.

Panel B is what an analyst would look at first. Coloured cells show where flagged time concentrates (hours of detected behaviour per 100 km², smoothed over about 3 km), black outlines are the hotspot polygons (at least 1 flagged hour per 100 km²), and the symbols are the individual detections with their times:

- the slow transit along the cable (green line and triangle) is the strongest hotspot: more than 12 hours at 3 kn inside the 1 km zone;
- the ship-to-ship meeting south of Hanko (purple diamond, with both vessels also flagged as loitering) is the second, small and intense;
- the AIS gap (blue dotted line) runs from where the eastbound vessel went quiet west of Porkkala to where it reappeared south of Porvoo five hours later, 114 km away. The line is only the shortest path; the vessel could have been anywhere that it could reach in five hours, so its flagged time is spread thin and stays below the hotspot threshold;
- the impossible jump (red crosses) sends four positions about 65 km inland and back, a pattern typical of GNSS spoofing or two vessels sharing an MMSI.

In practice: the cable transit and the meeting are where to send a patrol aircraft or request satellite imagery; the gap needs the vessel's history and other sensors for the five dark hours; the jump needs a check of the vessel's identity.

### Zoom on the cable incident

![cable incident](docs/figures/mda_cable_incident.png)

The track of MMSI 230000004 is coloured by speed. It leaves Helsinki at 12 kn, slows to 3 kn as it enters the cable zone at 02:36, and stays inside the zone at about 3 kn until 14:57, 69 km further south, closest 240 m from the cable. Black dots mark its position every two hours. Ferries on the Helsinki-Tallinn route cross the same zone many times at 20+ kn and are not flagged, because they spend only minutes in it. A long, slow transit along a cable is the pattern reported in several anchor-drag incidents; it is a reason to compare with the cable operator's fault log for that window and to look at the vessel more closely, not proof of damage.

### Files

All in [`docs/sample_outputs/`](docs/sample_outputs/). Vectors are in EPSG:4326 (WGS 84 longitude/latitude); rasters are in EPSG:3067 (ETRS89 / TM35FIN, metres), the Finnish national grid, which is close to north-up across the whole gulf. Times are UTC.

| File / layer | Type | What it holds |
|---|---|---|
| `mda_events.gpkg` : `land_natural_earth` | polygons | Natural Earth 1:10m land and minor islands (real, public domain) |
| `ports` | points | approximate harbour entrances of Helsinki, Vuosaari, Tallinn, Muuga, Kotka, Hanko |
| `cable` | line | the scenario cable (synthetic route), with `length_km` |
| `cable_zone` | polygon | 1 km buffer each side of the cable: the area the cable detector watches |
| `tracks` | lines | one line per vessel with `role`, `start_utc`, `end_utc`, `anomaly_score`, `anomaly_rank` (1 = most unusual) |
| `ais_positions` | points | every AIS message (`time_utc`, `sog`, `cog`), for time animation |
| `ais_gaps` | lines | straight line from where AIS went off to where it came back; `off_utc`, `on_utc`, `hours`, `dark_distance_km`, `implied_kn` |
| `encounters` | points | ship-to-ship meetings: `mmsi_a`, `mmsi_b`, `start_utc`, `end_utc`, `minutes` |
| `loitering` | points | low-speed periods: `mmsi`, `start_utc`, `end_utc`, `hours` |
| `teleports` | points | positions implying > 50 kn: `time_utc`, `implied_kn`, `dist_km` |
| `cable_transits` | points | mean position of each slow transit in the cable zone: `start_utc`, `end_utc`, `minutes`, `km_along_cable`, `mean_sog`, `min_dist_km` |
| `cable_transit_paths` | lines | the same transits as the vessel's actual path inside the zone |
| `hotspots` | polygons | patches where flagged time is at least 1 h per 100 km²: `area_km2`, `peak_h_per_100km2`, `flagged_hours` |
| `mda_traffic_density.tif` | GeoTIFF, 1 km | band 1 `vessel_hours` (vessel-hours per cell), band 2 `distinct_vessels`; land cells are nodata (-1) |
| `mda_anomaly_hotspots.tif` | GeoTIFF, 1 km | band 1 `flagged_hours_per_100km2` (gaps, encounters, loitering and cable transits weighted by duration, Gaussian kernel with sigma 3 km), band 2 `impossible_jump_positions` (count per cell) |

How the rasters are built (`mda.gridding`): consecutive AIS fixes of a vessel are joined by straight segments and each segment's duration is shared out over the cells it crosses. Pairs more than 30 minutes apart (gaps) and pairs implying more than 50 kn (jumps) are skipped, so dark time and spoofed jumps do not paint false traffic. The same 1 km grid in a projected CRS is what EMODnet uses for its European vessel density maps (in EPSG:3035), so the two can be compared after reprojecting.

### Opening the files

ArcGIS Pro: Map tab > Add Data, pick `mda_events.gpkg` and choose the layers, or drag the file from the Catalog pane. Add the `.tif` files the same way. For `vessel_hours` use Symbology > Stretch with the Percent Clip stretch type, since most cells are near zero. For animation, enable time on `ais_positions` using `time_utc`.

QGIS: Layer > Add Layer > Add Vector Layer (or drag the `.gpkg` onto the map) and tick the layers you want; drag the `.tif` files in for rasters. In Layer Properties > Symbology choose Singleband pseudocolor and a perceptual ramp such as viridis or magma. Layer Properties > Temporal (Dynamic Temporal Control, field `time_utc`) on `ais_positions` lets the Temporal Controller play the day back.

GeoLibre: open or drag the GeoPackage and GeoTIFF files into the map; each GeoPackage layer appears separately.

Python:

```python
import geopandas as gpd, rasterio
print(gpd.list_layers("docs/sample_outputs/mda_events.gpkg"))
gaps = gpd.read_file("docs/sample_outputs/mda_events.gpkg", layer="ais_gaps")
with rasterio.open("docs/sample_outputs/mda_traffic_density.tif") as r:
    hours = r.read(1, masked=True)          # land is masked
    print(r.crs, r.res, r.descriptions, float(hours.sum()), "vessel-hours")
```

To make the same products from your own AIS:

```python
from mda.gridding import make_grid, traffic_density
from mda.geoout import write_geotiff
grid = make_grid((lon_min, lat_min, lon_max, lat_max), res_m=1000, crs="EPSG:3067")  # or your UTM zone
hours, vessels = traffic_density(ais, grid)
write_geotiff("density.tif", hours, grid.transform, grid.crs, band_names=["vessel_hours"])
```

`mda.geoout` also has `write_vector` (GeoPackage, GeoParquet, FlatGeobuf, GeoJSON) and `polygons_from_labels`; `mda.gridding` has `kernel_density` and `hotspot_polygons`.

## Real AIS example (Gothenburg, 2017)

`python examples/real_ais_gothenburg.py` runs the same detectors on one day of real AIS: 84,702 positions from 100 vessels around the port of Gothenburg on 5 July 2017 ([`data/`](data/README.md), about 1 MB). Contains data from the Danish Maritime Authority, used under the conditions for the use of Danish public data; the extract comes from the MovingPandas examples. Outputs: `gothenburg_real_ais_density.tif` (EPSG:3006, SWEREF99 TM, 100 m cells) and `gothenburg_real_ais_events.gpkg` in `docs/sample_outputs/`.

![real AIS Gothenburg](docs/figures/real_ais_gothenburg.png)

Panel A shows the fairway into the port and the ferry and harbour routes traced by the traffic itself (Natural Earth is too coarse to draw a harbour coastline, so none is drawn). Panel B shows what the detectors built for open sea flag inside a port: 241 encounters among 52 vessels, 80 loitering periods and 59 gaps of an hour or more. Of the encounters, 100 involve a pilot, tug, SAR or other service craft, 96 are between commercial ships and 45 between leisure boats. Most gaps sit on the edges of the extract, where vessels leave the covered area. The jump detector flags 44 positions at more than 50 kn, but nearly all are fixes one or two seconds apart that differ by a few tens of metres, which is timing noise from merged receivers; with `detect_teleports(..., min_km=0.5)` only 5 remain.

The practical lesson is the one in [Responsible use](#responsible-use): before using these detectors on real data, mask ports and anchorages, set thresholds against the base rate of the area, and expect most flags to have ordinary explanations. Where to get more real AIS is listed in [`data/README.md`](data/README.md).

## Learning with this repo

If you are studying maritime analytics, this repo doubles as a course module: cleaning AIS into trajectories, detecting gaps, loitering and rendezvous, and scoring risk near undersea infrastructure without crying wolf. The questions and exercises are in [LEARNING.md](LEARNING.md), with answer sketches you can open after trying them. Corrections and better answers are welcome.

## References

- Miller, N. A., Roan, A., Hochberg, T., Amos, J., & Kroodsma, D. A. (2018). Identifying global patterns of transshipment behavior. *Frontiers in Marine Science*, 5, 240. https://doi.org/10.3389/fmars.2018.00240
  Defines AIS encounter and loitering signatures of at-sea transshipment; the basis for `behaviours.py`.
- Welch, H., et al. (2022). Hot spots of unseen fishing vessels. *Science Advances*, 8(44), eabq2109. https://doi.org/10.1126/sciadv.abq2109
  Global analysis of AIS disabling events; the motivation and thresholds for the gap detection in `ais.py`.
- Riveiro, M., Pallotta, G., & Vespe, M. (2018). Maritime anomaly detection: A review. *WIREs Data Mining and Knowledge Discovery*, 8(5), e1266. https://doi.org/10.1002/widm.1266
  Survey of maritime anomaly detection that places the rule-based and ML approaches here in context.
- Liu, F. T., Ting, K. M., & Zhou, Z.-H. (2008). Isolation Forest. In *Proceedings of the 8th IEEE International Conference on Data Mining (ICDM)* (pp. 413–422). https://doi.org/10.1109/ICDM.2008.17
  The Isolation Forest algorithm used in `anomaly.py` to rank unusual voyages.

## Citation and license

See [`CITATION.cff`](CITATION.cff). Code MIT-licensed. Data: the Gothenburg AIS sample contains data from the Danish Maritime Authority (Danish public data conditions); the coastline is Natural Earth (public domain). Details in [`data/README.md`](data/README.md).

---
Maintained by Michele Vittorio.
