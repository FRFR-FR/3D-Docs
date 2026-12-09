# 3D Docs — Reusable Documentary Engine

Python + Blender scaffold for cinematic, asset-first 3D documentaries.

## Non-negotiable pipeline rules
- No procedural subject/object creation. Python may import assets and configure scene settings, cameras, lights, materials, animation and rendering, but must not generate meshes or primitives as subjects.
- Reuse before download. Track assets in assets/asset_registry.json and verify SHA-256 when supplied.
- Record source URL, creator, license and attribution. Prefer CC0/public-domain assets; “free download” does not automatically mean unrestricted use.
- Keep large models/textures outside Git. Use persistent storage or a self-hosted runner for the long-term library.
- Analyse only reference videos you own, have permission to use, or can access through an authorised download route. This project will not bypass platform download restrictions.

## Blender version
The documentary human-pickup workflow is pinned to Blender 5.3.0. The workflow checks the exact executable version before importing assets or building the scene. `config/default.json` is kept in sync with this pin.

## Setup
1. Open the repository Actions tab.
2. Run “Setup Blender Environment”.
3. The workflow downloads Blender if it is not in the Actions cache, installs host-side Python dependencies, and reports the version.
4. The next workflow run can restore the cached installation.

GitHub-hosted runners are fresh virtual machines. A cache can avoid downloading Blender again, but does not create a permanent machine installation. A self-hosted runner with a persistent disk is required for a truly persistent software install and multi-GB asset library. This setup workflow does not install software on your Android phone.

## Layout
- engine/: Blender import and scene scripts
- assets/asset_registry.json: asset metadata
- assets/library/: persistent local asset files (ignored by Git)
- config/: reusable render defaults
- episodes/: per-video configuration
- references/videos/: authorised reference files (ignored by Git)
- .github/workflows/: setup automation

## Register assets
Add an entry to assets/asset_registry.json with id, local_path, source_url, creator, license, attribution and sha256. Put the downloaded asset at the specified local path. Supported imports: BLEND, GLB, GLTF, FBX and OBJ. The importer refuses missing files or incomplete license metadata.

## Build an episode
Copy episodes/example/episode.json, change the values, and list registered asset IDs. Run:
blender -b --python engine/render_scene.py -- episodes/example/episode.json

The starter script imports registered assets and saves a .blend project. It does not create substitute objects or automatically download assets. Render templates, lighting rigs and camera presets will be expanded after the reference-analysis stage.

## Cinematic asset test

Run **Build 10s Documentary Asset Test** from the Actions tab for the separate set-only test. The human-pickup workflow described below uses a fixed 2K Poly Haven asset pack. Both workflows verify asset provenance before scene assembly.

The starter set includes a worn metal office desk, a vintage upholstered armchair, a hanging industrial lamp, and an abandoned-factory HDRI. The scene uses a 40mm slow dolly-in, layered warm/cool lighting, shallow depth of field, a subtle light move, and passive mesh collision bodies. The floor is a neutral stage surface; the featured set dressing is imported from the asset library.

The Poly Haven assets are CC0. The live API requires a unique User-Agent and a visible **Powered by Poly Haven** credit in software using the API. Large files stay in the ignored `assets/library/polyhaven/` directory and are cached by GitHub Actions; the cache is not permanent storage. The rendered scene and provenance registry are uploaded as a 14-day workflow artifact.

## Reference analysis
Place an authorised video file in references/videos/. The planned analyser will detect shots and analyse framing, camera motion, lighting, palette, depth of field and editing rhythm. Long videos need adaptive frame sampling and dense inspection around cuts/motion changes. The goal is to learn general cinematographic techniques, not reproduce protected sequences shot-for-shot.

## Current status
This is an actively developed scaffold. GitHub-hosted Actions runners install Blender and FFmpeg per job; the Blender binary and external assets are cached between runs when the cache is available. A green workflow must include the scene quality gates, representative-frame benchmark, MP4 probe and artifact upload.

## 10-second human-motion test

Run **Build 10s Documentary Human Pickup Test** from the Actions tab. The workflow
downloads and verifies the fixed 2K Poly Haven set, then imports the licensed
**Mannequin Man** by vinish.dev (CC BY 4.0) and the Poly Haven wooden
crate (CC0). It builds a separate 10-second 1280×720, 24 fps scene. The intended
performance is a straight 1.30m forward walk, reach, hand-to-crate contact,
crate lift and hold.

