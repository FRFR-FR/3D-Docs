# 3D Documentary Asset Library: Acquisition and Usage Plan

## 1. Asset-library objective

Build a reusable, licence-traceable library for original 3D documentary production. Prioritise already-rigged actors and animals, motion clips, reusable rooms, architectural kits, vehicles, furniture, and story props. All downloaded files must have a source page, creator, licence, attribution text, file format, local path, and SHA-256 hash.

Do not treat “free download” as a licence. Check the licence for the exact asset and retain its source record.

## 2. Assets already wired into this repository

### Faceless rigged actor
- Asset ID: fern_mannequin_man
- Source: https://vinish.dev/free-3d-models/character-animations
- Direct model used by the existing sync script: https://models.vinish.dev/animations/mannequin-man.glb
- Creator: vinish.dev
- Licence: CC BY 4.0
- Existing pipeline description: 65-bone, Mixamo-compatible rig. The importer retains only the everyday Walk, Idle, and Pick Up clips needed for documentary staging.
- Import path: assets/library/characters/mannequin-man.glb
- Attribution: Mannequin Man by vinish.dev, https://vinish.dev/free-3d-models/, CC BY 4.0.

This is the best current base for anonymous reenactments because it is already faceless and animated. It should be the first actor used for walk, idle, and object-handling tests. Inspect the animation index before selecting any other clip.

### Poly Haven starter set
The existing sync script already knows how to fetch and verify:
- Metal Office Desk;
- Arm Chair 01;
- Hanging Industrial Lamp;
- Wooden Crate 01;
- Abandoned Factory Canteen HDRI.

Poly Haven assets are CC0. The live API is free, does not need an account or API key, and requires a unique User-Agent. Poly Haven asks applications built on the live API to display a clear “Powered by Poly Haven” credit. Asset attribution is not required by the CC0 asset licence, but this project will retain contributor and source metadata anyway.

Sources:
- API: https://polyhaven.com/our-api
- Asset licence: https://polyhaven.com/license
- Model library: https://polyhaven.com/models

## 3. Automatic library population

The new asset-library workflow selects up to 32 high-download Poly Haven models (2K target, 120,000-polygon model budget) from these scene-building families:
- furniture;
- nature;
- lighting;
- architecture;
- electronics and appliances;
- office and stationery.

It skips assets outside the approved family list, applies a polygon budget, downloads the Blender project and dependencies at a 2K target where available, verifies the downloads, and registers source metadata and hashes.

The workflow also syncs the existing faceless CC BY 4.0 mannequin and three additional CC BY 4.0 sample rigs from Bake3D:

- **Fox:** 29 bones; walk, tail-wag, and look-around clips; 2K base-colour map.
- **Old Man:** 27 bones; walk, run, idle, look-around, and intro clips; 2K base-colour map.
- **T. rex:** 36 bones; walk, idle, look-around, and intro clips; 2K base-colour map.

Bake3D's published asset page provides per-model attribution text and says the GLB includes all listed clips. These are supporting characters rather than exact Fern models; the faceless mannequin remains the closer match for anonymous reenactments. Source page: https://bake3d.ai/free-3d-models. The script inspects each GLB's skin, meshes, node graph, and animation list before registering it.

The workflow creates:
- assets/asset_registry.json;
- assets/asset_library_index.json;
- a compressed library bundle containing the downloaded models, dependencies, mannequin, and licence/provenance records.

The library is intentionally not committed as large binary files to Git. The workflow uses an Actions cache for repeat runs and uploads a 14-day asset-library artifact. Re-run the asset-library workflow to refresh the cache and bundle.

## 4. Rigged actors and animal candidates

### Existing first choice
Use the already-integrated Mannequin Man model for anonymous human reenactments. Keep the same rig and scale in every episode. Build wardrobe and role variants only after a clean import-and-animation test has passed.

### Blender Studio character library
Official library: https://studio.blender.org/characters/

The Blender Studio library describes its models as fully rigged characters and marks some entries as Free. It includes human character rigs and an animal collection. It is a useful higher-quality secondary source for expanding the actor and animal catalogue.

Important: licences and availability are asset-specific. For example, the Einar character page identifies a CC-BY licence and gives a required credit. Do not bulk-download the whole Blender Studio catalogue. Add only individual assets that are marked free and whose specific licence and download permission have been checked. Record the precise source page and required credit before adding the file to the registry.

