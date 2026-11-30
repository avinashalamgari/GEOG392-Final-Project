"""ArcGIS Pro Python toolbox for GEOG 392 input checks."""

import arcpy


class Toolbox:
    def __init__(self):
        self.label = "GEOG 392 Mobility"
        self.alias = "suwalkimobility"
        self.tools = [ValidateInputs]


class ValidateInputs:
    def __init__(self):
        self.label = "Validate Raster and Points"
        self.description = (
            "Check that two single-point inputs use the same coordinate system "
            "as the raster and fall within its extent."
        )

    def getParameterInfo(self):
        raster = arcpy.Parameter(
            displayName="Input Raster",
            name="input_raster",
            datatype="GPRasterLayer",
            parameterType="Required",
            direction="Input",
        )
        start = arcpy.Parameter(
            displayName="Start Point",
            name="start_point",
            datatype="GPFeatureLayer",
            parameterType="Required",
            direction="Input",
        )
        end = arcpy.Parameter(
            displayName="End Point",
            name="end_point",
            datatype="GPFeatureLayer",
            parameterType="Required",
            direction="Input",
        )
        start.filter.list = ["Point"]
        end.filter.list = ["Point"]
        valid = arcpy.Parameter(
            displayName="Inputs Valid",
            name="inputs_valid",
            datatype="GPBoolean",
            parameterType="Derived",
            direction="Output",
        )
        return [raster, start, end, valid]

    def execute(self, parameters, messages):
        raster, start, end, valid = parameters
        raster_description = arcpy.Describe(raster.value)
        spatial_reference = raster_description.spatialReference
        if spatial_reference.type == "Unknown":
            messages.addErrorMessage("The raster has an unknown coordinate system.")
            raise arcpy.ExecuteError

        for parameter in (start, end):
            error = self._point_error(
                parameter.value, spatial_reference, raster_description.extent
            )
            if error:
                messages.addErrorMessage(f"{parameter.displayName}: {error}")
                raise arcpy.ExecuteError

        valid.value = True
        messages.addMessage(
            f"Both points fall within the raster extent and use {spatial_reference.name}."
        )

    @staticmethod
    def _point_error(layer, spatial_reference, extent):
        description = arcpy.Describe(layer)
        if description.spatialReference != spatial_reference:
            return f"Use the same coordinate system as the raster ({spatial_reference.name})."

        with arcpy.da.SearchCursor(layer, ["SHAPE@"]) as rows:
            row = next(rows, None)
            if row is None or next(rows, None) is not None:
                return "Provide exactly one point feature."

        geometry = row[0]
        point = geometry.firstPoint if geometry else None
        if point is None:
            return "The feature has empty point geometry."
        if not (extent.XMin <= point.X <= extent.XMax and extent.YMin <= point.Y <= extent.YMax):
            return "The point falls outside the raster extent."
        return None
