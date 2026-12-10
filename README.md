# 3D-Docs — Public Documentary Asset Library

A Blender documentary production repository with a growing, labelled library of externally sourced 3D assets.

## Asset pack contents

The public repository stores the actual imported model files under `assets/library/`. They are committed to the `main` branch so anyone opening or forking this repository can browse and download individual models directly.

The expanded library includes:

- **Human characters:** the original expansion plus 10 additional imported people with a single matte material in pure white, blue, yellow, red or orange. Their source geometry is retained; check each entry for face detail, rigging and embedded animations.
- **Animals and vehicles:** the existing imported collections plus 3 additional civilian transport models.
- **Furniture:** 50 additional imported models across the two expansion batches, including tables, benches, chairs, desks, beds, sofas and storage.
- **Environments:** 23 premade room/interior scenes across the two expansion batches, plus roads, street elements, 20 tree additions, boulders, rocks and additional greenery.
- **Decor and set dressing:** at least 15 additional decor models, plus food and indoor plants.
- **White studio stage:** an imported photo-studio environment converted to a pure-white matte scene/ground treatment.

The catalogue is the authoritative index for every previous and new model:

- [Complete asset catalogue](assets/ASSET_CATALOG.md)
- [Asset registry (machine-readable)](assets/asset_registry.json)
- [Search index (machine-readable)](assets/asset_library_index.json)
- [Per-asset licence and attribution register](assets/ASSET_LICENSES_AND_ATTRIBUTION.txt)

## Asset policy

Only complete imported models are used as visible assets. Mannequins, display dummies and robots are not accepted as human characters. The new colour-coded humans use imported character geometry with a single matte material replacing the source materials and textures. Their original geometry, skeletons and embedded animation data are preserved where present.

The reusable library is organised into six categories: `human`, `animal`, `vehicle`, `furniture`, `environment` and `decor`.

## Public availability

All individual model files and the complete metadata/catalogue are stored in this repository, not only in an expiring Actions artifact. Open `assets/library/` to browse the actual GLB files. Use the source page and licence recorded for each individual asset before redistribution.

The Mint public catalogue identifies its model files as CC0 1.0 Universal. The earlier CodeLove collection keeps its original per-collection MIT or CC0 licence and notice. Licence information is recorded per model; do not assume one licence applies to the entire library.

## Build or refresh the library

Open **Actions** and run **Build and publish expanded documentary asset library**, or push a change to the expansion script/workflow. The job:

1. Rebuilds the existing human, animal and vehicle collection.
2. Downloads the additional people, furniture, rooms, streets, trees, decor, food and plants.
3. Applies the flat-colour material treatment to the new human set.
4. validates model structure, categories, file integrity, labels and SHA-256 checksums.
5. Writes the complete catalogue, machine-readable registry and licence register.
6. Commits the actual asset files and catalogues to `main`.
7. Uploads a convenience ZIP as a 14-day Actions artifact.

The ZIP is a convenience copy; the individual models committed under `assets/library/` remain publicly available in the repository.

## Repository layout

- `assets/library/humans/` — human character models.
- `assets/library/animals/` — animal models.
- `assets/library/vehicles/` — vehicle models.
- `assets/library/furniture/` — furniture.
- `assets/library/environments/` — rooms, buildings, roads, trees and vegetation.
- `assets/library/decor/` — decor, food and plants.
- `assets/ASSET_CATALOG.md` — human-readable catalogue of every model.
- `assets/asset_registry.json` — source, licence and technical metadata.
- `engine/` — download, validation, Blender import and rendering scripts.
- `docs/` — production and asset policies.
- `episodes/` — episode scene specifications.

## Blender import

Use the exact asset ID from the registry:

```python
from engine.asset_library import import_asset
objects = import_asset("mint_human_example_character")
```

The importer verifies the file hash and refuses missing, modified or unregistered models. Check each model's recorded rig and animation state; a GLB is not assumed to be animated merely because it is a character.
