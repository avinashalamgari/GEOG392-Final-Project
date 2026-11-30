# -*- coding: utf-8 -*-
"""
SuwalkiMobility.pyt
Terrain as Intelligence | GEOG 392 GIS Programming | Texas A&M | Fall 2026

Tool 1: Build Mobility Map
Rates every cell of the study area for vehicle movement:
    1 = easy     (unrestricted)
    2 = hard     (restricted)
    3 = blocked  (severely restricted)

How it decides:
    Slope       under 15% easy, 15-30% hard, over 30% blocked (adjustable)
    Land cover  crop/grass/bare easy; forest/shrub/built-up hard; water/wetland blocked
    Water       OSM rivers and lakes are blocked
    Roads       OSM roads (including bridges) are always easy
Rule: the worst rating wins, except roads, which always win.

Inputs follow the team README (EPSG:3035, 30 m cells).
Tool 2 (Find Best Route) gets added to this same file later:
paste its class at the bottom and add it to self.tools below.
"""
import os

import arcpy


# ESA WorldCover 2021 class code -> mobility class (1 easy, 2 hard, 3 blocked)
LANDCOVER_REMAP = [
    [10, 2],   # Tree cover
    [20, 2],   # Shrubland
    [30, 1],   # Grassland
    [40, 1],   # Cropland
    [50, 2],   # Built-up
    [60, 1],   # Bare / sparse vegetation
    [70, 3],   # Snow and ice
    [80, 3],   # Permanent water bodies
    [90, 3],   # Herbaceous wetland
    [95, 3],   # Mangroves
    [100, 1],  # Moss and lichen
]

# OSM road types that are not usable by vehicles (left out of the road layer)
NON_VEHICLE_ROADS = ("footway", "path", "cycleway", "steps", "bridleway", "pedestrian")

MOBILITY_LABELS = {1: "Easy (unrestricted)", 2: "Hard (restricted)", 3: "Blocked (severely restricted)"}


class Toolbox(object):
    def __init__(self):
        """The toolbox name comes from the .pyt file name."""
        self.label = "Suwalki Mobility"
        self.alias = "SuwalkiMobility"
        self.tools = [BuildMobilityMap]  # Tool 2 goes here later: [BuildMobilityMap, FindBestRoute]


