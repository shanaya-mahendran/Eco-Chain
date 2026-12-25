# EcoChain Lanka — Architecture Folder

Everything for the architectural diagrams lives in this folder. Nothing in the project root was moved or modified by this work. (Older, superseded drafts from an earlier pass — `overview.md` here and `overall_system.md` in the project root — were left where they were; the canonical document is `docs/EcoChain-System-Architecture.md`.)

## Structure

```
Overall_Architecture/
├── README.md                     ← this file
├── docs/
│   └── EcoChain-System-Architecture.md   ← read first: overall system + each of the 8 systems
├── diagrams/                     ← the deliverables: 9 standalone interactive HTML diagrams
├── sources/                      ← editable Archify JSON source for every diagram
├── work/                         ← working files only (extracted PDF text, validation receipts, repair evidence)
└── tools/
    └── archify/                  ← vendored Archify (github.com/tt-a1i/archify, v3.2.0) used to render
```

## The diagrams

Open any file in [diagrams/](diagrams/) in a browser — each one is self-contained (dark/light theme, focus, path tracing, export to PNG/WebP, print to PDF).

| # | Diagram | System |
|---|---------|--------|
| 00 | [00-overall-system.html](diagrams/00-overall-system.html) | Whole platform (four-sided marketplace) |
| 01 | [01-household-interface.html](diagrams/01-household-interface.html) | Household Interface System |
| 02 | [02-collector-interface.html](diagrams/02-collector-interface.html) | Collector Interface System (offline-first) |
| 03 | [03-core-engine.html](diagrams/03-core-engine.html) | Core Engine System (FastAPI + PostgreSQL/PostGIS) |
| 04 | [04-scrap-yard-pricing.html](diagrams/04-scrap-yard-pricing.html) | Scrap Yard & Recycler B2B Pricing System |
| 05 | [05-epr-analytics.html](diagrams/05-epr-analytics.html) | Corporate Brand EPR Compliance & Analytics System |
| 06 | [06-retail-redemption.html](diagrams/06-retail-redemption.html) | Retail Partnership & Points Redemption System |
| 07 | [07-hosted-infrastructure.html](diagrams/07-hosted-infrastructure.html) | Hosting, Auth, Maps & Infrastructure System |
| 08 | [08-anti-fraud-privacy.html](diagrams/08-anti-fraud-privacy.html) | Anti-Fraud & Privacy System |

The written description of the overall system and every system is in
[docs/EcoChain-System-Architecture.md](docs/EcoChain-System-Architecture.md), with a diagram index at the top.

## Regenerating a diagram after editing its source

```bash
cd Overall_Architecture
node tools/archify/archify/bin/archify.mjs finalize architecture sources/<name>.architecture.json diagrams/<name>.html --quality showcase --json --out-dir work/<name>
```

`finalize` runs all four Archify gates (schema/layout validation, atomic delivery, strict artifact check, real-browser check at 1440/1600/1920/2048 px in light and dark). Receipts are written to `work/<name>/`.

**Verification status:** all 9 diagrams passed all four gates with clean receipts. The Core Engine (03) and Hosted Infrastructure (07) receipts carry *advisory* route-crossover hints (automated gates still pass); no perceptual/visual review was performed.

## Local patches to the vendored Archify copy

`tools/archify` is a clone of upstream Archify. Three small Windows-host fixes were applied locally so the browser gate could complete (the failures were environmental, not diagram problems):

1. `archify/bin/visual-check.mjs` — browser shutdown wait raised 1.5 s → 6 s; when both signal windows expire, proceed only if the process is verifiably gone (`process.kill(pid, 0)`).
2. `archify/renderers/shared/owned-temp-directory.mjs` — temp-profile cleanup retries raised (up to ~13 s) because Chrome helper processes release the profile directory later than the old ~0.6 s budget.

Upstream changes are not otherwise touched; re-pulling Archify would overwrite these fixes.

## Working files

`work/` holds only intermediate material: extracted proposal text (`work/extracted/`), per-diagram finalize/browser-check receipts, and the two superseded placement candidates kept for reference (`work/03-core-engine/…original.json`, `work/07-hosted-infrastructure/…original.json`). Nothing in `work/` is needed to view the diagrams.
