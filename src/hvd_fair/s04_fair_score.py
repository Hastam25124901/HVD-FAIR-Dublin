"""
Step 4 - FAIR + HVD scoring rubric (sub-questions a and b).

15 indicators, each scored 0 (absent), 1 (partial) or 2 (met):
  12 FAIR indicators adapted from the GO FAIR principles, measured on DCAT-AP metadata
   3 HVD indicators from Implementing Regulation (EU) 2023/138
Max total = 30.

Each score is computed from evidence written by step 1 (CKAN record, MQA metrics,
live link checks). The rule and the evidence are saved next to every score, so a
reader can audit it. Author judgements go in manual_scores.csv, which overrides the
automatic value and must carry a justification (also used for datasets that are not
on data.gov.ie, e.g. EEA or CSO SAPS).

Writes:
  outputs/fair_scores_long.csv   dataset x indicator, with rule and evidence
  outputs/fair_scores.csv        one row per dataset, subtotals, % and MQA %
  outputs/fair_heatmap.png       figure for the paper
"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

import config

OPEN_LICENCES = {"cc-by-4.0", "cc-by", "cc0-1.0", "cc-zero", "odc-pddl", "odc-by"}
API_FORMATS = {"API", "JSON", "WFS", "WMS", "OGC", "ARCGIS GEOSERVICES REST API", "SPARQL"}
BULK_FORMATS = {"CSV", "ZIP", "CSV.ZIP", "GEOJSON", "XML", "GML", "SHP", "XLSX", "PARQUET", "ODS"}

INDICATORS = [
    # code, group, short description
    ("F1", "F", "Globally unique, persistent identifier"),
    ("F2", "F", "Rich metadata (description and keywords)"),
    ("F3", "F", "Metadata names the data's access/download URL"),
    ("F4", "F", "Indexed in national and EU catalogues"),
    ("A1", "A", "Retrievable over HTTPS (links resolve)"),
    ("A2", "A", "Access conditions declared"),
    ("I1", "I", "Machine-interpretable, non-proprietary format"),
    ("I2", "I", "Controlled vocabularies (format, media type, rights)"),
    ("I3", "I", "Qualified references (spatial, temporal, related)"),
    ("R1.1", "R", "Clear, known licence"),
    ("R1.2", "R", "Provenance and update information"),
    ("R1.3", "R", "Meets a community standard"),
    ("HVD1", "HVD", "Licence CC BY 4.0 or more open (Art. 4)"),
    ("HVD2", "HVD", "API and bulk download (Art. 3, Annex)"),
    ("HVD3", "HVD", "HVD category + applicable legislation in DCAT-AP HVD"),
]


def passed(mqa, key, metric, level=None):
    sel = mqa[(mqa.key == key) & (mqa.metric == metric)]
    if level:
        sel = sel[sel.level == level]
    return bool(sel.passed.any()) if len(sel) else False


def val(x):
    """Blank-safe string: NaN/None -> ''."""
    return "" if x is None or (isinstance(x, float) and pd.isna(x)) else str(x).strip()


def score_dataset(row, mqa, links, ds_cfg):
    k = row["key"]
    p = lambda m, lvl=None: passed(mqa, k, m, lvl)  # noqa: E731
    lic = val(row.get("license_id")).lower()
    formats = {f.strip().upper() for f in val(row.get("formats")).split(";") if f.strip()}
    lk = links[links.key == k]
    ok_links = lk[(pd.to_numeric(lk.http_status, errors="coerce") == 200) & lk.url.astype(str).str.startswith("https")]
    s = {}

    # F1
    if p("admsIdentifierAvailability"):
        s["F1"] = (2, "adms:identifier present")
    elif pd.notna(row.get("eu_id")):
        s["F1"] = (1, "only portal URI, no adms:identifier")
    else:
        s["F1"] = (0, "no identifier found")
    # F2
    rich = int(row["description_chars"] >= 200) + int(row["n_tags"] >= 3)
    s["F2"] = (int(rich), f"{row['description_chars']} chars description, {row['n_tags']} keywords")
    # F3
    if p("downloadUrlAvailability", "distribution"):
        s["F3"] = (2, "dcat:downloadURL on distributions")
    elif len(lk):
        s["F3"] = (1, "accessURL only")
    else:
        s["F3"] = (0, "no distribution URL")
    # F4
    s["F4"] = (1 + int(pd.notna(row.get("eu_id"))), "data.gov.ie" + (" + data.europa.eu" if pd.notna(row.get("eu_id")) else " only"))
    # A1
    if len(lk) and len(ok_links) == len(lk):
        s["A1"] = (2, f"{len(ok_links)}/{len(lk)} links HTTPS 200")
    elif len(ok_links):
        s["A1"] = (1, f"{len(ok_links)}/{len(lk)} links HTTPS 200")
    else:
        s["A1"] = (0, f"0/{len(lk)} links HTTPS 200")
    # A2
    a2 = p("accessRightsAvailability") + p("accessRightsVocabularyAlignment")
    s["A2"] = (a2, "dct:accessRights " + ("present" if a2 else "missing") + (", from EU vocabulary" if a2 == 2 else ""))
    # I1
    if p("formatMediaTypeMachineInterpretable", "distribution") and p("formatMediaTypeNonProprietary", "distribution"):
        s["I1"] = (2, "machine-interpretable and non-proprietary")
    elif p("formatMediaTypeMachineInterpretable", "distribution") or p("formatMediaTypeNonProprietary", "distribution"):
        s["I1"] = (1, "one of machine-interpretable / non-proprietary")
    else:
        s["I1"] = (0, "MQA: neither (format label not from vocabulary)")
    # I2
    vocab = ["formatFromVocabulary", "mediaTypeFromVocabulary", "accessRightsVocabularyAlignment", "knownLicence"]
    n = sum(p(m) for m in vocab)
    s["I2"] = (2 if n >= 3 else 1 if n >= 1 else 0, f"{n}/4 vocabulary checks passed")
    # I3
    refs = [m for m in ("spatialAvailability", "temporalAvailability", "relationAvailability") if p(m)]
    s["I3"] = (2 if len(refs) >= 2 else 1 if refs else 0, "present: " + (", ".join(refs) or "none"))
    # R1.1
    if lic and p("knownLicence", "distribution"):
        s["R1.1"] = (2, f"{lic}, recognised by MQA")
    elif lic:
        s["R1.1"] = (1, f"{lic} on dataset, not recognised at distribution level")
    else:
        s["R1.1"] = (0, "no licence on the record")
    # R1.2
    if p("provenanceAvailability") and val(row.get("metadata_modified")):
        s["R1.2"] = (2, "dct:provenance + modified date")
    elif val(row.get("metadata_modified")):
        s["R1.2"] = (1, f"modified {row['metadata_modified']}, no provenance statement")
    else:
        s["R1.2"] = (0, "none")
    # R1.3 (author judgement from config; override in manual_scores.csv if needed)
    std = ds_cfg.get("standard", "none declared")
    s["R1.3"] = (0 if std == "none declared" else 2, f"standard: {std}")
    # HVD1
    if lic in OPEN_LICENCES:
        s["HVD1"] = (2, lic)
    elif lic:
        s["HVD1"] = (1, f"{lic} (not CC BY 4.0-compatible)")
    else:
        s["HVD1"] = (0, "licence blank on portal")
    # HVD2
    has_api = bool(formats & API_FORMATS) or any("api" in str(u).lower() or "wfs" in str(u).lower() for u in lk.url)
    has_bulk = bool(formats & BULK_FORMATS)
    s["HVD2"] = (int(has_api) + int(has_bulk), f"API={'yes' if has_api else 'no'}, bulk={'yes' if has_bulk else 'no'}")
    # HVD3
    national = bool(val(row.get("hvd_category"))) and bool(val(row.get("applicable_legislation")))
    eu = p("applicableLegislationAvailability")
    s["HVD3"] = (int(national) + int(eu),
                 f"data.gov.ie tags {'yes' if national else 'no'}; data.europa.eu applicableLegislation {'yes' if eu else 'no'}")
    return s


def main():
    meta = pd.read_csv(config.OUT_DIR / "metadata_summary.csv")
    mqa = pd.read_csv(config.OUT_DIR / "mqa_metrics.csv")
    links = pd.read_csv(config.OUT_DIR / "resource_links.csv")
    cfg = {d["key"]: d for d in config.DATASETS}

    rows = []
    for _, r in meta.iterrows():
        for code, (score, evidence) in score_dataset(r, mqa, links, cfg.get(r["key"], {})).items():
            rows.append({"key": r["key"], "indicator": code, "score": score,
                         "evidence": evidence, "source": "auto"})
    long = pd.DataFrame(rows)

    manual_path = config.ROOT / "manual_scores.csv"
    if not manual_path.exists():
        pd.DataFrame(columns=["key", "indicator", "score", "justification"]).to_csv(manual_path, index=False)
        print(f"created empty {manual_path.name} for author overrides")
    manual = pd.read_csv(manual_path)
    for _, m in manual.iterrows():
        mask = (long.key == m.key) & (long.indicator == m.indicator)
        if mask.any():
            long.loc[mask, ["score", "evidence", "source"]] = [int(m.score), m.justification, "manual"]
        else:
            long.loc[len(long)] = [m.key, m.indicator, int(m.score), m.justification, "manual"]

    groups = {c: g for c, g, _ in INDICATORS}
    long["group"] = long.indicator.map(groups)
    long.to_csv(config.OUT_DIR / "fair_scores_long.csv", index=False)

    wide = long.pivot_table(index="key", columns="indicator", values="score", aggfunc="first")
    wide = wide[[c for c, _, _ in INDICATORS if c in wide.columns]]
    for g in ["F", "A", "I", "R", "HVD"]:
        cols = [c for c, gg, _ in INDICATORS if gg == g and c in wide.columns]
        wide[f"{g}_total"] = wide[cols].sum(axis=1)
    wide["total_30"] = wide[[c for c, _, _ in INDICATORS if c in wide.columns]].sum(axis=1)
    wide["rubric_pct"] = (100 * wide["total_30"] / 30).round(1)
    m = meta.set_index("key")
    wide["mqa_pct"] = (100 * m["mqa_dataset_score"] / m["mqa_dataset_max"]).round(1)
    wide["gap_vs_mqa_pts"] = (wide["rubric_pct"] - wide["mqa_pct"]).round(1)
    wide.to_csv(config.OUT_DIR / "fair_scores.csv")
    print(wide[["F_total", "A_total", "I_total", "R_total", "HVD_total", "total_30", "rubric_pct", "mqa_pct"]])

    # Heatmap for the paper (indicators x datasets)
    codes = [c for c, _, _ in INDICATORS if c in wide.columns]
    labels = [cfg.get(k, {}).get("label", k) for k in wide.index]
    fig, ax = plt.subplots(figsize=(7.2, 0.45 * len(wide) + 1.4))
    im = ax.imshow(wide[codes].values, cmap="RdYlGn", vmin=0, vmax=2, aspect="auto")
    ax.set_xticks(range(len(codes)), codes, rotation=90, fontsize=8)
    ax.set_yticks(range(len(labels)), labels, fontsize=8)
    for i in range(len(wide)):
        for j, c in enumerate(codes):
            ax.text(j, i, int(wide.iloc[i][c]), ha="center", va="center", fontsize=7)
    cb = fig.colorbar(im, ax=ax, ticks=[0, 1, 2], fraction=0.03)
    cb.ax.set_yticklabels(["0 absent", "1 partial", "2 met"], fontsize=7)
    ax.set_title("FAIR and HVD rubric scores by dataset", fontsize=9)
    fig.tight_layout()
    fig.savefig(config.OUT_DIR / "fair_heatmap.png", dpi=300)
    plt.close(fig)                  # shown once, by the display() in the next cell
    print("wrote fair_scores.csv, fair_scores_long.csv, fair_heatmap.png")


if __name__ == "__main__":
    main()
