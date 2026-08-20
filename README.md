# Extract App Design System

A local-first Codex skill that turns one or more app screenshots into a conservative, evidence-linked draft design system.

It inventories screenshot sources, separates app UI from system chrome and content media, measures visible geometry at a normalized 390 px viewport, and produces a reviewable package without inventing hidden states or unsupported components.

## Output

```text
design-system/
├── DESIGN.md
├── design-tokens.json
├── design-tokens.css
├── design-preview.html
├── design-preview-assets/
├── extraction-evidence.md
├── design-overrides.md
└── source-manifest.json
```

## Install

Clone the repository into the project-local Codex skills directory:

```bash
git clone https://github.com/jieqinghua/extract-app-design-system.git \
  .agents/skills/extract-app-design-system
```

Then ask Codex to extract a design system from a local screenshot directory or attached images.

## Requirements

- Python 3.12 or newer
- Node.js for optional typography fitting and reconstruction comparison
- macOS with Apple Vision for optional local OCR via `vision_ocr.swift`

## Privacy and evidence boundaries

- Screenshot processing is local-first.
- Images must not be sent to a cloud vision model without explicit consent in the current interaction.
- Every emitted token and component must resolve to visible screenshot evidence.
- Generated packages stay `draft` until the user confirms the review.

See [SKILL.md](SKILL.md) for the complete workflow and non-negotiable rules.

## Test

```bash
python3 -m unittest discover -s tests -p 'test_*.py' -v
```

The current version passes 56 regression tests with Python 3.12.
