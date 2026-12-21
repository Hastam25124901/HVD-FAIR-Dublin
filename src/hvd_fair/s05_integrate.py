"""
Step 5 - Dublin test integration (sub-question c).

  1. Match EPA HVD stations to EEA stations by location (there is no shared identifier
     in the EPA GML, which is itself an interoperability finding).
  2. For each Dublin EEA station with measured values, count GTFS stops and departures
     within 400 m and 800 m, and estimate residents in the same buffer from Census small
     areas (area-weighted).
  3. Log every fix the integration needed, for the evaluation section.

Writes:
  outputs/station_match.csv
  outputs/station_coverage.csv
  outputs/integration_issues.csv
  outputs/integration_map.png
"""
import matplotlib
matplotlib.use("Agg")
import geopandas as gpd
import matplotlib.pyplot as plt
import pandas as pd

import config

C, O = config.CLEAN_DIR, config.OUT_DIR


def load():
    epa = gpd.read_file(C / "epa_stations.gpkg")
    eea = gpd.read_file(C / "eea_stations.gpkg")
    stops = gpd.read_file(C / "gtfs_stops_dublin.gpkg")
    sas = gpd.read_file(C / "small_areas_dublin.gpkg")
    means = pd.read_csv(C / "eea_annual_means.csv")
    return epa, eea, stops, sas, means


def match_stations(epa, eea):
    e = epa[epa.in_dublin.astype(bool)][["gml_id", "town", "epa_code", "geometry"]]
    x = eea[eea.in_dublin.astype(bool)][["AirQualityStationEoICode", "AQStationName", "geometry"]]
    m = gpd.sjoin_nearest(e, x, how="left", max_distance=config.STATION_MATCH_MAX_M, distance_col="dist_m")
    m["dist_m"] = m["dist_m"].round(1)
    m = m.drop(columns=["index_right", "geometry"])
    m.to_csv(O / "station_match.csv", index=False)
    return m


def coverage(eea, stops, sas, means):
    st = eea[eea.in_dublin.astype(bool)].copy()
    if len(means):
        wide = means.pivot_table(index="eoi_code", columns="pollutant", values="mean_ugm3")
        wide.columns = [f"mean_{str(c).replace('.', '')}_ugm3" for c in wide.columns]
        st = st.merge(wide, left_on="AirQualityStationEoICode", right_index=True, how="left")
    sas = sas.copy()
    sas["population"] = pd.to_numeric(sas["population"], errors="coerce")
    sas["sa_area"] = sas.geometry.area
    rows = []
    for _, s in st.iterrows():
        r = {"eoi_code": s.AirQualityStationEoICode, "name": s.AQStationName,
             **{c: s[c] for c in st.columns if c.startswith("mean_")}}
        for b in config.BUFFERS_M:
            buf = s.geometry.buffer(b)
            inside = stops[stops.within(buf)]
            r[f"stops_{b}m"] = len(inside)
            r[f"served_stops_{b}m"] = int((inside.departures_day > 0).sum())
            r[f"departures_{b}m"] = int(inside.departures_day.sum())
            part = sas[sas.intersects(buf)].copy()
            if part["population"].notna().any():
                share = part.geometry.intersection(buf).area / part["sa_area"]
                r[f"residents_{b}m"] = int((part["population"].fillna(0) * share).sum())
            else:
                r[f"residents_{b}m"] = None
        rows.append(r)
    if not rows:
        raise RuntimeError("no EEA stations inside the study area")
    cov = pd.DataFrame(rows).sort_values(f"departures_{config.BUFFERS_M[-1]}m", ascending=False)
    cov.to_csv(O / "station_coverage.csv", index=False)
    return st, cov


