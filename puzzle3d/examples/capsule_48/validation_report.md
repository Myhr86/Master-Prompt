# Validation report — capsule_48

- **name**: capsule_48
- **shape**: capsule
- **pieces**: 48
- **clearance**: 0.2
- **seed**: 7
- **layout**: 48 pieces = 2 caps + rings [6, 8, 9, 9, 8, 6] | 124 edges, 78 vertices
- **repairs**: 15
- **validation_seconds**: 45.3
- **generation_time_s**: 103.2

**Summary:** {'PASS': 1989, 'INFO': 12}  →  **PASS**

| Check | Scope | Status | Value | Limit | Detail |
|---|---|---|---|---|---|
| topology | global | PASS |  |  | every edge shared by exactly two faces with opposite orientation |
| topology | global | PASS |  |  | all face loops closed |
| topology | global | PASS |  |  | Euler characteristic V-E+F = 2 (closed genus-0 surface) |
| connector pairing (shared curve, one male + one female) | 124 items | PASS |  |  | 124 items all PASS |
| edges with knobs | global | INFO | 106 |  | 106 of 124 edges carry a connector (edges < 14.0 mm stay plain) |
| piece has interlocking connectors | 48 items | PASS | min 4 / max 6 | >=2 | 48 items all PASS |
| min connector neck at visible face [mm] | global | PASS | 3.293 | 2.6 |  |
| min connector neck on wall [mm] | global | PASS | 3.893 | 2.6 |  |
| knob undercut per side [mm] | global | PASS | 1.3 | >=0.8 |  |
| shell thickness under numbers [mm] | global | PASS | 1.95 | 1.2000000000000002 |  |
| final-piece detent interference [mm] | global | INFO | 0.18 |  | elastic snap; requires print testing |
| watertight | 97 items | PASS | min 1 / max 1 |  | 97 items all PASS |
| winding consistent | 97 items | PASS |  |  | 97 items all PASS |
| outward orientation (volume > 0) | 97 items | PASS | min 402.2 / max 8.415e+04 |  | 97 items all PASS |
| single connected body | 97 items | PASS | min 1 / max 1 | 1 | 97 items all PASS |
| genus (topological holes) | 97 items | PASS | min 0 / max 1 | 0 | 97 items all PASS |
| degenerate triangles | 97 items | PASS | min 0 / max 0 | 0 | 97 items all PASS |
| shortest edge [mm] | 97 items | PASS | min 2.318e-05 / max 0.1723 | >1e-5 | 97 items all PASS |
| duplicate vertices | 97 items | PASS | min 0 / max 0 | 0 | 97 items all PASS |
| duplicate faces | 97 items | PASS | min 0 / max 0 | 0 | 97 items all PASS |
| manifold kernel accepts mesh | 97 items | PASS |  |  | 97 items all PASS |
| self-intersections | 97 items | PASS | min 0 / max 0 | 0 | 97 items all PASS |
| min feature width (outer face) | 48 items | PASS | min 0 / max 0 | >= 2.6 mm | 48 items all PASS |
| min feature width (inner face) | 48 items | PASS | min 0 / max 0 | >= 2.6 mm | 48 items all PASS |
| sampled wall thickness [mm] | 48 items | PASS | min 1.95 / max 2.401 | >= 1.90 | 48 items all PASS |
| label size (fraction of nominal text height) | 48 items | PASS | min 0.71 / max 1 | >= 0.7 | 48 items all PASS |
| no interference between assembled neighbours [mm^3] | 124 items | PASS | min 0 / max 0 | <1e-3 | 124 items all PASS |
| detent bump-to-dimple clearance [mm] | 6 items | PASS | min 0.09887 / max 0.09908 | >0.05 | 6 items all PASS |
| min gap between neighbours [mm] | 124 items | PASS | min 0.1789 / max 0.1997 | >= 0.140 | 124 items all PASS |
| no interference between non-adjacent pieces | 46 bbox-overlapping pairs | PASS |  |  |  |
| wall gap 99th percentile [mm] | global | PASS | 0.2002 | <= 0.330 |  |
| wall gap maximum [mm] (visible seam) | global | PASS | 0.4759 | <= 0.600 | largest gaps occur at piece corners (corner trimming) |
| wall gap median [mm] | global | INFO | 0.2 | 0.2 |  |
| final-piece pull boss diameter [mm] | global | INFO | 9 | 9.0 |  |
| material coverage of ideal shell | global | PASS | 0.9629 | 0.93..1.0 | volume lost to clearance gaps, chamfers and engraved numbers |
| assembled outside diameter [mm] | global | PASS | 90 | 90.0 |  |
| assembled height [mm] | global | PASS | 150 | 150.0 |  |
| outer faces on exact surface (max |sd| of closest vertex) | global | PASS | 0 |  |  |
| insertion path collision-free [mm^3] | 48 items | PASS | min 0 / max 0 | <1e-3 | 48 items all PASS |
| final piece removable outward (rigid geometry) | #48 | PASS | 0 | <1e-3 |  |
| seated: cannot be pushed inward [mm^3 overlap] | 48 items | PASS | min 0.06189 / max 4.904 | >0.02 | 48 items all PASS |
| locked tangentially [mm^3 overlap, weakest dir] | 48 items | PASS | min 29.96 / max 65.27 | >0.05 | 48 items all PASS |
| locked against outward pull-out [mm^3 overlap] | 47 items | PASS | min 0.02035 / max 2.673 | >1e-3 | 47 items all PASS |
| lock engagement depth [mm] | 47 items | PASS | min 0.2689 / max 1.56 | >=0.1 | 47 items all PASS |
| stand ↔ puzzle interference [mm³] | stand | PASS | 0 | <1e-3 |  |
| stand ↔ puzzle min gap [mm] | stand | PASS | 0.5966 | >0.1 |  |
| stand height | stand | INFO | 26 |  |  |
| stand base_circumradius | stand | INFO | 42 |  |  |
| stand top_circumradius | stand | INFO | 32.58 |  |  |
| stand cradle_rim_radius | stand | INFO | 27.6 |  |  |
| stand cradle_depth | stand | INFO | 9 |  |  |
| stand puzzle_lift | stand | INFO | 92 |  |  |
| stand tip_angle_deg | stand | INFO | 22.9 |  |  |
| stand volume_cm3 | stand | INFO | 84.2 |  |  |
| calibration regions generated | calibration | PASS | cylinder, final_lock, pole, transition |  |  |
| calibration pair interference [mm³] | 24 items | PASS | min 0 / max 0 | <1e-3 | 24 items all PASS |
| calibration pair min gap [mm] | 24 items | PASS | min 0.08435 / max 0.3408 | [0.070, 0.150] | 24 items all PASS |

## Not computationally verifiable — requires physical print testing

- Actual fit and friction of the connectors (printer accuracy, material shrinkage) → use the calibration set.
- Strength and fatigue of knob necks; layer adhesion; repeated assembly/disassembly durability.
- Detent snap force and whether the final piece is retained when the puzzle is lifted.
- Elastic behaviour, creep (PLA) and humidity effects; surface quality after support removal.
- Print orientation success (warping, support removal) on your specific printer.

*Physical fit and durability are UNVERIFIED until printed and tested.*