class BuildMobilityMap(object):
    def __init__(self):
        self.label = "1. Build Mobility Map"
        self.description = (
            "Rates terrain as easy (1), hard (2), or blocked (3) for vehicles, "
            "using slope, land cover, water, and roads."
        )
        self.canRunInBackground = False

    # ------------------------------------------------------------------ #
    # Tool window
    # ------------------------------------------------------------------ #
    def getParameterInfo(self):
        dem = arcpy.Parameter(
            displayName="Elevation (dem_30m)",
            name="dem",
            datatype="GPRasterLayer",
            parameterType="Required",
            direction="Input",
        )
        landcover = arcpy.Parameter(
            displayName="Land cover (landcover_30m)",
            name="landcover",
            datatype="GPRasterLayer",
            parameterType="Required",
            direction="Input",
        )
        roads = arcpy.Parameter(
            displayName="Roads (roads)",
            name="roads",
            datatype="GPFeatureLayer",
            parameterType="Optional",
            direction="Input",
        )
        roads.filter.list = ["Polyline"]

        waterways = arcpy.Parameter(
            displayName="Rivers and streams (waterways)",
            name="waterways",
            datatype="GPFeatureLayer",
            parameterType="Optional",
            direction="Input",
        )
        waterways.filter.list = ["Polyline"]

        water_areas = arcpy.Parameter(
            displayName="Lakes and ponds (water_areas)",
            name="water_areas",
            datatype="GPFeatureLayer",
            parameterType="Optional",
            direction="Input",
        )
        water_areas.filter.list = ["Polygon"]

        slope_hard = arcpy.Parameter(
            displayName="Slope where movement gets HARD (%)",
            name="slope_hard",
            datatype="GPDouble",
            parameterType="Required",
            direction="Input",
        )
        slope_hard.value = 15

        slope_blocked = arcpy.Parameter(
            displayName="Slope where movement is BLOCKED (%)",
            name="slope_blocked",
            datatype="GPDouble",
            parameterType="Required",
            direction="Input",
        )
        slope_blocked.value = 30

        out_mobility = arcpy.Parameter(
            displayName="Output mobility map (e.g. mobility.tif)",
            name="out_mobility",
            datatype="DERasterDataset",
            parameterType="Required",
            direction="Output",
        )

        return [dem, landcover, roads, waterways, water_areas, slope_hard, slope_blocked, out_mobility]

    def isLicensed(self):
        """The tool needs the Spatial Analyst extension."""
        return arcpy.CheckExtension("Spatial") == "Available"

    def updateParameters(self, parameters):
        return

    def updateMessages(self, parameters):
        """Catch common mistakes before the tool runs."""
        dem = parameters[0]
        if dem.value and not dem.hasError():
            try:
                sr = arcpy.Describe(dem.valueAsText).spatialReference
                if sr.type == "Geographic":
                    dem.setWarningMessage(
                        "This DEM is in degrees. Project it to EPSG:3035 (meters) first, "
                        "or the slope values will be wrong."
                    )
            except Exception:
                pass

        hard, blocked = parameters[5], parameters[6]
        if hard.value is not None and blocked.value is not None and hard.value >= blocked.value:
            blocked.setErrorMessage("The BLOCKED slope must be bigger than the HARD slope.")
        return

    # ------------------------------------------------------------------ #
    # The actual work
    # ------------------------------------------------------------------ #
    def execute(self, parameters, messages):
        from arcpy.sa import Con, CellStatistics, Int, IsNull, Raster, Reclassify, RemapValue, Slope

        arcpy.CheckOutExtension("Spatial")
        arcpy.env.overwriteOutput = True

        dem_path = _source_path(parameters[0])
        lc_path = _source_path(parameters[1])
        roads_path = _source_path(parameters[2])
        waterways_path = _source_path(parameters[3])
        water_areas_path = _source_path(parameters[4])
        slope_hard = float(parameters[5].value)
        slope_blocked = float(parameters[6].value)
        out_path = parameters[7].valueAsText

        # Line every layer up with the DEM: same cells, same extent, same projection
        dem_desc = arcpy.Describe(dem_path)
        cell = dem_desc.meanCellWidth
        arcpy.env.snapRaster = dem_path
        arcpy.env.cellSize = dem_path
        arcpy.env.extent = dem_path
        arcpy.env.outputCoordinateSystem = dem_desc.spatialReference
        scratch = arcpy.env.scratchFolder

        arcpy.AddMessage("DEM cell size: {:.1f} {}".format(cell, dem_desc.spatialReference.linearUnitName or "units"))
        arcpy.SetProgressor("step", "Building mobility map...", 0, 6, 1)

        # Step 1: slope -> 1 / 2 / 3
        _step("Step 1 of 6: rating slopes")
        slope = Slope(dem_path, "PERCENT_RISE")
        slope_cls = Con(slope < slope_hard, 1, Con(slope < slope_blocked, 2, 3))
        ratings = [slope_cls]

        # Step 2: land cover -> 1 / 2 / 3
        _step("Step 2 of 6: rating land cover")
        lc_cls = Reclassify(lc_path, "Value", RemapValue(LANDCOVER_REMAP), "NODATA")
        ratings.append(lc_cls)

        # Step 3: rivers and lakes -> blocked
        _step("Step 3 of 6: adding rivers and lakes")
        if waterways_path:
            river_r = _rasterize(waterways_path, os.path.join(scratch, "rivers_r.tif"), cell, "line")
            ratings.append(Con(IsNull(river_r), 1, 3))
        else:
            arcpy.AddWarning("No rivers layer given; skipping it.")
        if water_areas_path:
            lake_r = _rasterize(water_areas_path, os.path.join(scratch, "lakes_r.tif"), cell, "polygon")
            ratings.append(Con(IsNull(lake_r), 1, 3))
        else:
            arcpy.AddWarning("No lakes layer given; skipping it.")

        # Step 4: worst rating wins
        _step("Step 4 of 6: combining layers (worst rating wins)")
        mobility = CellStatistics(ratings, "MAXIMUM", "DATA")

        # Step 5: roads always win (this is how bridges cross rivers)
        _step("Step 5 of 6: adding roads and bridges")
        if roads_path:
            road_layer = _vehicle_roads(roads_path)
            road_r = _rasterize(road_layer, os.path.join(scratch, "roads_r.tif"), cell, "line")
            mobility = Con(IsNull(road_r), mobility, 1)
        else:
            arcpy.AddWarning("No roads layer given; roads and bridges are not included.")

        # Step 6: save and report
        _step("Step 6 of 6: saving and summarizing")
        mobility = Int(mobility)
        mobility.save(out_path)
        _add_labels(out_path)
        _report(out_path)

        arcpy.ResetProgressor()
        arcpy.CheckInExtension("Spatial")
        arcpy.AddMessage("Done. Mobility map saved to: " + out_path)
        return

    def postExecute(self, parameters):
        return


