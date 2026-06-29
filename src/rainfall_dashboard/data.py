from __future__ import annotations

import hashlib
import tempfile
import urllib.request
import zipfile
from pathlib import Path
from typing import Iterable
from urllib.parse import unquote, urlparse

import geopandas as gpd
import numpy as np
import regionmask
import xarray as xr


DEFAULT_NETCDF_PATH = Path(r"D:\data\netCDF4_landelijk data\Suriname_daily_rainfall1982_2025.nc")
DEFAULT_SHAPEFILE_PATH = Path(
    r"C:\Users\rites\OneDrive\Desktop\shapefiles\DistrictenSHP\DistriktenSuriname.shp"
)
CACHE_DIR = Path(tempfile.gettempdir()) / "suriname_rainfall_dashboard"


def open_rainfall_dataset(path: str | Path) -> xr.Dataset:
    """Open a CHIRPS-like NetCDF dataset without loading all values into memory."""
    return xr.open_dataset(Path(path))


def download_to_cache(url: str, suffix: str | None = None) -> Path:
    """Download a URL once to a local cache path and return that path."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    normalized_url = normalize_github_url(url)
    parsed = urlparse(normalized_url)
    name = Path(unquote(parsed.path)).name
    if not name:
        name = "download"
    if suffix and not name.lower().endswith(suffix.lower()):
        name = f"{name}{suffix}"

    digest = hashlib.sha256(normalized_url.encode("utf-8")).hexdigest()[:16]
    target = CACHE_DIR / f"{digest}_{name}"
    if target.exists() and target.stat().st_size > 0:
        return target

    with urllib.request.urlopen(normalized_url) as response, target.open("wb") as output:
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            output.write(chunk)
    return target


def normalize_github_url(url: str) -> str:
    """Convert common GitHub browser file URLs to raw URLs."""
    parsed = urlparse(url.strip())
    if parsed.netloc.lower() != "github.com":
        return url.strip()

    parts = parsed.path.strip("/").split("/")
    if len(parts) >= 5 and parts[2] == "blob":
        owner, repo, _, branch = parts[:4]
        path = "/".join(parts[4:])
        return f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/{path}"
    return url.strip()


def infer_dataset_fields(ds: xr.Dataset) -> dict[str, str]:
    dims_and_coords = set(ds.dims) | set(ds.coords)

    time_name = _first_present(dims_and_coords, ["time", "date", "datetime"])
    lat_name = _first_present(dims_and_coords, ["lat", "latitude", "y"])
    lon_name = _first_present(dims_and_coords, ["lon", "longitude", "x"])

    if not time_name or not lat_name or not lon_name:
        raise ValueError("Kon tijd-, latitude- of longitude-veld niet automatisch vinden.")

    rain_candidates = [
        "precip",
        "precipitation",
        "rain",
        "rainfall",
        "pr",
        "chirps",
    ]
    variable_name = None
    for name in rain_candidates:
        if name in ds.data_vars:
            variable_name = name
            break

    if variable_name is None:
        numeric_vars = [
            name
            for name, da in ds.data_vars.items()
            if np.issubdtype(da.dtype, np.number) and {time_name, lat_name, lon_name}.issubset(da.dims)
        ]
        if not numeric_vars:
            raise ValueError("Kon geen numerieke neerslagvariabele met tijd/lat/lon dimensies vinden.")
        variable_name = numeric_vars[0]

    return {
        "time": time_name,
        "lat": lat_name,
        "lon": lon_name,
        "rainfall": variable_name,
    }


def read_districts(path: str | Path) -> gpd.GeoDataFrame:
    gdf = gpd.read_file(Path(path))
    if gdf.empty:
        raise ValueError("De shapefile bevat geen geometrieen.")
    if gdf.crs is None:
        gdf = gdf.set_crs("EPSG:4326", allow_override=True)
    return gdf.to_crs("EPSG:4326")


def district_name_column(gdf: gpd.GeoDataFrame) -> str:
    preferred = ["district", "distrikt", "name", "naam", "district_n", "districten"]
    lower_map = {col.lower(): col for col in gdf.columns if col != "geometry"}
    for key in preferred:
        if key in lower_map:
            return lower_map[key]

    object_cols = [col for col in gdf.columns if col != "geometry" and gdf[col].dtype == object]
    return object_cols[0] if object_cols else gdf.columns[0]


def materialize_uploaded_shapefile(uploaded_files: Iterable) -> Path | None:
    """Save uploaded shapefile parts or a zip to a temp directory and return the .shp path."""
    files = list(uploaded_files or [])
    if not files:
        return None

    temp_dir = Path(tempfile.mkdtemp(prefix="suriname_shp_"))

    if len(files) == 1 and files[0].name.lower().endswith(".zip"):
        zip_path = temp_dir / files[0].name
        zip_path.write_bytes(files[0].getvalue())
        with zipfile.ZipFile(zip_path) as archive:
            archive.extractall(temp_dir)
    else:
        for file in files:
            (temp_dir / file.name).write_bytes(file.getvalue())

    shp_files = list(temp_dir.rglob("*.shp"))
    return shp_files[0] if shp_files else None


def materialize_remote_shapefile(url: str) -> Path | None:
    """Download a zipped shapefile from a URL and return the extracted .shp path."""
    if not url:
        return None

    archive_path = download_to_cache(url)
    if archive_path.suffix.lower() != ".zip":
        return archive_path if archive_path.suffix.lower() == ".shp" else None

    extract_dir = CACHE_DIR / archive_path.stem
    extract_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive_path) as archive:
        archive.extractall(extract_dir)
    shp_files = list(extract_dir.rglob("*.shp"))
    return shp_files[0] if shp_files else None


def area_mean_daily_series(
    ds: xr.Dataset,
    fields: dict[str, str],
    districts: gpd.GeoDataFrame | None,
    district_label: str | None,
    district_col: str | None,
) -> xr.DataArray:
    """Return a daily area-mean rainfall series for all data or a selected district."""
    time_name = fields["time"]
    lat_name = fields["lat"]
    lon_name = fields["lon"]
    rain_name = fields["rainfall"]

    da = ds[rain_name].sortby(time_name)

    if districts is not None and district_label and district_label != "Heel Suriname":
        selected = districts[districts[district_col].astype(str) == str(district_label)]
        if selected.empty:
            raise ValueError(f"District niet gevonden: {district_label}")
        geometry_gdf = selected
    else:
        geometry_gdf = districts

    if geometry_gdf is not None and not geometry_gdf.empty:
        minx, miny, maxx, maxy = geometry_gdf.total_bounds
        lat_values = da[lat_name]
        lon_values = da[lon_name]
        lat_ascending = float(lat_values.values[0]) < float(lat_values.values[-1])
        lon_ascending = float(lon_values.values[0]) < float(lon_values.values[-1])
        lat_slice = slice(miny, maxy) if lat_ascending else slice(maxy, miny)
        lon_slice = slice(minx, maxx) if lon_ascending else slice(maxx, minx)
        da = da.sel({lat_name: lat_slice, lon_name: lon_slice})

        mask = regionmask.mask_geopandas(geometry_gdf, da[lon_name], da[lat_name])
        da = da.where(mask.notnull())

    weights = np.cos(np.deg2rad(da[lat_name]))
    spatial_dims = [dim for dim in [lat_name, lon_name] if dim in da.dims]
    if spatial_dims:
        da = da.weighted(weights).mean(dim=spatial_dims, skipna=True)

    return da.rename("rainfall_mm_day")


def _first_present(names: set[str], candidates: list[str]) -> str | None:
    lower_map = {name.lower(): name for name in names}
    for candidate in candidates:
        if candidate in lower_map:
            return lower_map[candidate]
    return None
