# Data in this repository

Two kinds of data are used here, and they are kept apart on purpose.

| File | Real or synthetic | Source | Licence |
|---|---|---|---|
| `data/dma_ais_gothenburg_20170705.csv.gz` | **Real** AIS | Danish Maritime Authority, via the MovingPandas examples | Danish public data conditions (attribution) |
| `src/mda/data/gulf_of_finland_*_ne10m.geojson` | **Real** coastline | Natural Earth 1:10m | Public domain |
| Everything made by `mda.synthetic.make_scenario` | **Synthetic** AIS | generated in code | MIT (this repo) |

The Gulf of Finland scenario used in the demo, tests and most maps is synthetic: vessels,
MMSIs, times, events and the cable route are made up. Only the coastline under it is real.

## dma_ais_gothenburg_20170705.csv.gz (real AIS)

One day (5 July 2017) of AIS position reports from 100 vessels near the port of Gothenburg,
Sweden: 84,702 rows, about 1 MB compressed.

- Original source: Danish Maritime Authority (DMA) historical AIS data,
  https://www.dma.dk/safety-at-sea/navigational-information/ais-data
- Extract used: `data/ais.gpkg` from the MovingPandas examples repository
  (https://github.com/movingpandas/movingpandas-examples, repository licence BSD-3-Clause,
  data README: "AIS data published by the Danish Maritime Authority ... vessel traffic on the
  5th July 2017 near Gothenburg"). Downloaded on 5 December 2026 from
  `raw.githubusercontent.com/movingpandas/movingpandas-examples/main/data/ais.gpkg`
  (SHA-256 `038c98af738e29cdac5d91a1829eb88a4b7cf94fedbf6f6cf8e04982bd65e4e3`).
- Licence: DMA's conditions for the use of data grant a free, non-exclusive right to copy,
  publish, change and redistribute the data, including commercially, on condition that you
  credit the source and do not suggest the Authority endorses your work. Required credit:
  **"Contains data from the Danish Maritime Authority, used under the conditions for the use
  of Danish public data."** See
  https://dma.dk/safety-at-sea/navigational-information/download-data/conditions-for-the-use-of-data
- DMA's AIS data policy also says the data must not be combined with other data in a way that
  identifies persons. Do not use this sample to identify or track individuals (for example
  owners of leisure boats).

Changes made here: kept the columns needed by `mda`, renamed them (`mmsi, timestamp, lat, lon,
sog, cog, nav_status, ship_type`), converted the timestamp from `DD/MM/YYYY HH:MM:SS` to ISO
format (time zone as in the source file; DMA does not mark it in this field), took lat/lon from
the point geometry (rounded to 6 decimals), and dropped the vessel name column.

Used by `examples/real_ais_gothenburg.py` and `tests/test_gis.py`.

## Natural Earth coastline (real)

See [`src/mda/data/README.md`](../src/mda/data/README.md). Public domain, "Made with Natural Earth".

## Where to get more real AIS

Large downloads are not shipped here. Open sources that work with `mda` after renaming columns
to `mmsi, timestamp, lat, lon, sog, cog`:

- Danish Maritime Authority: daily CSV files of all AIS in Danish waters (western Baltic,
  Kattegat, Skagerrak), same licence as the sample above.
- Fintraffic Digitraffic (Finland): live AIS for Finnish waters, including the Gulf of Finland,
  through a REST API and an MQTT-over-WebSocket stream (https://www.digitraffic.fi/en/marine-traffic/),
  under CC BY 4.0 ("Source: Fintraffic / digitraffic.fi, license CC 4.0 BY"). It serves current
  positions, so build your own history by recording the stream.
- NOAA / BOEM MarineCadastre.gov: daily US coastal AIS files, US public domain.
- Norwegian Coastal Administration (Kystverket): AIS services for Norwegian waters; check the
  terms for each service.
- Global Fishing Watch: fishing effort, encounters and loitering events through a free API
  (registration needed; check their terms before redistributing).
- EMODnet Human Activities: vessel density GeoTIFFs for European seas, in hours per km² per
  month on a 1 km grid in EPSG:3035, 2017 onwards, CC BY 4.0. Useful as a base rate to compare
  a local density raster against.
