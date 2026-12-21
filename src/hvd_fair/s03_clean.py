"""
Step 3 - Clean and harmonise the layers for the Dublin test integration (sub-question c).

  * EPA HVD stations (GML, ETRS89 lat/lon axis order)  -> data_clean/epa_stations.gpkg
  * EEA station register + hourly Parquet values       -> data_clean/eea_stations.gpkg, eea_annual_means.csv
  * GTFS stops + departures on one weekday             -> data_clean/gtfs_stops_dublin.gpkg
  * Small Areas 2022 + Census SAPS population          -> data_clean/small_areas_dublin.gpkg

Everything is reprojected to ITM (EPSG:2157) so distances are in metres.
Every CRS decision is written to outputs/crs_log.csv (evidence for sub-question b).
"""
import re
import zipfile
from datetime import date, timedelta
from pathlib import Path
from xml.etree import ElementTree as ET

import geopandas as gpd
import pandas as pd
from pyproj import Transformer
from shapely.geometry import Point, box

import config

D, C = config.DATA_DIR, config.CLEAN_DIR
CRS_LOG = []
NS = {
    "gml": "http://www.opengis.net/gml/3.2",
    "ef": "http://inspire.ec.europa.eu/schemas/ef/4.0",
    "base": "http://inspire.ec.europa.eu/schemas/base/3.3",
    "xlink": "http://www.w3.org/1999/xlink",
}
BBOX_WGS84 = box(*config.DUBLIN_BBOX)
_STUDY = {}


def study_area():
    """Dublin region polygon (WGS84): union of Dublin small areas, else the bounding box."""
    if "poly" not in _STUDY:
        poly, how = BBOX_WGS84, "bounding box (boundaries not available)"
        path = D / "boundaries" / "small_areas_2022_gen20m.geojson"
        try:
            sa = gpd.read_file(path).to_crs(config.CRS_WGS84)
            if "SA_NUTS3_NAME" in sa.columns:
                sa = sa[sa["SA_NUTS3_NAME"] == config.DUBLIN_NUTS3_NAME]
                if len(sa):
                    geom = sa.geometry.buffer(0)
                    poly = geom.union_all() if hasattr(geom, "union_all") else geom.unary_union
                    how = f"union of {len(sa)} Dublin small areas"
        except Exception as exc:
            print(f"  (study area fallback: {exc})")
        _STUDY["poly"], _STUDY["how"] = poly, how
        print(f"Study area: {how}")
    return _STUDY["poly"]


def log_crs(source, native, note):
    CRS_LOG.append({"source": source, "native_crs": native, "target_crs": config.CRS_ITM, "note": note})


# ---------------------------------------------------------------------------
# EPA INSPIRE stations (HVD record)
# ---------------------------------------------------------------------------
def epa_stations():
    gml = next((D / "epa").glob("*AQMonitoringStations*.gml"))
    root = ET.parse(gml).getroot()
    to_ig = Transformer.from_crs(config.CRS_IRISH_GRID, config.CRS_ITM, always_xy=True)
    to_itm = Transformer.from_crs(config.CRS_ETRS89, config.CRS_ITM, always_xy=True)
    rows, srs_seen = [], set()
    for fac in root.iter(f"{{{NS['ef']}}}EnvironmentalMonitoringFacility"):
        gid = fac.get(f"{{{NS['gml']}}}id", "")
        pos_el = fac.find(".//gml:Point/gml:pos", NS)
        point_el = fac.find(".//gml:Point", NS)
        if pos_el is None:
            continue
        srs_seen.add(point_el.get("srsName"))
        # EPSG:4258 axis order is latitude, longitude
        lat, lon = map(float, pos_el.text.split())
        online = fac.findtext("ef:onlineResource", default="", namespaces=NS)
        rep = fac.find("ef:representativePoint", NS)
        rep_title = rep.get(f"{{{NS['xlink']}}}title", "") if rep is not None else ""
        obs = fac.find(".//ef:observedProperty", NS)
        # Irish Grid easting/northing quoted as text, e.g. "Irish Grid: 133386.5504E, 177337.987N"
        m = re.search(r"([\d.]+)E,\s*([\d.]+)N", rep_title)
        offset_m = None
        if m:
            e_ig, n_ig = float(m.group(1)), float(m.group(2))
            x1, y1 = to_ig.transform(e_ig, n_ig)
            x2, y2 = to_itm.transform(lon, lat)
            offset_m = round(((x1 - x2) ** 2 + (y1 - y2) ** 2) ** 0.5, 1)
        parts = gid.split(".")
        rows.append({
            "gml_id": gid,
            "town": parts[2] if len(parts) > 2 else "",
            "local_id": fac.findtext(".//base:localId", default="", namespaces=NS),
            "epa_code": online.rsplit("/", 1)[-1] if online else "",
            "setting": fac.findtext("ef:additionalDescription", default="", namespaces=NS),
            "observed": obs.get(f"{{{NS['xlink']}}}title", "") if obs is not None else "",
            "irish_grid_text": rep_title,
            "irish_grid_vs_etrs89_offset_m": offset_m,
            "geometry": Point(lon, lat),
        })
    g = gpd.GeoDataFrame(rows, crs=config.CRS_ETRS89)
    log_crs("EPA INSPIRE stations (GML)", ";".join(sorted(s for s in srs_seen if s)),
            "gml:pos is lat,lon (EPSG:4258 axis order) - swapped to x=lon,y=lat; "
            "representativePoint also quotes legacy TM65 Irish Grid (EPSG:29902) as free text")
    g = g.to_crs(config.CRS_ITM)
    g["in_dublin"] = g.to_crs(config.CRS_WGS84).within(study_area())
    g.to_file(C / "epa_stations.gpkg", driver="GPKG")
    print(f"EPA stations: {len(g)} ({g.in_dublin.sum()} in Dublin)")
    return g


