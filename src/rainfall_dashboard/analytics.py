from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.stats import genextreme


RETURN_PERIODS = [1, 2, 5, 10, 25, 50, 100]
ROLLING_DAY_SUMS = [1, 2, 3, 7]


@dataclass(frozen=True)
class GevFit:
    duration_days: int
    params: tuple[float, float, float]
    empirical: pd.DataFrame
    fitted: pd.DataFrame


def to_daily_series(data_array) -> pd.Series:
    series = data_array.to_series()
    series.index = pd.to_datetime(series.index)
    series = series.sort_index()
    series = series.astype(float).replace([np.inf, -np.inf], np.nan).dropna()
    return series


def annual_maxima(series: pd.Series, duration_days: int) -> pd.Series:
    rolled = series.rolling(duration_days, min_periods=duration_days).sum()
    maxima = rolled.resample("YE").max().dropna()
    maxima.index = maxima.index.year
    maxima.name = f"{duration_days}d_annual_max_mm"
    return maxima


def fit_gev_for_duration(series: pd.Series, duration_days: int) -> GevFit:
    maxima = annual_maxima(series, duration_days)
    values = maxima.to_numpy(dtype=float)
    values = values[np.isfinite(values)]
    if len(values) < 8:
        raise ValueError(f"Minimaal 8 jaarmaxima nodig voor {duration_days}-daagse GEV-fit.")

    params = genextreme.fit(values)
    sorted_values = np.sort(values)
    plotting_position = np.arange(1, len(sorted_values) + 1) / (len(sorted_values) + 1)
    empirical = pd.DataFrame({"rainfall_mm": sorted_values, "cdf": plotting_position})

    x_min = max(0.0, np.nanmin(values) * 0.8)
    x_max = np.nanmax(values) * 1.25
    x = np.linspace(x_min, x_max, 250)
    fitted = pd.DataFrame({"rainfall_mm": x, "cdf": genextreme.cdf(x, *params)})
    return GevFit(duration_days=duration_days, params=params, empirical=empirical, fitted=fitted)


def gev_return_depths(series: pd.Series, duration_days: int = 1) -> pd.DataFrame:
    maxima = annual_maxima(series, duration_days)
    values = maxima.to_numpy(dtype=float)
    values = values[np.isfinite(values)]
    if len(values) < 8:
        raise ValueError("Minimaal 8 jaarmaxima nodig voor return-level berekening.")

    params = genextreme.fit(values)
    min_probability = 1 / (len(values) + 1)
    rows = []
    for period in RETURN_PERIODS:
        probability = 1 - (1 / period) if period > 1 else min_probability
        rows.append(
            {
                "return_period_years": period,
                "probability": probability,
                "depth_24h_mm": float(max(0.0, genextreme.ppf(probability, *params))),
            }
        )
    return pd.DataFrame(rows)


def downscale_24h_depths(return_depths: pd.DataFrame, exponent: float) -> pd.DataFrame:
    durations = np.arange(1, 25, dtype=float)
    rows = []
    for _, row in return_depths.iterrows():
        for duration in durations:
            depth = row["depth_24h_mm"] * (duration / 24.0) ** exponent
            rows.append(
                {
                    "return_period_years": int(row["return_period_years"]),
                    "duration_hours": int(duration),
                    "depth_mm": float(depth),
                    "intensity_mm_h": float(depth / duration),
                }
            )
    return pd.DataFrame(rows)


def fit_forecast(
    series: pd.Series,
    model_kind: str,
    years: int = 5,
    arima_order: tuple[int, int, int] = (1, 1, 1),
    seasonal_order: tuple[int, int, int, int] = (1, 1, 1, 12),
) -> tuple[pd.DataFrame, pd.DataFrame]:
    from statsmodels.tsa.arima.model import ARIMA
    from statsmodels.tsa.statespace.sarimax import SARIMAX

    monthly = series.resample("MS").sum().asfreq("MS")
    monthly = monthly.interpolate(limit_direction="both")
    if len(monthly) < 36:
        raise ValueError("Minimaal 36 maandwaarden nodig voor ARIMA/SARIMA forecast.")

    steps = years * 12
    if model_kind.upper() == "SARIMA":
        model = SARIMAX(
            monthly,
            order=arima_order,
            seasonal_order=seasonal_order,
            enforce_stationarity=False,
            enforce_invertibility=False,
        )
    else:
        model = ARIMA(monthly, order=arima_order)

    result = model.fit()
    forecast_result = result.get_forecast(steps=steps)
    mean = forecast_result.predicted_mean.clip(lower=0)
    conf = forecast_result.conf_int().clip(lower=0)
    conf.columns = ["lower_mm", "upper_mm"]

    monthly_forecast = pd.DataFrame(
        {
            "date": mean.index,
            "forecast_mm": mean.to_numpy(dtype=float),
            "lower_mm": conf["lower_mm"].to_numpy(dtype=float),
            "upper_mm": conf["upper_mm"].to_numpy(dtype=float),
        }
    )
    annual_forecast = (
        monthly_forecast.set_index("date")[["forecast_mm", "lower_mm", "upper_mm"]]
        .resample("YE")
        .sum()
        .reset_index()
    )
    annual_forecast["year"] = annual_forecast["date"].dt.year
    return monthly_forecast, annual_forecast
