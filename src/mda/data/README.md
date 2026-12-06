# Basemap data (real, public domain)

| File | Natural Earth layer(s) | Features | Size |
|---|---|---|---|
| `gulf_of_finland_land_ne10m.geojson` | `ne_10m_land` + `ne_10m_minor_islands` | land polygons (column `ne_layer` says which layer) | ~46 KB |
| `gulf_of_finland_coastline_ne10m.geojson` | `ne_10m_coastline` | coastline lines | ~27 KB |

- Source: Natural Earth 1:10m physical vectors, GeoJSON from
  https://github.com/nvkelso/natural-earth-vector (`geojson/` folder, master branch, VERSION
  5.2.0-pre, commit `ca96624`), downloaded 5 December 2026.
- Licence: public domain. Natural Earth asks for no permission or credit; the suggested credit
  is "Made with Natural Earth. Free vector and raster map data @ naturalearthdata.com."
- Processing: clipped to longitude 22.3 to 27.7 E, latitude 59.1 to 60.7 N with
  `geopandas.clip`, coordinates rounded to 5 decimals (about 1 m), EPSG:4326.
- Limits: 1:10m means the coast is generalised to roughly a kilometre. Many small islands of
  the Finnish and Estonian archipelagos are missing and harbours are not resolved. Use it for
  regional overview maps, not for navigation or for deciding whether a position is in a port.

Loaded by `mda.basemap.land()` and `mda.basemap.coastline()`.