# ---------------------------------------------------------------------------
# EEA stations and measured values
# ---------------------------------------------------------------------------
def eea_stations():
    g = gpd.read_file(D / "eea" / "eea_stations_ie.geojson")
    g = g.set_crs(config.CRS_WGS84, allow_override=True)
    log_crs("EEA station register (ArcGIS REST)", "EPSG:3857 served, requested outSR=4326",
            "service default is Web Mercator; asked for WGS84")
    g["in_dublin"] = g.within(study_area())
    g = g.to_crs(config.CRS_ITM)
    g.to_file(C / "eea_stations.gpkg", driver="GPKG")
    print(f"EEA stations: {len(g)} ({g.in_dublin.sum()} in Dublin)")
    return g


def eea_annual_means(eea_st):
    cols = ["eoi_code", "pollutant", "aggregation", "mean_ugm3", "valid_values", "data_capture_pct"]
    empty = pd.DataFrame(columns=cols)
    files = sorted((D / "eea" / "parquet").rglob("*.parquet"))
    if not files or eea_st is None or eea_st.empty:
        print("! no EEA Parquet files or stations - pollutant means left empty")
        empty.to_csv(C / "eea_annual_means.csv", index=False)
        return empty
    codes = sorted(eea_st["AirQualityStationEoICode"].dropna().unique(), key=len, reverse=True)
    canon = {c.lower(): c for c in ("Samplingpoint", "Pollutant", "Start", "Value", "Unit", "AggType", "Validity")}
    frames = []
    for f in files:
        df = pd.read_parquet(f)
        # normalise column names across EEA releases (e.g. "Samplingpoint" / "SamplingPoint")
        df = df.rename(columns={c: canon[c.lower()] for c in df.columns if c.lower() in canon})
        if "Samplingpoint" not in df.columns:
            df["Samplingpoint"] = f.stem        # file name carries the sampling point id
        if "AggType" not in df.columns:
            df["AggType"] = f.parent.name if f.parent.name in ("hour", "day") else "hour"
        keep = [c for c in canon.values() if c in df.columns]
        frames.append(df[keep])
    df = pd.concat(frames, ignore_index=True)
    # a file downloaded twice (old flat folder + parquet/hour) must not count twice
    df = df.drop_duplicates(subset=[c for c in ("Samplingpoint", "Start", "AggType") if c in df.columns])
    n_all = len(df)
    # the files hold each sampling point's whole history: keep only the study year
    t0 = pd.Timestamp(config.EEA_REQUEST["dateTimeStart"]).tz_localize(None)
    t1 = pd.Timestamp(config.EEA_REQUEST["dateTimeEnd"]).tz_localize(None)
    if "Start" in df.columns:
        start = pd.to_datetime(df["Start"], errors="coerce")
        if getattr(start.dt, "tz", None) is not None:
            start = start.dt.tz_localize(None)
        df = df[(start >= t0) & (start <= t1)]
    n_year = len(df)
    df["Value"] = pd.to_numeric(df["Value"], errors="coerce")
    if "Validity" in df.columns:
        df = df[pd.to_numeric(df["Validity"], errors="coerce") > 0]   # EEA: -1/-99 invalid, 1-3 valid
    df = df[df["Value"].notna() & (df["Value"] >= 0)]

    def station_of(sp):
        for c in codes:
            if c in sp:
                return c
        return None

    sp_map = {sp: station_of(sp) for sp in df["Samplingpoint"].unique()}
    df["eoi_code"] = df["Samplingpoint"].map(sp_map)
    # Pollutant is an integer code in most files, a vocabulary URI in some: take the trailing number
    code = pd.to_numeric(df["Pollutant"].astype(str).str.extract(r"(\d+)\s*$")[0], errors="coerce")
    df["pollutant"] = code.map(config.EEA_POLLUTANT_CODES).fillna(df["Pollutant"].astype(str))
    df["aggregation"] = df["AggType"].astype(str).str.lower()
    days = (t1.normalize() - t0.normalize()).days + 1
    expected = {"hour": days * 24, "day": days}
    out = (df.groupby(["eoi_code", "pollutant", "aggregation"])
             .agg(mean_ugm3=("Value", "mean"), valid_values=("Value", "size"))
             .reset_index())
    out["data_capture_pct"] = (100 * out["valid_values"] / out["aggregation"].map(expected)).round(1)
    out["mean_ugm3"] = out["mean_ugm3"].round(1)
    # one value per station and pollutant: the series with the best capture (hourly wins ties)
    out = (out.assign(_h=(out.aggregation == "hour").astype(int))
              .sort_values(["data_capture_pct", "_h"], ascending=False)
              .drop_duplicates(["eoi_code", "pollutant"]).drop(columns="_h")
              .sort_values(["eoi_code", "pollutant"]).reset_index(drop=True))
    out.to_csv(C / "eea_annual_means.csv", index=False)
    print(f"EEA values: {n_all} rows read, {n_year} in {t0.year}, {len(df)} valid, "
          f"{out.eoi_code.nunique()} stations; "
          f"{sum(v is None for v in sp_map.values())} sampling points not matched to a station")
    print(out.groupby("pollutant").eoi_code.nunique().rename("stations").to_string())
    return out


