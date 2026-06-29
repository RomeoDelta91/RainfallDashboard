from __future__ import annotations

import geopandas as gpd


def district_leaflet_map(gdf: gpd.GeoDataFrame, name_column: str, selected_name: str | None = None):
    import folium

    map_gdf = gdf.to_crs("EPSG:4326")
    minx, miny, maxx, maxy = map_gdf.total_bounds
    center = [(miny + maxy) / 2, (minx + maxx) / 2]
    fmap = folium.Map(location=center, zoom_start=7, tiles="CartoDB positron", control_scale=True)

    def style(feature):
        name = str(feature["properties"].get(name_column, ""))
        selected = selected_name not in (None, "Heel Suriname") and name == str(selected_name)
        return {
            "fillColor": "#ff4b4b" if selected else "#2b8cbe",
            "color": "#ffffff" if selected else "#225ea8",
            "weight": 3 if selected else 1.5,
            "fillOpacity": 0.55 if selected else 0.22,
        }

    folium.GeoJson(
        map_gdf,
        name="Districten",
        style_function=style,
        highlight_function=lambda _: {"weight": 4, "fillOpacity": 0.65},
        tooltip=folium.GeoJsonTooltip(fields=[name_column], aliases=["District"]),
    ).add_to(fmap)

    fmap.fit_bounds([[miny, minx], [maxy, maxx]])
    folium.LayerControl(collapsed=True).add_to(fmap)
    return fmap
