from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from rainfall_dashboard.analytics import (  # noqa: E402
    ROLLING_DAY_SUMS,
    downscale_24h_depths,
    fit_forecast,
    fit_gev_for_duration,
    gev_return_depths,
    to_daily_series,
)
from rainfall_dashboard.data import (  # noqa: E402
    DEFAULT_NETCDF_PATH,
    DEFAULT_SHAPEFILE_PATH,
    area_mean_daily_series,
    district_name_column,
    download_to_cache,
    infer_dataset_fields,
    materialize_remote_shapefile,
    materialize_uploaded_shapefile,
    open_rainfall_dataset,
    read_districts,
)
from rainfall_dashboard.map_view import district_leaflet_map  # noqa: E402
from rainfall_dashboard.plotting import (  # noqa: E402
    forecast_figure,
    gev_cdf_figure,
    idf_figure,
    png_bytes,
    rain_duration_figure,
)


st.set_page_config(page_title="Suriname Rainfall Dashboard", layout="wide")


@st.cache_resource(show_spinner=False)
def load_dataset(path: str):
    return open_rainfall_dataset(path)


@st.cache_data(show_spinner=False)
def load_districts(path: str):
    return read_districts(path)


@st.cache_data(show_spinner=True)
def compute_daily_series(path: str, shp_path: str | None, district: str | None):
    ds = load_dataset(path)
    fields = infer_dataset_fields(ds)
    districts = load_districts(shp_path) if shp_path else None
    district_col = district_name_column(districts) if districts is not None else None
    da = area_mean_daily_series(ds, fields, districts, district, district_col)
    return to_daily_series(da), fields


def download_png_button(fig, label: str, filename: str):
    image = png_bytes(fig)
    if image is None:
        st.caption("PNG-export vereist het pakket `kaleido`. Installeer de requirements en probeer opnieuw.")
        return
    st.download_button(label, image, file_name=filename, mime="image/png")


with st.sidebar:
    st.header("Data")
    netcdf_mode = st.radio("NetCDF", ["Lokaal pad", "URL"], horizontal=True)
    if netcdf_mode == "URL":
        netcdf_url = st.text_input("NetCDF URL", placeholder="https://github.com/.../releases/download/.../data.nc")
        netcdf_path = str(download_to_cache(netcdf_url, suffix=".nc")) if netcdf_url else ""
    else:
        netcdf_path = st.text_input("NetCDF pad", value=str(DEFAULT_NETCDF_PATH))

    shapefile_mode = st.radio("Shapefile", ["Lokaal pad", "Upload", "URL zip"], horizontal=True)
    uploaded_shape_path = None
    if shapefile_mode == "Upload":
        uploads = st.file_uploader(
            "Upload .zip of .shp/.dbf/.shx/.prj samen",
            accept_multiple_files=True,
            type=["zip", "shp", "dbf", "shx", "prj"],
        )
        uploaded_shape_path = materialize_uploaded_shapefile(uploads)
        shapefile_path = str(uploaded_shape_path) if uploaded_shape_path else ""
    elif shapefile_mode == "URL zip":
        shapefile_url = st.text_input("Shapefile zip URL", placeholder="https://raw.githubusercontent.com/.../districts.zip")
        remote_shape_path = materialize_remote_shapefile(shapefile_url) if shapefile_url else None
        shapefile_path = str(remote_shape_path) if remote_shape_path else ""
    else:
        shapefile_path = st.text_input("Shapefile pad", value=str(DEFAULT_SHAPEFILE_PATH))

    st.header("Analyse")
    exponent = st.slider("Downscale exponent n", 0.20, 0.60, 0.33, 0.01)
    model_kind = st.selectbox("Forecast model", ["SARIMA", "ARIMA"])
    arima_order_text = st.text_input("ARIMA order (p,d,q)", "1,1,1")
    seasonal_order_text = st.text_input("SARIMA seasonal order (P,D,Q,s)", "1,1,1,12")

st.title("Suriname Rainfall Dashboard")

if not Path(netcdf_path).exists():
    st.error("NetCDF-bestand niet gevonden. Controleer het pad of vul een geldige URL in.")
    st.stop()

if shapefile_path and not Path(shapefile_path).exists():
    st.error("Shapefile niet gevonden. Controleer het pad, uploadbestand of de zip-URL.")
    st.stop()

districts = load_districts(shapefile_path) if shapefile_path else None
district_col = district_name_column(districts) if districts is not None else None
district_options = ["Heel Suriname"]
if districts is not None:
    district_options += sorted(districts[district_col].astype(str).unique().tolist())