# ---------------------------------------------------------------------------
# GTFS
# ---------------------------------------------------------------------------
def gtfs_feeds():
    """Return every folder that holds a stops.txt (handles one merged feed or nested operator zips)."""
    base = D / "gtfs" / "GTFS_All"
    for z in base.rglob("*.zip"):
        target = z.with_suffix("")
        if not target.exists():
            with zipfile.ZipFile(z) as zz:
                zz.extractall(target)
    return sorted({p.parent for p in base.rglob("stops.txt")})


def active_services(feed: Path, day: date):
    col = day.strftime("%A").lower()
    active = set()
    cal = feed / "calendar.txt"
    if cal.exists():
        c = pd.read_csv(cal, dtype=str)
        ymd = day.strftime("%Y%m%d")
        ok = (c[col] == "1") & (c["start_date"] <= ymd) & (c["end_date"] >= ymd)
        active |= set(c.loc[ok, "service_id"])
    cd = feed / "calendar_dates.txt"
    if cd.exists():
        x = pd.read_csv(cd, dtype=str)
        x = x[x["date"] == day.strftime("%Y%m%d")]
        active |= set(x.loc[x["exception_type"] == "1", "service_id"])
        active -= set(x.loc[x["exception_type"] == "2", "service_id"])
    return active


def pick_service_date(feeds):
    """A Wednesday inside the feed's calendar, as close to today as possible."""
    if config.SERVICE_DATE:
        return date.fromisoformat(config.SERVICE_DATE)
    starts, ends = [], []
    for f in feeds:
        if (f / "calendar.txt").exists():
            c = pd.read_csv(f / "calendar.txt", dtype=str)
            starts.append(c["start_date"].min()); ends.append(c["end_date"].max())
        elif (f / "calendar_dates.txt").exists():
            c = pd.read_csv(f / "calendar_dates.txt", dtype=str)
            starts.append(c["date"].min()); ends.append(c["date"].max())
    if not starts:
        d = date.today()
    else:
        lo = pd.to_datetime(min(starts)).date()
        hi = pd.to_datetime(max(ends)).date()
        # about four weeks ahead avoids feed start-up days and most holiday timetables
        d = min(max(lo, date.today() + timedelta(days=28)), hi)
        while d.weekday() != 2 and d > lo:      # step back to a Wednesday inside the range
            d -= timedelta(days=1)
    while d.weekday() != 2:
        d += timedelta(days=1)
    return d


