# 3D Docs — Reusable Documentary Engine

Python + Blender scaffold for cinematic, asset-first 3D documentaries.

## Non-negotiable pipeline rules
- No procedural subject/object creation. Python may import assets and configure scene settings, cameras, lights, materials, animation and rendering, but must not generate meshes or primitives as subjects.
- Reuse before download. Track assets in assets/asset_registry.json and verify SHA-256 when supplied.
- Record source URL, creator, license and attribution. Prefer CC0/public-domain assets; “free download” does not automatically mean unrestricted use.
- Keep large models/textures outside Git. Use persistent storage or a self-hosted runner for the long-term library.
- Analyse only reference videos you own, have permission to use, or can access through an authorised download route. This project will not bypass platform download restrictions.

## Blender version
Pinned to Blender 5.2.5 LTS. Blender lists the 5.2 LTS line as supported through July 2028: https://www.blender.org/download/lts/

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

Run **Build 10s Documentary Asset Test** from the Actions tab. It downloads a curated 4K Poly Haven pack (or 2K for a faster first run), verifies file hashes and CC0 provenance, assembles a 10-second 1280×720 Blender scene, and renders an MP4 when the render input is enabled.

The starter set includes a worn metal office desk, a vintage upholstered armchair, a hanging industrial lamp, and an abandoned-factory HDRI. The scene uses a 40mm slow dolly-in, layered warm/cool lighting, shallow depth of field, a subtle light move, and passive mesh collision bodies. The floor is a neutral stage surface; the featured set dressing is imported from the asset library.

The Poly Haven assets are CC0. The live API requires a unique User-Agent and a visible **Powered by Poly Haven** credit in software using the API. Large files stay in the ignored `assets/library/polyhaven/` directory and are cached by GitHub Actions; the cache is not permanent storage. The rendered scene and provenance registry are uploaded as a 14-day workflow artifact.

## Reference analysis
Place an authorised video file in references/videos/. The planned analyser will detect shots and analyse framing, camera motion, lighting, palette, depth of field and editing rhythm. Long videos need adaptive frame sampling and dense inspection around cuts/motion changes. The goal is to learn general cinematographic techniques, not reproduce protected sequences shot-for-shot.

## Current status
This is an initial scaffold. The Actions workflow must be run before Blender is available on its runner; no render has been started.

## 10-second human-motion test

Run **Build 10s Documentary Human Pickup Test** from the Actions tab. It reuses the existing 2K Poly Haven office/factory set, imports one licensed faceless mannequin and a small CC0 wooden crate, and renders a 10-second 1280×720 MP4 at 24 fps.

The original room assets remain in the scene: metal office desk, upholstered armchair, hanging industrial lamp and abandoned-factory canteen HDRI. The imported mannequin uses its embedded Walk, Pick Up and Idle clips; a hand attachment constraint makes the imported crate follow the right hand as it is lifted. Camera and lighting stay in the same cinematic setup, with framing adjusted slightly for the full character action.

The mannequin is a third-party licensed asset, not Fern's proprietary model. It is a smooth faceless 65-bone character by vinish.dev with 36 embedded animation clips. Required credit: "Mannequin Man" by vinish.dev (https://vinish.dev/free-3d-models/), CC BY 4.0. The wooden crate and original room assets are CC0 from Poly Haven. Asset source, licence and SHA-256 records are preserved in the workflow artifact.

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