The character GLB retains its skinned mesh and humanoid armature. The sync
validates the GLB structure, 65-bone Mixamo-compatible rig, visible skinned
mesh, vertex accessors and animation data. It filters the source file to the
everyday Walk, Idle and Pick Up clips used by this documentary workflow.

The scene builder aligns the imported +Z forward axis with the +Y travel path,
normalizes the evaluated character geometry to 1.75m, measures the actual
lowest skinned vertex and grounds the character on the stage. It then samples
the full walk cycle to correct and re-check gait ground contact. Root movement
uses linear interpolation and is synchronized to the native walk cycle's
1.3m/s target. A right-hand IK target drives the approach to the crate; a
zero-offset copy-location constraint attaches the crate only at the contact
phase. The crate must remain stationary before contact.

The independent scene validator writes one report containing all independent
quality-gate results, rather than stopping after the first failed gate. It checks
the skinned character, scene format, dimensions, forward path, heading, root
speed, foot/floor contact, collision bodies, crate placement, stationary
pre-contact behaviour, hand contact, continuous attachment and lift distance.
The workflow then benchmarks representative walk, contact and lift frames, estimates the full 240-frame render duration against the job budget, renders the MP4,
and uses FFprobe to verify H.264, 1280×720, yuv420p, 24 fps, 240 decoded frames,
10-second duration, no audio stream and a non-trivial file size. The scene,
validation report, benchmark image, MP4 and asset provenance are uploaded as a
14-day artifact.

The imported human is a third-party CC BY 4.0 asset, not Fern's proprietary
model. The Poly Haven office/factory assets and crate are CC0. The required
Mannequin Man credit is retained with the asset registry and provenance
manifest. Source URLs, creator, licence and SHA-256 records are retained in
the workflow artifact. Existing documentary and other animation outputs are not overwritten;
this test writes to `output/fern_character_pickup_test/`.


## Fern-inspired production bible and asset library

The detailed visual-production specification is in
`docs/FERN_INSPIRED_DOCUMENTARY_PRODUCTION_BIBLE.md`. It covers character
design, imported environments, materials, lighting, shot sizes, lens choices,
camera movement, pacing, original narration, licensed music, sound design,
Blender assembly and quality gates.

The asset acquisition plan is in `docs/ASSET_LIBRARY_PLAN.md`. Run
**Populate licensed 3D documentary asset library** from the Actions tab to
download and package:
- up to 32 curated Poly Haven models at a 2K target, with a 120,000-polygon
  screening budget and CC0 provenance;
- the faceless Mannequin Man rig, retaining only the Walk, Idle and Pick Up
  clips needed for documentary actions;
- three CC BY 4.0 Bake3D sample rigs: Fox, Old Man and T. rex, with their
  verified embedded everyday clips;
- the registry, asset index, and per-asset attribution manifest.

The workflow validates SHA-256 hashes, GLB v2 structure, skinning and animation
metadata, then uploads a ZIP artifact named
`3D-Docs-Fern-Inspired-Asset-Library` with 14-day retention. Large asset files
stay outside Git. The library does not yet include a verified rigged vehicle
with embedded wheel/steering/door animation; static models will not be labelled
as fully animated vehicles.

## StykAnimate 2D animation test (separate from Blender)

The isolated **StykAnimate 10s Pickup Test** workflow builds the upstream
StykAnimate headless renderer from source at a pinned commit, creates an editable
10-second stick-figure project, renders its frames through StykAnimate's Rust
engine, and encodes a 1280×720 H.264 MP4. The test action is separate from all
Blender documentary workflows and does not modify their scenes, assets, or
render outputs.

Run it from the repository Actions tab using **StykAnimate 10s Pickup Test**.
The workflow uploads the editable project, MP4, contact sheet and validation
report as a 14-day artifact. GitHub-hosted runners are temporary: this builds
StykAnimate for the job and does not install it permanently on a personal
computer or Android device.

StykAnimate source: https://github.com/filippocalippo/StykAnimate-App
License: GPL-3.0-or-later. The test uses its built-in example stick-figure rig
and simple animation-test geometry only; it does not use or claim to reproduce
any third-party documentary character or asset.
