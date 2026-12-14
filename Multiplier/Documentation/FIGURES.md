# Architecture figures and publication use

These figures are vector-native architecture drawings of the actual current design. They distinguish shared selected-region arithmetic from four independent lanes, show the normalized region geometry and describe the implemented timing/power measurement boundary. They are not automatically inferred netlists; use the linked RTL and implemented physical maps when investigating gates or placement.

## Deliverables

| Figure | Editable vector | Paper PDF | Preview |
| --- | --- | --- | --- |
| Three architecture variants | [SVG](figures/architecture_variants.svg) | [PDF](figures/architecture_variants.pdf) | [PNG](figures/architecture_variants.png) |
| Operand regions and centers | [SVG](figures/region_map.svg) | [PDF](figures/region_map.pdf) | [PNG](figures/region_map.png) |
| Selected WIDTH=24 datapath | [SVG](figures/selected_region_datapath.svg) | [PDF](figures/selected_region_datapath.pdf) | [PNG](figures/selected_region_datapath.png) |
| One fixed-center independent lane | [SVG](figures/fixed_lane_datapath.svg) | [PDF](figures/fixed_lane_datapath.pdf) | [PNG](figures/fixed_lane_datapath.png) |
| Registered FPGA measurement flow | [SVG](figures/fpga_measurement_flow.svg) | [PDF](figures/fpga_measurement_flow.pdf) | [PNG](figures/fpga_measurement_flow.png) |

The [Python source](generate_architecture_figures.py) is the authoritative editable drawing specification. Regenerate with:

```bash
python3 Multiplier/Documentation/generate_architecture_figures.py
```

## ISCA-oriented presentation choices

ISCA does not prescribe a unique multiplier block diagram or certify architecture figures. These assets use vector PDF/SVG, consistent arrows and labels, grayscale-safe contrast and explicit computation/measurement boundaries.

The current [ISCA 2027 submission guidelines](https://iscaconf.org/isca2027/submit/guidelines.php), checked on 7 November 2026, require the ACM `sigconf` review template. They require legible figures, in-text references and grayscale-distinguishable colors. Use the official template's actual `\columnwidth` and `\textwidth`; do not modify its margins to fit an existing figure.

The existing assets were generated at legacy widths of 3.5 inches (region map) and 7.25 inches (other figures), with approximately 8–9 point labels at those sizes. Those dimensions are asset-generation choices, not ISCA 2027 geometry requirements. Check the effective label size after scaling into ACM columns and reflow or regenerate any figure that becomes difficult to read. PDF embeds TrueType text; SVG retains editable text. PNG previews are 300 dpi; prefer vector PDF in the manuscript. Use an external paper caption.

Example two-column integration:

```latex
\begin{figure*}[t]
  \centering
  \includegraphics[width=\textwidth]{figures/architecture_variants.pdf}
  \caption{Approx-T architecture variants. The selected-region design
  accepts one operand pair and shares correction arithmetic; the
  four-computation design exposes four independent fixed-center lanes.}
  \label{fig:approx-t-architectures}
\end{figure*}
```

Use `figure` and `\columnwidth` for `region_map.pdf`. View the exported PDF at its final printed dimensions and verify the target venue’s current formatting before submission. The project diagrams are suitable source assets, not a claim of conference acceptance or formal compliance certification.

## Logical diagrams versus physical images

The drawings above explain computation. The per-configuration physical images under `Multiplier/FPGA/images/` depict actual final placed cells and routed-PIP occupancy. They are linked per result in [ALL_RESULTS.md](ALL_RESULTS.md). Those images are implementation evidence for the recorded target part, not physical board photographs. Missing/failed exports remain explicitly absent in the results appendix.