# ---------------------------------------------------------------------- #
# Helper functions
# ---------------------------------------------------------------------- #
def _source_path(param):
    """Turn a layer or path from the tool window into a real file path (or None)."""
    if param.value is None:
        return None
    try:
        return arcpy.Describe(param.valueAsText).catalogPath
    except Exception:
        return param.valueAsText


def _step(label):
    arcpy.SetProgressorLabel(label)
    arcpy.AddMessage(label)
    arcpy.SetProgressorPosition()


def _rasterize(features, out_path, cell, geom):
    """Burn lines or polygons into a raster lined up with the DEM."""
    oid = arcpy.Describe(features).OIDFieldName
    if geom == "line":
        arcpy.conversion.PolylineToRaster(features, oid, out_path, "MAXIMUM_LENGTH", "NONE", cell)
    else:
        arcpy.conversion.PolygonToRaster(features, oid, out_path, "CELL_CENTER", "NONE", cell)
    from arcpy.sa import Raster
    return Raster(out_path)


def _vehicle_roads(roads_path):
    """Keep only roads vehicles can drive on (drops footpaths, cycleways, etc.)."""
    fields = [f.name.lower() for f in arcpy.ListFields(roads_path)]
    if "fclass" not in fields:
        arcpy.AddWarning("Roads layer has no 'fclass' field; using every road.")
        return roads_path
    fld = arcpy.AddFieldDelimiters(roads_path, "fclass")
    where = "{} NOT IN ({})".format(fld, ", ".join("'{}'".format(r) for r in NON_VEHICLE_ROADS))
    layer = "vehicle_roads_lyr"
    if arcpy.Exists(layer):
        arcpy.management.Delete(layer)
    arcpy.management.MakeFeatureLayer(roads_path, layer, where)
    arcpy.AddMessage("Using {} vehicle road segments.".format(arcpy.management.GetCount(layer)[0]))
    return layer


def _add_labels(raster_path):
    """Add a readable 'Mobility' label to the raster table (nice for legends)."""
    try:
        arcpy.management.BuildRasterAttributeTable(raster_path, "Overwrite")
        arcpy.management.AddField(raster_path, "Mobility", "TEXT", field_length=40)
        with arcpy.da.UpdateCursor(raster_path, ["Value", "Mobility"]) as cur:
            for row in cur:
                row[1] = MOBILITY_LABELS.get(int(row[0]), "")
                cur.updateRow(row)
    except Exception as e:
        arcpy.AddWarning("Could not add labels to the raster table ({}). The map is still fine.".format(e))


def _report(raster_path):
    """Print how much of the area is easy, hard, and blocked (great for the 'What we found' slide)."""
    try:
        counts = {}
        with arcpy.da.SearchCursor(raster_path, ["Value", "Count"]) as cur:
            for value, count in cur:
                counts[int(value)] = count
        total = float(sum(counts.values())) or 1.0
        arcpy.AddMessage("----- Results -----")
        for v in (1, 2, 3):
            arcpy.AddMessage("{:<32} {:>6.1f}% of the area".format(MOBILITY_LABELS[v], 100.0 * counts.get(v, 0) / total))
    except Exception as e:
        arcpy.AddWarning("Could not summarize results ({}).".format(e))
