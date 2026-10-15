# Package content contract

Use this contract whenever creating, updating, or validating a package.

## One structured source

`design-tokens.json` is the canonical structured model. Do not maintain product rules independently in multiple outputs.

For schema `0.5`, all geometry is expressed in logical points (`pt`) and every dimensional token traces to instance measurements. `source.normalization` covers every screenshot and records its detected App viewport and its own `pxPerPt` scale. Temporary reconstruction HTML, screenshots, and diffs are calibration artifacts and must not be copied into the package.

- `DESIGN.md` is the complete normative projection for humans and coding agents.
- `design-preview.html` is the visual projection of the same normative model.
- `design-tokens.css` is the implementation projection of CSS-compatible tokens.
- `extraction-evidence.md` is the detailed provenance ledger.
- `design-overrides.md` is user-owned correction input and must never be overwritten.

Generate `DESIGN.md` and Preview from `design-tokens.json`. Validation must fail when a generated projection is stale.

## DESIGN.md coverage

Include all of these sections, even when the screenshots do not provide evidence. Use `unknown` or `not observed` instead of invented guidance:

1. Overview and scope
2. Design principles
3. Token architecture
4. Colors
5. Typography
6. Layout and spacing
7. Shapes, borders, and elevation
8. Iconography and imagery
9. Motion
10. Components
11. Patterns and templates
12. Accessibility
13. Localization
14. Themes and platform variants
15. Evidence summary
16. Conflicts and unknowns
17. Do's and Don'ts
18. Versioning and deprecation

Every emitted token, variant, and component property is normative and must appear in `DESIGN.md`. Keep raw coordinates and the full observation ledger out of `DESIGN.md`.

## Preview relationship

Preview must visualize every emitted token and component from `DESIGN.md`, or show an explicit evidence-only representation when a truthful visual cannot be generated. It must not introduce a product token, component, state, anatomy, behavior, principle, or pattern absent from `DESIGN.md`.

Preview may add reviewer-only information:

- source screenshots and highlighted evidence regions;
- evidence state and confidence;
- automatic metadata detection;
- conflicts, unknowns, and exclusion summaries;
- viewer chrome needed for navigation, language switching, and inspection.

Reviewer chrome is not product design. Keep its colors and geometry isolated from product tokens.

## Coverage identity

Use stable English paths such as `colors.accent`, `typography.body-md`, and `components.search-field`. Generated `DESIGN.md` and Preview must carry the same paths so validation can prove coverage. Sources and evidence may add detail to a path but may not create a new normative path.
