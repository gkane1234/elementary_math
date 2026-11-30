# Worksheet page breaks & fit-to-N-pages

## How to use

In **Worksheet settings** (left rail):

1. **Show page breaks** — toggles a print-layout preview under the interactive grid with dashed page markers and a repeating page-height guide. Markers are screen-only; print/PDF uses real page breaks.
2. **Target pages** — `Auto` keeps natural spacing. Choose `1`–`6` to tighten or spread layout toward that page count (questions only; answer key still starts on a new page).

Hint text under the controls reports estimated pages, tighten/spread, or overflow.

## Implementation

| Piece | Role |
| --- | --- |
| `components/WorksheetPageLayoutControls.tsx` | Settings UI |
| `components/WorksheetPageLayout.tsx` | Measures print layout, sets CSS vars, draws markers |
| `lib/worksheet-page-layout.ts` | Letter page constants + fit scale math |
| `app/globals.css` | `--ws-*-scale` vars, screen print preview, print styles |

Fit uses client-side height vs letter content height (11in − 1in margins ≈ 960px at 96dpi). Scales: space → gap → font → margin (tighten); space/gap (spread).

## Question size and row packing

The generator edits the letter print page itself. **Question size** sits on that page: `Default`, `Smaller` (85%), or `Small` (72%). Changing it updates the same page. The scale is `--ws-question-scale`, shared with the landing miniature.

Rows are packed from estimated prompt width against the letter content width (7.5in). A question shares the line when its scaled width fits in half the row and the row still has room (at most 3). A long prompt, a diagram, or a graph keeps the whole line. Default size still packs questions that are already narrow. An explicit 2- or 3-column sheet caps that count until the questions are made smaller.

## Limitations

- Approximation: KaTeX/images and `break-inside: avoid` can shift real print breaks vs preview markers.
- `@page` margin stays 0.5in in print; margin scale mainly affects screen preview padding.
- Overflow past min scales is not auto-fixed — reduce questions or increase columns.
- Row choice uses estimated width, not a live text measure. A long unbroken math run wraps inside its cell instead of drawing on top of the neighbor.
- Question size does not go below 72%.
