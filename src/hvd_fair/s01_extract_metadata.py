"""
Step 1 - Extract catalogue metadata (sub-questions a and b).

For each dataset in config.DATASETS:
  * data.gov.ie CKAN record (DCAT-AP fields incl. hvd_category, applicable_legislation)
  * the same record as harvested by data.europa.eu, and its MQA (Metadata Quality
    Assessment) result for the dataset and each distribution
  * a live HTTP check of every resource link

Writes:
  data/metadata/<key>_ckan.json, <key>_mqa.json   raw API answers (kept for reproducibility)
  outputs/metadata_summary.csv                      one row per dataset
  outputs/mqa_metrics.csv                           one row per dataset x MQA metric
  outputs/resource_links.csv                        one row per resource link check
"""
import pandas as pd
import requests

import config
from utils import SESSION, get, save_json

META_DIR = config.DATA_DIR / "metadata"
META_DIR.mkdir(exist_ok=True)


def ckan_package(name):
    r = get(f"{config.CKAN_API}/package_show", params={"id": name})
    return r.json()["result"]


def find_eu_dataset_id(pkg):
    """Find the data.europa.eu id of a data.gov.ie record.

    The portal re-uses the CKAN UUID for most records; if that fails we search by title
    and keep the hit whose catalogue is data-gov-ie.
    """
    candidates = [pkg["id"]]
    r = get(config.EU_SEARCH_API, params={"q": pkg["title"], "filter": "dataset", "limit": 20})
    for hit in r.json()["result"]["results"]:
        if (hit.get("catalog") or {}).get("id") != config.EU_CATALOGUE_ID:
            continue
        titles = hit.get("title") or {}
        title = titles.get("en") if isinstance(titles, dict) else titles
        if title and title.strip().lower() == pkg["title"].strip().lower():
            candidates.insert(0, hit["id"])
    for cid in candidates:
        try:
            m = SESSION.get(f"{config.EU_MQA_API}/{cid}", timeout=config.TIMEOUT)
            if m.ok and m.json().get("result", {}).get("count", 0) > 0:
                return cid, m.json()
        except requests.RequestException:
            continue
    return None, None


def flatten_mqa(key, mqa):
    """One row per metric. Distribution metrics are 'passed' if ANY distribution passes."""
    rows = []
    res = mqa["result"]["results"][0]
    for m in res["dataset"].get("metrics", []):
        rows.append({"key": key, "level": "dataset", "metric": m["metric"],
                     "dimension": m.get("dimension"), "weight": m.get("weight"),
                     "passed": (m.get("score") or 0) > 0})
    dist_pass = {}
    for d in res.get("distributions", []):
        for m in d.get("metrics", []):
            k = (m["metric"], m.get("dimension"), m.get("weight"))
            dist_pass[k] = dist_pass.get(k, False) or (m.get("score") or 0) > 0
    for (metric, dim, w), ok in dist_pass.items():
        rows.append({"key": key, "level": "distribution", "metric": metric,
                     "dimension": dim, "weight": w, "passed": ok})
    return rows, res


def check_link(url):
    """HTTP status of a resource link (HEAD, falling back to a streamed GET)."""
    try:
        r = SESSION.head(url, allow_redirects=True, timeout=30)
        if r.status_code in (403, 405) or r.status_code >= 500:
            r = SESSION.get(url, stream=True, allow_redirects=True, timeout=30)
            r.close()
        return r.status_code, r.headers.get("Content-Type", "")
    except requests.RequestException as exc:
        return None, type(exc).__name__


def main():
    summary, metrics, links = [], [], []
    for ds in config.DATASETS:
        key = ds["key"]
        print(f"[{key}]")
        if not ds["ckan_id"]:
            continue
        pkg = ckan_package(ds["ckan_id"])
        save_json(pkg, META_DIR / f"{key}_ckan.json")

        eu_id, mqa = find_eu_dataset_id(pkg)
        mqa_score = mqa_max = None
        if mqa:
            save_json(mqa, META_DIR / f"{key}_mqa.json")
            rows, res = flatten_mqa(key, mqa)
            metrics.extend(rows)
            mqa_score = res["dataset"].get("score")
            mqa_max = res["dataset"].get("maxScore")
        else:
            print("  ! not found on data.europa.eu")

        for r in pkg.get("resources", []):
            status, ctype = check_link(r.get("url", ""))
            links.append({"key": key, "format": r.get("format"), "url": r.get("url"),
                          "http_status": status, "content_type": ctype})

        summary.append({
            "key": key,
            "title": pkg.get("title"),
            "publisher": (pkg.get("organization") or {}).get("title"),
            "ckan_id": pkg.get("id"),
            "eu_id": eu_id,
            "license_id": pkg.get("license_id") or "",
            "license_title": pkg.get("license_title") or "",
            "description_chars": len(pkg.get("notes") or ""),
            "n_tags": len(pkg.get("tags") or []),
            "n_resources": len(pkg.get("resources") or []),
            "formats": ";".join(sorted({(r.get("format") or "?").upper() for r in pkg.get("resources", [])})),
            "hvd_category": ";".join(pkg.get("hvd_category") or []) if isinstance(pkg.get("hvd_category"), list) else (pkg.get("hvd_category") or ""),
            "applicable_legislation": ";".join(pkg.get("applicable_legislation") or []) if isinstance(pkg.get("applicable_legislation"), list) else (pkg.get("applicable_legislation") or ""),
            "spatial": pkg.get("spatial") or pkg.get("spatial_uri") or "",
            "temporal_start": pkg.get("temporal_start") or "",
            "metadata_modified": (pkg.get("metadata_modified") or "")[:10],
            "mqa_dataset_score": mqa_score,
            "mqa_dataset_max": mqa_max,
        })

    pd.DataFrame(summary).to_csv(config.OUT_DIR / "metadata_summary.csv", index=False)
    pd.DataFrame(metrics).to_csv(config.OUT_DIR / "mqa_metrics.csv", index=False)
    pd.DataFrame(links).to_csv(config.OUT_DIR / "resource_links.csv", index=False)
    print("wrote metadata_summary.csv, mqa_metrics.csv, resource_links.csv")


if __name__ == "__main__":
    main()
