#!/usr/bin/env python3
"""Blinded scoring sheets for manual colony counts.

Reads the plate map, lists every labelled well, and writes one workbook per rater with
the wells in an independent random order and without cell line or condition, plus a key
file that maps each sheet row back to plate and well. Raters never see the key, each
other's sheet, or the software output.

Usage:
    python validation/make_scoring_sheets.py PlateMap.xlsx --out validation_dir --raters AB CD [--seed 1]
"""
import argparse, os, sys
import numpy as np, pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from colonycounter.cfa_platemap import read_platemap  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("platemap"); ap.add_argument("--out", required=True)
    ap.add_argument("--raters", nargs="+", default=["R1", "R2"], help="rater initials, one sheet each")
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    W, _, _, settings = read_platemap(a.platemap)
    if W.empty: sys.exit("no labelled wells in the plate map")
    os.makedirs(a.out, exist_ok=True)
    rng = np.random.default_rng(a.seed)
    head = Font(bold=True); fill = PatternFill("solid", fgColor="E8F0FE")
    key_rows = []
    for rater in a.raters:
        order = rng.permutation(len(W))
        wb = Workbook(); ws = wb.active; ws.title = "Counts"
        ws.append([f"Manual colony counts, rater {rater}. Count every colony in the whole well on the original scan at 100% "
                   f"(colony = discrete cluster of at least 50 cells, about 0.3 mm at 300 dpi; touching colonies with "
                   f"separate centres count separately). Do not consult the software output. Fill Count; Notes and Time are optional."])
        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=6); ws["A1"].alignment = Alignment(wrap_text=True)
        ws.row_dimensions[1].height = 60
        ws.append(["Item", "Image file", "Well", "Count", "Notes", "Time (hh:mm)"])
        for c in ws[2]: c.font = head; c.fill = fill
        for k, idx in enumerate(order, start=1):
            r = W.iloc[idx]
            ws.append([f"{rater}-{k:03d}", r.file, r.well, None, None, None])
            key_rows.append(dict(rater=rater, item=f"{rater}-{k:03d}", plate=r.plate, well=r.well, line=r.line, condition=r.condition))
        for col, w in zip("ABCDEF", (10, 34, 8, 10, 40, 14)): ws.column_dimensions[col].width = w
        ws.freeze_panes = "A3"
        path = os.path.join(a.out, f"scoring_{rater}.xlsx"); wb.save(path); print("wrote", path, f"({len(W)} wells)")
    key = pd.DataFrame(key_rows); kp = os.path.join(a.out, "scoring_key.csv"); key.to_csv(kp, index=False)
    print("wrote", kp, "(keep this away from the raters until counting is finished)")
    print(f"plate format {settings.get('plate_format', 6)}-well; {W.plate.nunique()} plates, {len(W)} wells, {len(a.raters)} raters")


if __name__ == "__main__":
    main()
