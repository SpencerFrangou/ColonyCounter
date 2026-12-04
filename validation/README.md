# Validation against manual counting

This folder holds the protocol and scripts for comparing ColonyCounter's colony numbers
with blinded manual counts, the reference method for the clonogenic assay. The result
is a short validation paragraph (concordance, bias, limits of agreement) for the
README, the archived record and any manuscript that uses the software.

## What is compared

For each well, two quantities:

- the software's whole-well colony estimate `whole_well_equiv` from
  `per_well_metrics.csv` (colonies counted by centroid inside the analysed region, scaled
  to the whole growth surface);
- the mean of two independent manual counts of the whole well.

Agreement is summarised by Lin's concordance correlation coefficient, Pearson's r, the
mean difference (bias) and the 95% limits of agreement on the raw and the log scale
(Bland and Altman), and the proportion of wells within 10% and 20% of the manual mean.
Inter-rater agreement between the two manual counts is reported with the same
statistics plus ICC(2,1), so the software's error can be read against the error of the
reference method itself.

## Protocol

1. **Plates.** Use every plate that has already been analysed with the software, and
   add plates in other formats (12-, 24-, 96-well) if any stained plates exist. A minimum
   of 30 wells spanning low to high colony numbers gives usable limits of agreement; 60 or
   more is better. Record plate, well, cell line and condition exactly as in
   `PlateMap.xlsx`.
2. **Blinding.** Run `make_scoring_sheets.py` (below). It writes one workbook per rater
   with the wells in a different random order and a blank count column, and a separate
   key file that maps each row back to the plate and well. Raters do not see the
   software's output or each other's sheet.
3. **Counting.** Each rater counts, on the original scan displayed at 100% or on a print
   of it, every colony in the whole well, including colonies touching the wall. The usual
   convention applies: a colony is a discrete cluster of at least 50 cells; at 300 dpi a
   50-cell colony is about 0.3 mm across. Two colonies that touch are counted as two if
   each has its own centre of density. Raters enter the count and, optionally, a note
   (for example "confluent", "debris", "uneven staining"). Time per well is recorded by
   the sheet's timestamp column if the rater fills it, which gives a figure for the
   manual effort the software replaces.
4. **Software.** Run ColonyCounter on the same scans with the settings in the plate map,
   unchanged from the analysis run. Do not retune thresholds after seeing the manual
   counts.
5. **Analysis.** Run `agreement.py` with the results folder and the two filled sheets.
   It writes `agreement_summary.md`, `agreement_per_well.csv` and three figures:
   software versus manual mean with the identity line, Bland-Altman of software minus
   manual mean, and Bland-Altman of rater 1 minus rater 2.
6. **Reporting.** Copy the summary paragraph into the README validation section and the
   Zenodo description. Keep the filled sheets and the per-well table with the project;
   they are the record. Wells that disagree by more than 20% are listed in the summary;
   look at the QC overlay for each, note the cause (merged colonies, wall artefact,
   faint colonies below the OD threshold, debris) and, if it points to a fixable
   behaviour, open a GitHub issue.

## Scripts

```
# 1. scoring sheets (blind, randomised) from the plate map
python validation/make_scoring_sheets.py path/to/PlateMap.xlsx --out path/to/validation --raters AB CD

# 2. after counting: agreement statistics and figures
python validation/agreement.py path/to/Results --sheets path/to/validation/scoring_AB.xlsx path/to/validation/scoring_CD.xlsx \
    --key path/to/validation/scoring_key.csv --out path/to/validation
```

`agreement.py` can also take a single sheet (one rater) or a plain CSV with columns
`plate, well, count`; the inter-rater statistics are then omitted.

Both scripts depend only on the packages ColonyCounter already requires (pandas,
numpy, scipy, matplotlib, openpyxl).