top_cols = st.columns([1, 1, 1])
with top_cols[0]:
    district = st.selectbox("Gebied", district_options)
with top_cols[1]:
    rain_title = st.text_input("Titel regenduurlijnen", "Regenduurlijnen Suriname")
with top_cols[2]:
    idf_title = st.text_input("Titel IDF-curves", "IDF-curves Suriname")

if districts is not None:
    from streamlit_folium import st_folium

    st.subheader("Kaart")
    district_map = district_leaflet_map(districts, district_col, district)
    st_folium(district_map, use_container_width=True, height=460, returned_objects=[])
else:
    st.warning("Geen shapefile geladen. Upload een zip of gebruik een shapefile URL om de kaart en districtsselectie te tonen.")

title_cols = st.columns([1, 1])
with title_cols[0]:
    gev_title = st.text_input("Titel GEV-CDF", "GEV-CDF jaarmaxima voor 1, 2, 3 en 7 dagen")
with title_cols[1]:
    forecast_title = st.text_input("Titel forecast", "5 jaar neerslagforecast")

run = st.button("Analyse uitvoeren", type="primary")
if not run:
    st.info("Kies je gebied en klik op `Analyse uitvoeren`.")
    st.stop()

with st.spinner("Dagelijkse gebiedsgemiddelde neerslag wordt berekend..."):
    daily, fields = compute_daily_series(netcdf_path, shapefile_path or None, district)

st.subheader("Dataset")
metric_cols = st.columns(4)
metric_cols[0].metric("Start", daily.index.min().strftime("%Y-%m-%d"))
metric_cols[1].metric("Einde", daily.index.max().strftime("%Y-%m-%d"))
metric_cols[2].metric("Dagen", f"{len(daily):,}")
metric_cols[3].metric("Variabele", fields["rainfall"])

with st.spinner("Extreme waarden en downscaling worden berekend..."):
    return_depths = gev_return_depths(daily, duration_days=1)
    downscaled = downscale_24h_depths(return_depths, exponent)
    gev_fits = [fit_gev_for_duration(daily, duration) for duration in ROLLING_DAY_SUMS]

tab_duration, tab_idf, tab_gev, tab_forecast, tab_table = st.tabs(
    ["Regenduurlijnen", "IDF", "GEV-CDF", "Forecast", "Tabellen"]
)

with tab_duration:
    fig = rain_duration_figure(downscaled, rain_title)
    st.plotly_chart(fig, use_container_width=True)
    download_png_button(fig, "Download PNG", "regenduurlijnen.png")

with tab_idf:
    fig = idf_figure(downscaled, idf_title)
    st.plotly_chart(fig, use_container_width=True)
    download_png_button(fig, "Download PNG", "idf_curves.png")

with tab_gev:
    fig = gev_cdf_figure(gev_fits, gev_title)
    st.plotly_chart(fig, use_container_width=True)
    download_png_button(fig, "Download PNG", "gev_cdf.png")

with tab_forecast:
    try:
        arima_order = tuple(int(part.strip()) for part in arima_order_text.split(","))
        seasonal_order = tuple(int(part.strip()) for part in seasonal_order_text.split(","))
        if len(arima_order) != 3 or len(seasonal_order) != 4:
            raise ValueError
    except ValueError:
        st.error("Gebruik ARIMA `p,d,q` en SARIMA `P,D,Q,s`, bijvoorbeeld `1,1,1` en `1,1,1,12`.")
        st.stop()

    with st.spinner(f"{model_kind} forecast wordt gefit..."):
        monthly_forecast, annual_forecast = fit_forecast(
            daily,
            model_kind=model_kind,
            years=5,
            arima_order=arima_order,
            seasonal_order=seasonal_order,
        )
    fig = forecast_figure(monthly_forecast, forecast_title)
    st.plotly_chart(fig, use_container_width=True)
    download_png_button(fig, "Download PNG", "forecast.png")
    st.dataframe(annual_forecast[["year", "forecast_mm", "lower_mm", "upper_mm"]], use_container_width=True)

with tab_table:
    st.write("24-uurs return depths")
    st.dataframe(return_depths, use_container_width=True)
    st.write("Gedownschaalde 1-24 uur waarden")
    st.dataframe(downscaled, use_container_width=True)
    csv = downscaled.to_csv(index=False).encode("utf-8")
    st.download_button("Download downscaled CSV", csv, "downscaled_idf_regenduurlijnen.csv", "text/csv")