def gtfs_stops():
    feeds = gtfs_feeds()
    day = pick_service_date(feeds)
    print(f"GTFS: {len(feeds)} feed folder(s); counting departures on {day}")
    stops_all = []
    for feed in feeds:
        stops = pd.read_csv(feed / "stops.txt", dtype={"stop_id": str})
        stops["stop_lat"] = pd.to_numeric(stops["stop_lat"], errors="coerce")
        stops["stop_lon"] = pd.to_numeric(stops["stop_lon"], errors="coerce")
        stops = stops[stops["stop_lat"].notna() & stops["stop_lon"].notna()]
        if "stop_name" not in stops.columns:
            stops["stop_name"] = ""
        g = gpd.GeoDataFrame(stops, geometry=gpd.points_from_xy(stops.stop_lon, stops.stop_lat),
                             crs=config.CRS_WGS84)
        g = g[g.within(BBOX_WGS84)]           # fast pre-filter
        g = g[g.within(study_area())].copy()
        if g.empty:
            continue
        services = active_services(feed, day)
        trips = pd.read_csv(feed / "trips.txt", dtype=str, usecols=["trip_id", "service_id"])
        trips = set(trips.loc[trips.service_id.isin(services), "trip_id"])
        counts = pd.Series(dtype="int64")
        for chunk in pd.read_csv(feed / "stop_times.txt", dtype=str, usecols=["trip_id", "stop_id"],
                                 chunksize=2_000_000):
            chunk = chunk[chunk.trip_id.isin(trips) & chunk.stop_id.isin(g.stop_id)]
            counts = counts.add(chunk.groupby("stop_id").size(), fill_value=0)
        g["departures_day"] = g["stop_id"].map(counts).fillna(0).astype(int)
        g["feed"] = feed.name
        stops_all.append(g[["stop_id", "stop_name", "departures_day", "feed", "geometry"]])
    if not stops_all:
        raise RuntimeError("no GTFS stops found inside the study area - check the GTFS download")
    g = pd.concat(stops_all, ignore_index=True)
    g = gpd.GeoDataFrame(g, crs=config.CRS_WGS84).to_crs(config.CRS_ITM)
    g.attrs["service_date"] = str(day)
    log_crs("NTA GTFS stops.txt", config.CRS_WGS84, "GTFS spec fixes WGS84 decimal degrees")
    g.to_file(C / "gtfs_stops_dublin.gpkg", driver="GPKG")
    (config.OUT_DIR / "gtfs_service_date.txt").write_text(str(day))
    print(f"GTFS stops in Dublin: {len(g)}; {int((g.departures_day > 0).sum())} served on {day}")
    return g


# ---------------------------------------------------------------------------
# Small Areas + Census population
# ---------------------------------------------------------------------------
def find_col(df, *patterns):
    for p in patterns:
        for c in df.columns:
            if re.fullmatch(p, c, flags=re.I):
                return c
    return None


def small_areas():
    g = gpd.read_file(D / "boundaries" / "small_areas_2022_gen20m.geojson")
    native = g.crs.to_string() if g.crs else "undeclared"
    log_crs("Tailte Eireann Small Areas 2022 (Hub GeoJSON)", native,
            "Hub GeoJSON is served in WGS84; the shapefile from the same item is ITM")
    g = g.to_crs(config.CRS_WGS84)
    if "SA_NUTS3_NAME" in g.columns:
        g = g[g["SA_NUTS3_NAME"] == config.DUBLIN_NUTS3_NAME]
    else:
        g = g[g.intersects(BBOX_WGS84)]
    g = g.to_crs(config.CRS_ITM)
    guid = find_col(g, r"SA_GUID_?2022", r".*GUID.*")
    g = g.rename(columns={guid: "SA_GUID"})

    saps_path = D / "census" / "saps_2022_small_area.csv"
    if saps_path.exists():
        s = pd.read_csv(saps_path, encoding="latin-1", low_memory=False)
        s_guid = find_col(s, r"GUID", r".*GUID.*")
        pop = find_col(s, r"T1_1AGETT", r"T1_1AGE?TT?")
        s = s[[s_guid, pop]].rename(columns={s_guid: "SA_GUID", pop: "population"})
        s["population"] = pd.to_numeric(s["population"], errors="coerce")
        s["SA_GUID"] = s["SA_GUID"].astype(str).str.strip().str.lower()
        g["SA_GUID"] = g["SA_GUID"].astype(str).str.strip().str.lower()
        before = len(g)
        g = g.merge(s, on="SA_GUID", how="left")
        print(f"Small areas: {before} in Dublin; {g.population.notna().sum()} matched to SAPS")
    else:
        g["population"] = float("nan")
        print("! SAPS CSV missing - population left blank")
    g["area_km2"] = g.geometry.area / 1e6
    g[["SA_GUID", "population", "area_km2", "geometry"]].to_file(C / "small_areas_dublin.gpkg", driver="GPKG")
    return g


if __name__ == "__main__":
    epa_stations()
    st = eea_stations()
    eea_annual_means(st)
    gtfs_stops()
    small_areas()
    pd.DataFrame(CRS_LOG).to_csv(config.OUT_DIR / "crs_log.csv", index=False)
    print("wrote outputs/crs_log.csv")
