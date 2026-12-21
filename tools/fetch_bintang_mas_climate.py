#!/usr/bin/env python3
"""Alterra Phase 3 — Fetch Real 5-Year Climate Profile for Bintang Mas, Rasau Jaya, Kalbar.

Queries Open-Meteo Historical Archive API (ERA5/reanalysis) at exact parcel centroid
(-0.2721116, 109.3026929, Asia/Pontianak WIB) for:
  - 5-year daily series (2021-01-01 to 2025-12-31)
  - 1-year hourly series (2025-01-01 to 2025-12-31)

Saves:
  - world/climate/bintang_mas_climate_profile.json
  - world/maps/bintang_mas_climate_seasons.png
"""

from __future__ import annotations

import json
import math
import time
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import requests

REPO_ROOT = Path(__file__).resolve().parent.parent
CLIMATE_DIR = REPO_ROOT / "world" / "climate"
MAPS_DIR = REPO_ROOT / "world" / "maps"
LAT = -0.2721116
LON = 109.3026929
TZ = "Asia/Pontianak"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"


def fetch_json(params: dict[str, Any], label: str) -> dict[str, Any]:
    last_err = None
    for attempt in range(3):
        try:
            resp = requests.get(ARCHIVE_URL, params=params, timeout=45, headers={"User-Agent": "AlterraClimate/1.0"})
            resp.raise_for_status()
            return resp.json()
        except Exception as exc:
            last_err = exc
            print(f"[CLIMATE] {label} attempt {attempt + 1} failed: {exc}")
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"Failed to fetch {label}: {last_err}")


def circular_mean_deg(angles_deg: list[float]) -> float:
    valid = [a for a in angles_deg if a is not None and math.isfinite(a)]
    if not valid:
        return 0.0
    sin_s = sum(math.sin(math.radians(a)) for a in valid)
    cos_s = sum(math.cos(math.radians(a)) for a in valid)
    return (math.degrees(math.atan2(sin_s, cos_s)) + 360.0) % 360.0


def safe_mean(vals: list[float], default: float = 0.0) -> float:
    clean = [float(v) for v in vals if v is not None and math.isfinite(v)]
    return float(np.mean(clean)) if clean else default


