# 3D-Docs — Human, Animal and Vehicle Documentary Library

An asset-first Blender pipeline for original 3D documentaries.

## Non-negotiable asset policy

The reusable asset library contains **only**:
- actual human characters;
- actual animals;
- actual vehicles.

It does not contain mannequins, display dummies, robots, scenery, environments, furniture, or standalone props. The asset registry and final ZIP are rebuilt from an approved category allow-list. The Blender importer independently rejects anything outside the same three categories and rejects any asset whose name contains “mannequin”.

The characters are real human character models with human proportions, heads, faces and clothing. Do not substitute mannequins or robots. Adult human characters must be rigged. Static non-rigged human models are permitted only for babies and young children, and are explicitly marked as static.

## Fern-inspired production guide

See docs/FERN_INSPIRED_DOCUMENTARY_PRODUCTION_BIBLE.md for the detailed original documentary direction: human casting and continuity, shot sizes, lens choices, camera movement, lighting hierarchy, pacing, narration, music, sound design, Blender scene assembly and quality gates.

This guide studies broad, publicly visible production conventions. It is not an official Fern document and does not copy Fern's proprietary models, scripts, or shots.

## Asset acquisition plan

See docs/ASSET_LIBRARY_PLAN.md for source catalogues, licences, age and gender classification, animation limitations, and the import/verification workflow.

The acquisition workflow searches:
- rigged adult humans with male and female variants;
- rigged children and older/younger human variants;
- separately labelled static baby and infant models where rigged free models are unavailable;
- rigged and animated animal models;
- real transport and vehicle models.

The workflow enforces minimums of 30 distinct humans and 30 rigged humans, at least 10 male and 10 female humans, plus verified older, child, and infant groups. It also requires an animal and vehicle collection. If the source catalogues fail those checks, the workflow fails rather than quietly shipping an incomplete or mislabelled library.

## Populate the library

Open the GitHub Actions tab and run **Populate human, animal and vehicle asset library**.

It:
1. downloads licensed GLB models from the documented public catalogues;
2. checks GLB version and structure;
3. verifies human/animal skinning and records embedded animation clips where present;
4. computes SHA-256 hashes;
5. stores each asset's creator, licence, attribution, source page and direct source URL;
6. rejects all categories other than humans, animals and vehicles;
7. packages the models and provenance manifest into 3D-Docs-Humans-Animals-Vehicles.zip.

The workflow caches only assets/library/humans/, assets/library/animals/, and assets/library/vehicles/. Large model files are not committed to Git. The downloadable Actions artifact is retained for 14 days, so download it to your own storage.

## Age, gender and rigging rules

Every human model receives the strongest age and gender tags supported by its source name. The library distinguishes:
- adult / young adult;
- older adult;
- child;
- baby / infant;
- male and female where specified by the source.

The downloaded baby and infant models are static GLBs unless the file inspection proves otherwise. They must not be described as animated. Adult and child models are only counted as rigged when the GLB includes a skin and a non-zero joint list.

## Animation rules

The asset index records embedded clip names from each GLB. It does not assume that a model supports every action. A model with no embedded clips remains a static asset.

For human animation, prioritise compatible everyday motions such as walking, idle, talking, looking, gesturing, sitting, standing, carrying, and safe object interaction. Retargeting is performed only after confirming the source and target skeletons. Do not trust clip labels without previewing the motion in Blender.

For animals, prioritise genuine rigged movement and species-appropriate behaviour. For vehicles, a static body model is not a fully animated vehicle: wheel rotation, steering, suspension, and doors must be inspected and tested separately before those capabilities are claimed.

## Technical baseline

- Blender 5.3.0 for the main documentary renderer.
- 1280 × 720, 24 fps delivery baseline.
- AgX colour management.
- Keep high-resolution source geometry where practical; render delivery remains 720p unless an episode explicitly requires otherwise.
- Keep scene files, assets, renders, reports and output directories separated per episode.
- Use measured render benchmarks and file validation before calling an export complete.

## Repository layout

- engine/ — Blender import, asset acquisition and validation scripts.
- assets/asset_registry.json — authoritative asset metadata and licence register.
- assets/asset_library_index.json — searchable category, age, gender, rig and animation index.
- assets/library/humans/ — full human models only.
- assets/library/animals/ — animal models only.
- assets/library/vehicles/ — vehicle models only.
- docs/ — production and asset policy documents.
- episodes/ — episode-specific scene specifications.
- .github/workflows/ — asset acquisition and render automation.
