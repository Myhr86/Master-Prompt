# Example output: default 48-piece capsule (seed 7)

Generated with `python -m puzzlegen generate`. Only the print-ready 3MF plates, docs, renders and
the viewer are committed; the full set (individual STLs, assembled/exploded STL/GLB, calibration
STLs, stand STLs) is regenerated identically from `config.used.yaml`.

* `ASSEMBLY.md` — assembly instructions
* `validation_report.md` — every computational check (all PASS)
* `viewer.html` — interactive 3D viewer (open in a browser, works offline)
* `plates/` — the 48 pieces packed on two 220×220 beds, print-oriented
* `calibration/` — clearance coupons 0.10–0.35 mm (print these first)
* `stand/` — display stand

Physical fit and durability are **unverified** until printed and tested.