def main() -> None:
    CLIMATE_DIR.mkdir(parents=True, exist_ok=True)
    MAPS_DIR.mkdir(parents=True, exist_ok=True)

    print("[CLIMATE] Fetching 5-year daily archive (2021-2025) ...")
    daily_data = fetch_json(
        {
            "latitude": LAT,
            "longitude": LON,
            "start_date": "2021-01-01",
            "end_date": "2025-12-31",
            "timezone": TZ,
            "wind_speed_unit": "ms",
            "daily": ",".join([
                "temperature_2m_min",
                "temperature_2m_max",
                "temperature_2m_mean",
                "precipitation_sum",
                "rain_sum",
                "precipitation_hours",
                "wind_speed_10m_max",
                "wind_gusts_10m_max",
                "wind_direction_10m_dominant",
                "shortwave_radiation_sum",
                "et0_fao_evapotranspiration",
            ]),
        },
        "5yr_daily",
    )

    time.sleep(1.0)
    print("[CLIMATE] Fetching 1-year hourly archive (2025) ...")
    hourly_data = fetch_json(
        {
            "latitude": LAT,
            "longitude": LON,
            "start_date": "2025-01-01",
            "end_date": "2025-12-31",
            "timezone": TZ,
            "wind_speed_unit": "ms",
            "hourly": ",".join([
                "temperature_2m",
                "relative_humidity_2m",
                "precipitation",
                "rain",
                "cloud_cover",
                "surface_pressure",
                "wind_speed_10m",
                "wind_direction_10m",
            ]),
        },
        "1yr_hourly",
    )

    d = daily_data["daily"]
    dates = d["time"]
    n_days = len(dates)

    # Monthly aggregation (1..12)
    monthly: list[dict[str, Any]] = []
    month_names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    for m in range(1, 13):
        idxs = [i for i, dt in enumerate(dates) if int(dt[5:7]) == m]
        precip_vals = [float(d["precipitation_sum"][i] or 0.0) for i in idxs]
        rain_hrs = [float(d["precipitation_hours"][i] or 0.0) for i in idxs]
        rainy_days = [1 for p in precip_vals if p >= 1.0]
        wet_intensities = [p / max(h, 1.0) for p, h in zip(precip_vals, rain_hrs) if p >= 1.0 and h > 0]
        # 5-year average monthly rainfall total
        avg_monthly_rain_mm = sum(precip_vals) / 5.0
        # Hourly humidity / cloud / pressure for this month
        h_times = hourly_data["hourly"]["time"]
        h_idxs = [i for i, dt in enumerate(h_times) if int(dt[5:7]) == m]
        monthly.append({
            "month": m,
            "name": month_names[m - 1],
            "temp_min_c": round(safe_mean([d["temperature_2m_min"][i] for i in idxs], 23.5), 2),
            "temp_mean_c": round(safe_mean([d["temperature_2m_mean"][i] for i in idxs], 27.0), 2),
            "temp_max_c": round(safe_mean([d["temperature_2m_max"][i] for i in idxs], 31.5), 2),
            "monthly_rainfall_mm": round(avg_monthly_rain_mm, 1),
            "rain_day_prob": round(len(rainy_days) / max(len(idxs), 1), 3),
            "avg_rain_hours_per_day": round(safe_mean(rain_hrs, 2.0), 2),
            "mean_rain_intensity_mm_hr": round(safe_mean(wet_intensities, 2.5), 2),
            "wind_speed_mean_m_s": round(safe_mean([hourly_data["hourly"]["wind_speed_10m"][i] for i in h_idxs], 2.2), 2),
            "wind_speed_max_m_s": round(safe_mean([d["wind_speed_10m_max"][i] for i in idxs], 4.5), 2),
            "wind_gust_max_m_s": round(safe_mean([d["wind_gusts_10m_max"][i] for i in idxs], 8.5), 2),
            "wind_dir_from_deg": round(circular_mean_deg([d["wind_direction_10m_dominant"][i] for i in idxs]), 1),
            "humidity_pct": round(safe_mean([hourly_data["hourly"]["relative_humidity_2m"][i] for i in h_idxs], 84.0), 1),
            "cloud_cover_pct": round(safe_mean([hourly_data["hourly"]["cloud_cover"][i] for i in h_idxs], 70.0), 1),
            "pressure_hpa": round(safe_mean([hourly_data["hourly"]["surface_pressure"][i] for i in h_idxs], 1010.0), 2),
            "solar_radiation_mj_m2_day": round(safe_mean([d["shortwave_radiation_sum"][i] for i in idxs], 18.0), 2),
            "et0_mm_day": round(safe_mean([d["et0_fao_evapotranspiration"][i] for i in idxs], 3.8), 2),
        })

    # 24-hour diurnal curves (0..23 WIB)
    h = hourly_data["hourly"]
    ht = h["time"]
    diurnal: list[dict[str, Any]] = []
    for hr in range(24):
        idxs = [i for i, dt in enumerate(ht) if int(dt[11:13]) == hr]
        p_vals = [float(h["precipitation"][i] or 0.0) for i in idxs]
        rain_freq = sum(1 for p in p_vals if p >= 0.2) / max(len(idxs), 1)
        diurnal.append({
            "hour_wib": hr,
            "temp_c": round(safe_mean([h["temperature_2m"][i] for i in idxs], 27.0), 2),
            "humidity_pct": round(safe_mean([h["relative_humidity_2m"][i] for i in idxs], 84.0), 1),
            "cloud_cover_pct": round(safe_mean([h["cloud_cover"][i] for i in idxs], 70.0), 1),
            "rain_prob": round(rain_freq, 3),
            "rain_mm_hr_avg": round(safe_mean(p_vals, 0.2), 3),
            "wind_speed_m_s": round(safe_mean([h["wind_speed_10m"][i] for i in idxs], 2.0), 2),
            "wind_dir_from_deg": round(circular_mean_deg([h["wind_direction_10m"][i] for i in idxs]), 1),
            "pressure_hpa": round(safe_mean([h["surface_pressure"][i] for i in idxs], 1010.0), 2),
        })

    annual_rain_mm = round(sum(m["monthly_rainfall_mm"] for m in monthly), 1)
    profile = {
        "schema_version": 1,
        "source": "Open-Meteo Historical Archive (ERA5 reanalysis, 2021-2025 daily + 2025 hourly)",
        "location": "Bintang Mas, Rasau Jaya, Kubu Raya, Kalimantan Barat, Indonesia",
        "latitude": LAT,
        "longitude": LON,
        "timezone": TZ,
        "utc_offset_hours": 7,
        "sample_days": n_days,
        "annual_rainfall_mm": annual_rain_mm,
        "climate_class": "Af — Tropical Rainforest (Equatorial, Double Rain Peak)",
        "monthly": monthly,
        "diurnal_hourly": diurnal,
    }
    out_json = CLIMATE_DIR / "bintang_mas_climate_profile.json"
    out_json.write_text(json.dumps(profile, indent=2) + "\n")
    print(f"[CLIMATE] Saved {out_json.name} | annual_rainfall={annual_rain_mm:.1f} mm/yr | days={n_days}")

    # Plot 2-panel meteorological chart
    fig, axes = plt.subplots(1, 2, figsize=(13.5, 5.4), dpi=150)
    ms = [m["name"] for m in monthly]
    rains = [m["monthly_rainfall_mm"] for m in monthly]
    t_min = [m["temp_min_c"] for m in monthly]
    t_max = [m["temp_max_c"] for m in monthly]
    t_mean = [m["temp_mean_c"] for m in monthly]
    w_max = [m["wind_speed_max_m_s"] for m in monthly]

    ax0 = axes[0]
    bars = ax0.bar(ms, rains, color="#1E88E5", alpha=0.82, label="Avg Monthly Rainfall (mm)")
    ax0.set_ylabel("Rainfall (mm / month)", color="#1565C0", fontweight="bold")
    ax0.tick_params(axis="y", labelcolor="#1565C0")
    ax0.set_ylim(0, max(rains) * 1.28)
    for b, rv in zip(bars, rains):
        ax0.text(b.get_x() + b.get_width() * 0.5, rv + 8, f"{rv:.0f}", ha="center", va="bottom", fontsize=7, color="#0D47A1")
    ax0t = ax0.twinx()
    ax0t.plot(ms, t_max, color="#E53935", marker="o", linewidth=1.8, label="Temp Max (°C)")
    ax0t.plot(ms, t_mean, color="#FB8C00", marker="s", linewidth=1.6, label="Temp Mean (°C)")
    ax0t.plot(ms, t_min, color="#43A047", marker="^", linewidth=1.6, label="Temp Min (°C)")
    ax0t.set_ylabel("Temperature (°C)", color="#C62828", fontweight="bold")
    ax0t.set_ylim(18, 38)
    ax0.set_title(f"12-Month Seasonality (2021–2025)\nAnnual Rainfall: {annual_rain_mm:,.0f} mm/yr | Peak Wind Max: {max(w_max):.1f} m/s", fontsize=10, fontweight="bold")
    lines1, labels1 = ax0.get_legend_handles_labels()
    lines2, labels2 = ax0t.get_legend_handles_labels()
    ax0.legend(lines1 + lines2, labels1 + labels2, loc="upper left", fontsize=7.0, framealpha=0.88)

    hrs = [x["hour_wib"] for x in diurnal]
    h_rain_p = [x["rain_prob"] * 100.0 for x in diurnal]
    h_hum = [x["humidity_pct"] for x in diurnal]
    h_temp = [x["temp_c"] for x in diurnal]
    h_wind = [x["wind_speed_m_s"] for x in diurnal]

    ax1 = axes[1]
    ax1.fill_between(hrs, 0, h_rain_p, color="#29B6F6", alpha=0.45, label="Rain Probability (%)")
    ax1.plot(hrs, h_rain_p, color="#0277BD", linewidth=2.0)
    ax1.set_xlabel("Local Time (WIB, UTC+7)")
    ax1.set_ylabel("Rain Prob (%) / Humidity (%)", color="#0277BD", fontweight="bold")
    ax1.set_xticks(range(0, 24, 3))
    ax1.set_ylim(0, 105)
    ax1.plot(hrs, h_hum, color="#00897B", linestyle="--", linewidth=1.8, label="Rel. Humidity (%)")
    ax1t = ax1.twinx()
    ax1t.plot(hrs, h_temp, color="#E53935", linewidth=1.8, label="Temp (°C)")
    ax1t.plot(hrs, h_wind, color="#7E57C2", linewidth=1.6, linestyle="-.", label="Wind (m/s)")
    ax1t.set_ylabel("Temp (°C) / Wind Speed (m/s)", color="#5E35B1", fontweight="bold")
    ax1.set_title("24-Hour Equatorial Diurnal Cycle (2025 Hourly)\nConvective Rain, Humidity, Temp & Wind", fontsize=10, fontweight="bold")
    l1, lb1 = ax1.get_legend_handles_labels()
    l2, lb2 = ax1t.get_legend_handles_labels()
    ax1.legend(l1 + l2, lb1 + lb2, loc="lower left", fontsize=7.0, framealpha=0.88)

    fig.suptitle("Alterra Phase 3 — Real Climate Data: Bintang Mas, Rasau Jaya, Kubu Raya, Kalbar (Af Tropical Rainforest)", fontsize=11, fontweight="bold")
    fig.tight_layout()
    fig.savefig(MAPS_DIR / "bintang_mas_climate_seasons.png", dpi=150)
    plt.close(fig)
    print("CLIMATE_PROFILE_COMPLETE")


if __name__ == "__main__":
    main()
