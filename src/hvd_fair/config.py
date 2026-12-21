"""
Shared settings for the HVD / FAIR research workflow.

Everything the scripts download or write goes under DATA_DIR and OUT_DIR,
so the whole study can be rebuilt by deleting those folders and re-running.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"          # raw downloads (never edited by hand)
CLEAN_DIR = ROOT / "data_clean"   # cleaned, reprojected layers
OUT_DIR = ROOT / "outputs"        # tables and figures for the paper
for d in (DATA_DIR, CLEAN_DIR, OUT_DIR):
    d.mkdir(parents=True, exist_ok=True)

USER_AGENT = "msc-open-data-research/1.0 (academic study, python-requests)"
TIMEOUT = 120

# ---------------------------------------------------------------------------
# Catalogue APIs
# ---------------------------------------------------------------------------
CKAN_API = "https://data.gov.ie/api/3/action"
EU_SEARCH_API = "https://data.europa.eu/api/hub/search/search"
EU_MQA_API = "https://data.europa.eu/api/mqa/cache/datasets"
EU_CATALOGUE_ID = "data-gov-ie"   # the Irish catalogue as harvested by data.europa.eu

# ---------------------------------------------------------------------------
# Datasets under assessment (sub-question a and b)
# ckan_id = the dataset "name" on data.gov.ie; None = not on data.gov.ie
# standard = the community standard the data claims to follow (FAIR R1.3)
# ---------------------------------------------------------------------------
DATASETS = [
    {
        "key": "nta_gtfs",
        "label": "NTA GTFS and GTFS Realtime",
        "ckan_id": "nta-gtfs",
        "publisher": "National Transport Authority",
        "hvd_theme": "Mobility",
        "standard": "GTFS",
        "needs_api_key": False,   # static GTFS is open; only GTFS-R needs a key
    },
    {
        "key": "epa_aq_stations_hvd",
        "label": "INSPIRE Air Quality Monitoring Stations - HVD",
        "ckan_id": "inspire-air-quality-monitoring-stations-hvd",
        "publisher": "Environmental Protection Agency",
        "hvd_theme": "Earth observation and environment",
        "standard": "INSPIRE EF (GML 3.2)",
        "needs_api_key": False,
    },
    {
        "key": "epa_aq_data_hvd",
        "label": "INSPIRE Air Quality Data - HVD",
        "ckan_id": "inspire-air-quality-data-hvd",
        "publisher": "Environmental Protection Agency",
        "hvd_theme": "Earth observation and environment",
        "standard": "INSPIRE EF (GML 3.2)",
        "needs_api_key": False,
    },
    {
        "key": "tailte_sa_2022",
        "label": "CSO Small Areas 2022 - Generalised 20m",
        "ckan_id": "cso-small-areas-national-statistical-boundaries-2022-generalised-20m",
        "publisher": "Tailte Eireann",
        "hvd_theme": "Geospatial / Statistics",
        "standard": "OGC (Shapefile / GeoJSON)",
        "needs_api_key": False,
    },
    {
        "key": "dcc_air_pollution",
        "label": "Air Pollution Monitoring Data DCC",
        "ckan_id": "air-pollution-monitoring-data-dublin-city",
        "publisher": "Dublin City Council",
        "hvd_theme": "Earth observation and environment",
        "standard": "none declared",
        "needs_api_key": False,
    },
]

# ---------------------------------------------------------------------------
# Data files (sub-question c)
# ---------------------------------------------------------------------------
GTFS_URL = "https://www.transportforireland.ie/transitData/Data/GTFS_All.zip"

EPA_STATIONS_GML_ZIP = (
    "https://epa-inspire-atom.s3.eu-west-1.amazonaws.com/files/EF/EF_IE_EPA_AQMonitoringStations.zip"
)
EPA_AQ_DATA_GML_ZIP = (
    "https://epa-inspire-atom.s3.eu-west-1.amazonaws.com/files/EF/EF_IE_EPA_AQ_Data.zip"
)

# EEA Air Quality Download Service (measured values, E1a = verified)
EEA_API = "https://eeadmz1-downloads-api-appservice.azurewebsites.net"
EEA_STATIONS_QUERY = (
    "https://air.discomap.eea.europa.eu/arcgis/rest/services/AirQuality/"
    "AirQualityDownloadServiceEUMonitoringStations/MapServer/0/query"
)
EEA_REQUEST = {
    "countries": ["IE"],
    "cities": [],
    "pollutants": ["PM2.5", "PM10", "NO2"],
    "dataset": 2,                       # 1 = up-to-date unverified (E2a), 2 = verified (E1a)
    "source": "Api",
    "dateTimeStart": "2024-01-01T00:00:00Z",
    "dateTimeEnd": "2024-12-31T23:59:59Z",
    "aggregationType": "hour",
}
# Irish PM10/PM2.5 monitors mostly report daily values, NO2 is hourly: ask for both
EEA_AGGREGATIONS = {"hour": ["PM2.5", "PM10", "NO2"], "day": ["PM2.5", "PM10"]}
# EEA pollutant codes used inside the Parquet files
EEA_POLLUTANT_CODES = {5: "PM10", 6001: "PM2.5", 8: "NO2"}

# Tailte Eireann Small Areas 2022 (generalised 20m) via ArcGIS Hub.
# GeoJSON from the Hub comes in WGS84; the shapefile comes in ITM.
SA_ITEM_ID = "9472cff586d74f2ba3c240d4344c5720"
SA_GEOJSON_URL = (
    f"https://data-osi.opendata.arcgis.com/api/download/v1/items/{SA_ITEM_ID}/geojson?layers=0"
)
# Fallback: the FeatureServer behind the same item (native CRS ITM, 2000 records per page)
SA_FEATURESERVER = (
    "https://services-eu1.arcgis.com/BuS9rtTsYEV5C0xh/arcgis/rest/services/"
    "SMALL_AREA_2022_Genralised_20m_view/FeatureServer/0/query"
)
DUBLIN_NUTS3_NAME = "Dublin"   # SA_NUTS3_NAME value covering the 4 Dublin local authorities

# CSO Census 2022 Small Area Population Statistics (SAPS), checked 20 Dec 2026.
# Columns used: GUID (joins to SA_GUID_2022) and T1_1AGETT (total population).
# If the CSO renames the file, open
# https://www.cso.ie/en/census/census2022/census2022smallareapopulationstatistics
# copy the link for "Small Area" (all themes, CSV) and paste it here.
SAPS_CSV_URL = (
    "https://www.cso.ie/en/media/csoie/census/census2022/SAPS_2022_Small_Area_UR_171024.csv"
)

# ---------------------------------------------------------------------------
# Study area and analysis settings
# ---------------------------------------------------------------------------
# Study area = the Dublin NUTS3 region from the Small Areas file (4 local authorities).
# This box is only a fallback, used if the boundaries are not available.
DUBLIN_BBOX = (-6.55, 53.17, -6.00, 53.64)   # minx, miny, maxx, maxy (EPSG:4326)

CRS_WGS84 = "EPSG:4326"
CRS_ETRS89 = "EPSG:4258"
CRS_ITM = "EPSG:2157"          # Irish Transverse Mercator, metres: used for all distances
CRS_IRISH_GRID = "EPSG:29902"  # legacy TM65 Irish Grid, still quoted in the EPA GML

BUFFERS_M = [400, 800]          # walking-distance catchments around each station
SERVICE_DATE = None             # "YYYY-MM-DD"; None = first Wednesday the GTFS feed covers
STATION_MATCH_MAX_M = 250       # max distance to treat an EPA and EEA station as the same site
