# Are Ireland's High-Value Datasets Ready for the City?

**A FAIR and HVD compliance audit of public transport and air quality data in Dublin**

This repository holds the code, notebook, outputs and IEEE-format paper for an MSc in Open Data Practice project. It asks:

> To what extent do Ireland's High-Value Datasets (HVDs) on public transport and ambient air quality comply with the FAIR principles and EU interoperability standards, and what governance gaps limit their integration for Dublin planning?

The workflow reads catalogue metadata from data.gov.ie and data.europa.eu, scores five datasets on a 15-indicator rubric (12 FAIR + 3 HVD checks from Implementing Regulation (EU) 2023/138), compares the scores with the EU Metadata Quality Assessment (MQA), and then tests a real integration: EPA/EEA air quality stations joined with NTA GTFS transit stops and CSO Census 2022 population for Dublin.

![FAIR and HVD scores by dataset](outputs/fair_heatmap.png)

## Repository layout

| Path | What it holds |
| --- | --- |
| `notebooks/HVD_FAIR_Dublin.ipynb` | The full workflow in one notebook, with the outputs of the live run. Runs in Colab, Jupyter or VS Code |
| `src/hvd_fair/` | The same workflow as plain Python scripts (`s01` to `s06`, run in order by `run_all.py`) |
| `outputs/` | Tables and figures from the live run (FAIR scores, MQA metrics, link checks, CRS log, download manifest, heatmap) |
| `paper/` | LaTeX source (IEEE conference template), bibliography and figures, ready for Overleaf |
| `requirements.txt` | Python dependencies |

## Quick start

### Google Colab

Open `notebooks/HVD_FAIR_Dublin.ipynb` in Colab and run all cells. The first cell installs any missing packages. The last cell zips `outputs/` and downloads it.

### Local

```bash
git clone https://github.com/Hastam25124901/HVD-FAIR-Dublin.git
cd HVD-FAIR-Dublin
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# either run the notebook
jupyter notebook notebooks/HVD_FAIR_Dublin.ipynb

# or run the scripts
cd src/hvd_fair
python run_all.py
```

The GTFS feed is large (several hundred MB unzipped), so the first download takes a while. Downloads are cached in `data/`, and every file's URL, time, size and SHA-256 hash is logged in `outputs/download_manifest.csv`.

## Pipeline

| Step | Script | Sub-question | What it does | Main outputs |
| --- | --- | --- | --- | --- |
| 1 | `s01_extract_metadata.py` | (a), (b) | Reads each data.gov.ie record (CKAN API), finds it on data.europa.eu, pulls MQA metrics and checks every resource link | `metadata_summary.csv`, `mqa_metrics.csv`, `resource_links.csv` |
| 2 | `s02_download_data.py` | (c) | Downloads GTFS, EPA INSPIRE GML, the EEA station register and hourly values, Small Area boundaries and Census SAPS | `download_manifest.csv` |
| 3 | `s03_clean.py` | (b), (c) | Fixes the EPA GML lat/lon axis order, averages EEA values per year, counts GTFS departures per stop, joins Census population, and reprojects everything to ITM (EPSG:2157) | `crs_log.csv` |
| 4 | `s04_fair_score.py` | (a), (b) | Scores 15 indicators from 0 to 2 with recorded evidence, and compares totals with MQA | `fair_scores.csv`, `fair_scores_long.csv`, `fair_heatmap.png` |
| 5 | `s05_integrate.py` | (c) | Matches EPA to EEA stations by location, counts stops, departures and residents within 400 m and 800 m of each Dublin station, and logs integration problems | `station_coverage.csv`, `integration_issues.csv`, `integration_map.png` |
| 6 | `s06_paper_stats.py` | (c) | Spearman correlations and the counts against the 2030 limits of Directive (EU) 2024/2881 quoted in the paper | statistics and figures |

## Headline results (live run, December 2026)

| Dataset | Rubric score (/30) | Rubric % | MQA % | Gap |
| --- | --- | --- | --- | --- |
| NTA GTFS | 18 | 60.0 | 70.0 | -10.0 |
| EPA air quality data (HVD) | 16 | 53.3 | 63.3 | -10.0 |
| EPA air quality stations (HVD) | 16 | 53.3 | 63.3 | -10.0 |
| Dublin City Council air pollution | 15 | 50.0 | 66.7 | -16.7 |
| Tailte Éireann Small Areas 2022 | 14 | 46.7 | 66.7 | -20.0 |

Every dataset scored lower on the evidence-based rubric than on MQA. The main integration barriers found were four different source coordinate systems, a swapped lat/lon axis order in the EPA GML, no shared station identifier between EPA and EEA (31 of 60 Dublin EPA stations matched by location), an "Air Quality Data - HVD" record that holds station metadata but no measured values, and a missing licence on one portal record.

## Settings to check before a fresh run (`config.py`)

- `SAPS_CSV_URL`: the CSO renames this file between releases. If the download fails, copy the "Small Area" CSV link from the CSO SAPS 2022 page.
- `SERVICE_DATE`: `None` picks the first Wednesday the GTFS feed covers. Set a fixed date to reproduce results exactly.
- `EEA_REQUEST`: covers 2024 verified data.
- `DUBLIN_BBOX` is a bounding box, so it also includes Bray, Celbridge and Leixlip stations.

`manual_scores.csv` overrides any automatic score, and every row needs a written justification.

## Data sources and attribution

All inputs are open data under CC BY 4.0 or the equivalent EEA reuse policy:

- National Transport Authority (NTA): GTFS static feed
- Environmental Protection Agency (EPA): air quality HVD records (INSPIRE GML)
- European Environment Agency (EEA): station register and air quality measurements
- Tailte Éireann: Small Area boundaries 2022
- Central Statistics Office (CSO): Census 2022 Small Area Population Statistics
- data.gov.ie and data.europa.eu (CKAN API, MQA)

Raw downloads are not stored in this repository; the scripts fetch them again. The code stores no personal data and does not call the GTFS-Realtime API.

## Licence

- Code (`src/`, `notebooks/`): MIT licence, see [LICENSE](LICENSE)
- Outputs and paper (`outputs/`, `paper/`): CC BY 4.0, see [LICENSE-DATA.md](LICENSE-DATA.md)
