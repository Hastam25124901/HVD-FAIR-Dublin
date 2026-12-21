"""
Step 2 - Download the data files once and log provenance (url, time, size, sha256).

Writes into data/ and appends to outputs/download_manifest.csv.
Re-running skips files already on disk (pass --force to refresh).
"""
import json
import re
import sys
import zipfile

import pandas as pd

import config
from utils import SESSION, download, get, log_download

FORCE = "--force" in sys.argv
D = config.DATA_DIR


def unzip(path, dest):
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path) as z:
        z.extractall(dest)


def gtfs():
    """NTA GTFS. If the NTA server refuses the download (it returned HTTP 403 to Google Colab
    on 21 Dec 2026), download GTFS_All.zip by hand and upload it to data/gtfs/.
    A zip already in place is always reused."""
    print("GTFS (NTA, all operators)")
    dest = D / "gtfs" / "GTFS_All.zip"
    try:
        p = download(config.GTFS_URL, dest, FORCE)
    except Exception as e:
        print("  GTFS could not be downloaded automatically:", e)
        print("  Manual fix: open", config.GTFS_URL, "in your browser, save the file,")
        print("  upload it to", dest, "and re-run this cell and the cells below.")
        raise
    unzip(p, D / "gtfs" / "GTFS_All")


def epa_inspire():
    print("EPA INSPIRE GML (HVD records)")
    p = download(config.EPA_STATIONS_GML_ZIP, D / "epa" / "EF_IE_EPA_AQMonitoringStations.zip", FORCE)
    unzip(p, D / "epa")
    p = download(config.EPA_AQ_DATA_GML_ZIP, D / "epa" / "EF_IE_EPA_AQ_Data.zip", FORCE)
    unzip(p, D / "epa")


def eea_stations():
    print("EEA station register (Ireland)")
    dest = D / "eea" / "eea_stations_ie.geojson"
    if dest.exists() and not FORCE:
        print("  cached")
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    params = {
        "where": "CountryCode='IE'",
        "outFields": "AirQualityStation,AirQualityStationEoICode,AQStationName,stationClass",
        "outSR": 4326,
        "f": "geojson",
    }
    r = get(config.EEA_STATIONS_QUERY, params=params)
    dest.write_bytes(r.content)
    log_download(r.url, dest)


def _parquet_urls(payload):
    """Ask the EEA API for the Parquet file list. Parses the answer with a regex, so a BOM,
    a different header or a JSON wrapper does not break it."""
    r = SESSION.post(f"{config.EEA_API}/ParquetFile/urls", json=payload,
                     headers={"Accept": "text/csv, text/plain, */*"}, timeout=config.TIMEOUT)
    text = r.content.decode("utf-8-sig", errors="replace")
    urls = re.findall(r"https?://[^\s,\"']+?\.parquet", text)
    if not urls:
        print(f"  EEA answered HTTP {r.status_code}, no Parquet links. First 300 chars:\n  {text[:300]!r}")
    return sorted(set(urls))


def eea_measurements():
    print("EEA measured values (Parquet, one file per sampling point)")
    base = D / "eea" / "parquet"
    total = 0
    requests_made = []
    for agg, pols in config.EEA_AGGREGATIONS.items():
        out = base / agg                            # hourly and daily files share names: keep apart
        out.mkdir(parents=True, exist_ok=True)
        payload = {**config.EEA_REQUEST, "aggregationType": agg, "pollutants": pols}
        urls = _parquet_urls(payload)
        if not urls:                               # retry one pollutant at a time
            for pol in pols:
                urls += _parquet_urls({**payload, "pollutants": [pol]})
        if not urls and payload.get("dataset") != 1:   # fall back to up-to-date (unverified) data
            print(f"  no verified (E1a) {agg} files; trying up-to-date E2a data (dataset=1)")
            payload["dataset"] = 1
            urls = _parquet_urls(payload)
        print(f"  {agg}: {len(urls)} files listed (dataset={payload['dataset']})")
        requests_made.append(payload)
        for u in urls:
            try:
                download(u, out / u.rsplit("/", 1)[-1], FORCE)
                total += 1
            except Exception as exc:
                print(f"  ! skipped {u.rsplit('/', 1)[-1]}: {exc}")
    (D / "eea" / "request.json").write_text(json.dumps(requests_made, indent=2))
    if not total:
        print("  ! no EEA files found - the integration will run without pollutant means")


def boundaries():
    print("Small Areas 2022 (Tailte Eireann)")
    dest = D / "boundaries" / "small_areas_2022_gen20m.geojson"
    try:
        download(config.SA_GEOJSON_URL, dest, FORCE)
        with open(dest, "rb") as f:
            head = f.read(4000)
        if b'"features"' in head or b'FeatureCollection' in head:
            return
        raise ValueError("Hub returned no GeoJSON (export may still be generating)")
    except Exception as exc:
        print(f"  Hub download failed ({exc}); using the FeatureServer instead")
        if dest.exists():
            dest.unlink()
    # Page through the FeatureServer (max 2000 records per request), Dublin only
    feats, offset = [], 0
    while True:
        params = {"where": f"SA_NUTS3_NAME='{config.DUBLIN_NUTS3_NAME}'", "outFields": "*",
                  "outSR": 4326, "f": "geojson", "resultOffset": offset, "resultRecordCount": 2000}
        page = get(config.SA_FEATURESERVER, params=params).json()
        batch = page.get("features", [])
        feats += batch
        if len(batch) < 2000:
            break
        offset += 2000
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps({"type": "FeatureCollection", "features": feats}), encoding="utf-8")
    log_download(config.SA_FEATURESERVER + " (Dublin, paged)", dest)
    print(f"  {len(feats)} Dublin small areas saved")


def saps():
    print("Census 2022 SAPS (CSO)")
    try:
        download(config.SAPS_CSV_URL, D / "census" / "saps_2022_small_area.csv", FORCE)
    except Exception as exc:  # the CSO renames this file between releases
        print(f"  ! SAPS download failed ({exc}).\n"
              "    Update SAPS_CSV_URL in the settings from the CSO SAPS 2022 page, or save the CSV by hand as\n"
              f"    {D / 'census' / 'saps_2022_small_area.csv'}")


if __name__ == "__main__":
    for step in (gtfs, epa_inspire, eea_stations, eea_measurements, boundaries, saps):
        step()
    print("done; provenance in outputs/download_manifest.csv")