### Action priority

Use a searchable action taxonomy:
- locomotion: walk, slow walk, fast walk, jog, run, turn, stop;
- idle and posture: idle, stand, sit, get up, lean, look around;
- communication: talk, listen, point, explain, gesture, nod, shake head;
- everyday expression: laugh, react, think, look surprised, show concern;
- daily activity: eat, drink, type, write, read, carry, pick up, put down, open, close;
- interaction: greet, shake hands, friendly hug, hand over, help someone stand;
- animal behaviour: walk, run, sit, stand, look, sniff, eat, groom, sleep, turn, jump;
- vehicle behaviour: wheel rotation, steering, door open/close, suspension, lights, vehicle path, camera follow.

Only use clip names and actions that are clearly non-violent. The library deliberately excludes combat choreography.

## 5. Vehicle models and animation

Keep vehicle models separate from vehicle animation. A static car asset does not become an animated vehicle just because it is moved through the scene.

For every vehicle candidate, record:
- body model and source licence;
- wheel meshes and pivots;
- steering axle and front-wheel direction;
- door, hood, trunk, and interior rig availability;
- wheel rotation or suspension clips;
- root motion and scale;
- whether the asset is a complete vehicle or only a body shell.

Quaternius Cars Pack is a possible static model source: https://quaternius.com/packs/cars.html. Its page lists eight car models and a CC0 licence. Treat it as a model source, not an animation library. The exact downloaded pack and licence file must be retained. The current library workflow does not yet contain a verified rigged vehicle with embedded wheel/steering/door animation. No static vehicle pack is being presented as an animated vehicle; the vehicle category remains a clearly marked gap until an individual asset's licence, separated wheel geometry, pivots, and motion clips can be validated.

## 6. Asset folder layout

Use:
- assets/library/characters/ for people and animal actors;
- assets/library/vehicles/ for vehicle models and rigs;
- assets/library/environments/ for complete rooms and architecture;
- assets/library/furniture/ for furniture;
- assets/library/props/ for small story objects;
- assets/library/polyhaven/ for Poly Haven models and HDRIs;
- assets/library/materials/ for texture sets and materials;
- assets/library/animation/ for reusable animation source files.

Large binary assets remain out of ordinary Git commits. Use the Actions cache and downloadable asset-library artifacts for permitted assets.

## 7. Registry schema

Each asset entry should contain:
- id;
- local_path;
- source_url and source_page;
- creator;
- licence;
- attribution;
- sha256;
- file_size_bytes;
- format;
- category;
- description;
- rigged boolean;
- skeleton or rig family, where applicable;
- animation clip names and clip frame ranges, where verified;
- resolution and polygon count, where available;
- notes and validation status.

Do not infer rigging or animation from a thumbnail. Verify the file structure and imported scene.

## 8. Import and QA gate

Before an asset becomes production-ready:
1. verify the licence and source page;
2. verify the download is a complete GLB, GLTF, FBX, OBJ, or BLEND file;
3. compute and save its SHA-256 hash;
4. import it in the pinned Blender version;
5. check materials and textures;
6. check scale and orientation;
7. inspect the armature and skinned mesh if rigged;
8. list available animation clips;
9. preview safe everyday actions;
10. test a representative frame and confirm the asset does not break the render pipeline.

A download is not “ready” until it passes this gate.

## 9. Long-term library priorities

**Priority 1 — recurring actors:** 4–8 rigged human archetypes with neutral clothing, multiple wardrobe variants, reliable walk/idle/talk/sit/gesture clips, and consistent proportions.

**Priority 2 — animals:** a small set of rigged, reusable species with verified everyday behaviour clips and clean deformation.

**Priority 3 — complete environments:** offices, homes, workshops, labs, industrial interiors, streets, shops, transport spaces, and rural exteriors.

**Priority 4 — vehicles:** a small number of reusable cars, vans, trucks, buses, trains, and aircraft models with actual wheel/door/interior rigs, not merely static meshes.

**Priority 5 — story props:** desks, chairs, computers, phones, papers, books, lamps, clocks, luggage, tools, lab equipment, signage, and common household objects.

**Priority 6 — animation coverage:** everyday movement and interaction clips, retargeted to the project's standard rigs and catalogued with their licences and frame ranges.

The highest-value library is not the one with the most files. It is the one where the right actor, room, object, and compatible action can be found quickly and used consistently.