def issues(epa, eea, match, means, sas):
    crs = pd.read_csv(O / "crs_log.csv")
    meta = pd.read_csv(O / "metadata_summary.csv") if (O / "metadata_summary.csv").exists() else pd.DataFrame()
    out = [{"issue": "CRS harmonisation", "detail": f"{crs.native_crs.nunique()} different source CRS reprojected to {config.CRS_ITM}"}]
    out.append({"issue": "Axis order", "detail": "EPA GML (EPSG:4258) stores lat,lon; swapped before use"})
    off = epa["irish_grid_vs_etrs89_offset_m"].dropna()
    if len(off):
        out.append({"issue": "Coordinates stored twice in two CRS",
                    "detail": f"EPA free-text Irish Grid vs GML point: median {off.median():.0f} m, max {off.max():.0f} m apart"})
    unmatched = match["AirQualityStationEoICode"].isna().sum()
    out.append({"issue": "No shared station identifier",
                "detail": f"EPA GML has no EEA EoI code; {len(match) - unmatched}/{len(match)} Dublin EPA stations matched by location (<= {config.STATION_MATCH_MAX_M} m)"})
    epa_d = epa[epa.in_dublin.astype(bool)]
    out.append({"issue": "HVD record lacks measured values",
                "detail": f"'Air Quality Data - HVD' GML holds facility metadata only; values taken from EEA ({means.eoi_code.nunique()} stations with data)"})
    low = means[pd.to_numeric(means.data_capture_pct, errors="coerce") < 75]
    out.append({"issue": "Low data capture", "detail": f"{len(low)} station-pollutant series below 75% capture (excluded from comparisons if needed)"})
    if "population" in sas and pd.to_numeric(sas.population, errors="coerce").isna().all():
        out.append({"issue": "Census join failed", "detail": "SAPS CSV missing or GUID column mismatch"})
    if len(meta):
        blank = meta[meta.license_id.fillna("") == ""]["key"].tolist()
        if blank:
            out.append({"issue": "Licence missing on portal record", "detail": ", ".join(blank)})
    out.append({"issue": "Dublin EPA stations in HVD file", "detail": f"{len(epa_d)} of {len(epa)}"})
    df = pd.DataFrame(out)
    df.to_csv(O / "integration_issues.csv", index=False)
    return df


def make_map(st, stops, sas, cov):
    fig, ax = plt.subplots(figsize=(7.2, 7.2))
    sas = sas.copy()
    sas["density"] = pd.to_numeric(sas["population"], errors="coerce") / sas["area_km2"]
    if sas["density"].notna().any():
        sas.plot(ax=ax, column="density", cmap="Greys", vmin=0,
                 vmax=sas["density"].quantile(0.95), linewidth=0, alpha=0.6)
    else:
        sas.boundary.plot(ax=ax, color="#cccccc", linewidth=0.2)
    served = stops[stops.departures_day > 0]
    served.plot(ax=ax, markersize=0.6, color="#1f77b4", alpha=0.5, label="GTFS stop (served)")
    big = config.BUFFERS_M[-1]
    st.assign(geometry=st.geometry.buffer(big)).boundary.plot(ax=ax, color="#d62728", linewidth=0.8)
    col = next((c for c in st.columns if c.startswith("mean_NO2")), None)
    if col:
        st.plot(ax=ax, column=col, cmap="Reds", markersize=40, edgecolor="black", legend=True,
                legend_kwds={"label": "NO2 annual mean (ug/m3)", "shrink": 0.5})
    else:
        st.plot(ax=ax, color="#d62728", markersize=40, edgecolor="black")
    for _, s in st.iterrows():
        ax.annotate(s.AirQualityStationEoICode, (s.geometry.x, s.geometry.y), fontsize=6,
                    xytext=(3, 3), textcoords="offset points")
    xmin, ymin, xmax, ymax = st.total_bounds
    pad = 3000
    ax.set_xlim(xmin - pad, xmax + pad)
    ax.set_ylim(ymin - pad, ymax + pad)
    ax.set_title(f"Dublin air quality stations, {big} m catchments and served GTFS stops (ITM)", fontsize=9)
    ax.set_axis_off()
    fig.tight_layout()
    fig.savefig(O / "integration_map.png", dpi=300)


def main():
    epa, eea, stops, sas, means = load()
    match = match_stations(epa, eea)
    st, cov = coverage(eea, stops, sas, means)
    iss = issues(epa, eea, match, means, sas)
    make_map(st, stops, sas, cov)
    big = config.BUFFERS_M[-1]
    col = next((c for c in cov.columns if c.startswith("mean_NO2")), None)
    if col and cov[col].notna().sum() >= 5:
        rho = cov[[col, f"departures_{big}m"]].corr(method="spearman").iloc[0, 1]
        print(f"Spearman rho, NO2 vs departures within {big} m: {rho:.2f} (n={cov[col].notna().sum()}, descriptive only)")
    print(cov.head(10).to_string(index=False))
    print(iss.to_string(index=False))
    print("wrote station_match.csv, station_coverage.csv, integration_issues.csv, integration_map.png")


if __name__ == "__main__":
    main()
