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
       mmsi    minutes  km_along_cable  mean_sog  min_dist_km
  230000004     876.00           81.59      2.99         0.23
```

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

- **Danish Maritime Authority**: full historical AIS for Danish waters, covering the western Baltic and Kattegat
- **NOAA / BOEM MarineCadastre.gov**: US coastal AIS
- **Norwegian Coastal Administration**: open data
- **Global Fishing Watch**: fishing activity, encounters and SAR vessel detections, with a free API
- Cable routes: TeleGeography Submarine Cable Map and EMODnet Human Activities

## Responsible use

These detectors flag behaviour that warrants a closer look. They do not establish intent or wrongdoing. AIS gaps often have innocent causes such as coverage holes, equipment faults or legitimate security practice. Always compare against the base rate in the same area and corroborate with other sources (SAR imagery, radar, port records) before drawing conclusions.

## Maps and GIS files

`python examples/gis_outputs.py` writes the results as standard GIS files and draws the map below. Copies are in [`docs/sample_outputs/`](docs/sample_outputs/) (synthetic traffic in the Gulf of Finland, EPSG:4326).

![map](docs/figures/mda_events_map.png)

| File | Contents |
|---|---|
| [`mda_events.gpkg`](docs/sample_outputs/mda_events.gpkg) | layers: tracks (one line per vessel, with anomaly score and rank), ais_gaps (where AIS went off and came back), encounters (ship-to-ship meetings), loitering, teleports (impossible jumps), cable (the route) |

The GeoPackage holds several layers and opens directly in ArcGIS Pro (Add Data, or drag into the map), QGIS (Layer > Add Layer, or drag and drop) and GeoLibre, and in Python:

```python
import geopandas as gpd
print(gpd.list_layers("docs/sample_outputs/mda_events.gpkg"))
gdf = gpd.read_file("docs/sample_outputs/mda_events.gpkg")
```

The writers are in `mda.geoout` (`write_geotiff`, `write_vector`, `polygons_from_labels`), so you can produce the same outputs from your own data. They need `pip install ".[gis]"` (rasterio, geopandas, pyarrow).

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

See [`CITATION.cff`](CITATION.cff). MIT-licensed.

---
Maintained by Michele Vittorio.
