from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go


def rain_duration_figure(df: pd.DataFrame, title: str) -> go.Figure:
    fig = go.Figure()
    for period, group in df.groupby("return_period_years"):
        fig.add_trace(
            go.Scatter(
                x=group["duration_hours"],
                y=group["depth_mm"],
                mode="lines+markers",
                name=f"T{period}",
            )
        )
    fig.update_layout(
        title=title,
        xaxis_title="Duur (uur)",
        yaxis_title="Neerslagdiepte (mm)",
        legend_title="Terugkeertijd",
        template="plotly_white",
    )
    return fig


def idf_figure(df: pd.DataFrame, title: str) -> go.Figure:
    fig = go.Figure()
    for period, group in df.groupby("return_period_years"):
        fig.add_trace(
            go.Scatter(
                x=group["duration_hours"],
                y=group["intensity_mm_h"],
                mode="lines+markers",
                name=f"T{period}",
            )
        )
    fig.update_layout(
        title=title,
        xaxis_title="Duur (uur)",
        yaxis_title="Intensiteit (mm/uur)",
        legend_title="Terugkeertijd",
        template="plotly_white",
    )
    return fig


def gev_cdf_figure(fits: list, title: str) -> go.Figure:
    fig = go.Figure()
    for fit in fits:
        fig.add_trace(
            go.Scatter(
                x=fit.empirical["rainfall_mm"],
                y=fit.empirical["cdf"],
                mode="markers",
                name=f"{fit.duration_days}d empirisch",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=fit.fitted["rainfall_mm"],
                y=fit.fitted["cdf"],
                mode="lines",
                name=f"{fit.duration_days}d GEV",
            )
        )
    fig.update_layout(
        title=title,
        xaxis_title="Jaarmaximum neerslagsom (mm)",
        yaxis_title="CDF",
        template="plotly_white",
    )
    return fig


def forecast_figure(monthly: pd.DataFrame, title: str) -> go.Figure:
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=monthly["date"],
            y=monthly["upper_mm"],
            mode="lines",
            line=dict(width=0),
            showlegend=False,
            hoverinfo="skip",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=monthly["date"],
            y=monthly["lower_mm"],
            mode="lines",
            fill="tonexty",
            fillcolor="rgba(49, 130, 189, 0.18)",
            line=dict(width=0),
            name="95% interval",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=monthly["date"],
            y=monthly["forecast_mm"],
            mode="lines+markers",
            name="Forecast",
            line=dict(color="#1f77b4"),
        )
    )
    fig.update_layout(
        title=title,
        xaxis_title="Datum",
        yaxis_title="Maandtotaal neerslag (mm)",
        template="plotly_white",
    )
    return fig


def png_bytes(fig: go.Figure) -> bytes | None:
    try:
        return fig.to_image(format="png", scale=2)
    except Exception:
        return None
