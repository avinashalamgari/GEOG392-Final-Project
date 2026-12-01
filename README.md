[README.md](https://github.com/user-attachments/files/35645753/README.md)
# Terrain as Intelligence
An open-source ArcPy Python toolbox for mapping vehicle mobility in the Suwałki Gap.
GEOG 392 GIS Programming, Texas A&M University, Fall 2026

## What it does
Pick a start point and a destination. The toolbox rates the terrain as easy, hard,
or blocked, then finds the best route and the bridges (chokepoints) it depends on.
Scenario: NATO forces moving from Suwałki, Poland to Marijampolė, Lithuania.

## Team
| Role | Name |
|---|---|
| Data Organization | Domenic & Avinash |
| Elevation data | Caleb |
| Land cover data | Matthew |
| Roads & water data | Guillermo & Cole |
| Tool 1 coder | Avinash |
| Tool 2 coder | Domenic |
| Cartographer | Tej & Jed |
| Presentation | All |

## Data rules (everyone follows these)
| Rule | Value |
|---|---|
| Projection | ETRS89 / LAEA Europe, EPSG:3035 |
| Cell size | 30 m |
| Study area | 22.40°E to 23.90°E, 53.85°N to 54.60°N |
| Rasters | GeoTIFF (.tif) |
| Vectors | Zipped shapefiles, one .zip per layer |

## Prepped data (folder: 02 Prepped Data)
| File | What it is | Key fields / values |
|---|---|---|
| dem_30m.tif | Elevation | Meters |
| landcover_30m.tif | Land cover | 10 forest, 20 shrub, 30 grass, 40 crop, 50 built-up, 60 bare, 80 water, 90 wetland |
| roads.zip | Roads and bridges | fclass, bridge ("T" or "F") |
| waterways.zip | Rivers and streams (lines) | fclass |
| water_areas.zip | Lakes and ponds (polygons) | fclass |
| study_area.zip | Study area box | |
| start_end.zip | Route points | name = "Start" (Suwałki) or "End" (Marijampolė) |

## Tools (SuwalkiMobility.pyt)
**Tool 1: Build Mobility Map**
- In: dem_30m, landcover_30m, roads, waterways, water_areas
- Out: mobility.tif (1 = easy, 2 = hard, 3 = blocked)
- Rules: slope under 15% easy, 15-30% hard, over 30% blocked; cropland,
  grassland, bare easy; forest, shrub, built-up hard; water and wetland blocked.
  Worst rating wins, except roads (including bridges) are always easy.

**Tool 2: Find Best Route**
- In: mobility.tif, start_end
- Costs: easy = 1, hard = 5, blocked = 50
- Out: best_route (line), chokepoints (bridges within 50 m of the route)

## Outputs (folder: 04 Tool Outputs)
mobility.tif, best_route, chokepoints

## Data sources
- Copernicus DEM GLO-30, European Space Agency
- ESA WorldCover 10 m 2021 v200 (Zanaga et al., 2022)
- OpenStreetMap contributors, via Geofabrik

## Status tracker
| Item | Owner | Done |
|---|---|---|
| dem_30m.tif | | ☐ |
| landcover_30m.tif | | ☐ |
| roads / waterways / water_areas | | ☐ |
| study_area / start_end | | ☐ |
| Tool 1 | | ☐ |
| Tool 2 | | ☐ |
| Maps | | ☐ |
| Slides | | ☐ |

## AI use
We used AI tools (Claude and Codex) to brainstorm our approach and to review and debug code that our team wrote. All code was written and tested by our team, in line with the GEOG 392 AI policy.
