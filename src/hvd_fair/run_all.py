"""Run the whole workflow in order: python run_all.py"""
import runpy

for step in ["s01_extract_metadata", "s02_download_data", "s03_clean", "s04_fair_score", "s05_integrate",
             "s06_paper_stats"]:
    print(f"\n===== {step} =====")
    runpy.run_module(step, run_name="__main__")
