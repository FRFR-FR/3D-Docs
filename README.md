# 3D-Docs — Public Documentary Asset Library

A Blender documentary production repository with a growing, labelled library of externally sourced 3D assets.

## Current asset pack

**468 registered GLB models** were present in the baseline library at the start of the multi-source expansion. After the current import finishes, use the machine-readable registry and catalogue links below for the live counts.

| Category | Registered models |
|---|---:|
| Human characters | 174 |
| Animals | 32 |
| Vehicles | 23 |
| Furniture | 50 |
| Environments, interiors, buildings and vegetation | 144 |
| Decor, food, plants and set dressing | 45 |
| **Total** | **468** |

### Rigged solid-colour humans

- **23 human characters** have a verified skin skeleton with at least 20 joints and an embedded `Walk` animation clip.
- Those 23 GLBs now use one matte solid material per character, distributed across white, blue, yellow, red and orange.
- The recolour validation confirms that each character retains its mesh, skeleton joint count and complete embedded animation-clip list, including `Walk`.
- The wider catalogue contains 63 flat-colour human models; the registry distinguishes the 23 that are verified as walk-enabled.

### Complete furnished room scenes

- **43 new realistic room/interior scenes** were added, bringing the registered room/interior total to **65**.
- Each new room is a preassembled GLB scene, not a loose furniture item. Actual triangle counts range from **18,602 to 19,934**.
- The new rooms are CC0 models from Mint's realistic diorama and room-interior collection.
- Some scenes use cutaway/open-front presentation. Check wall openings and occlusion when selecting camera positions; do not assume every interior is a fully enclosed architectural shell.

### High-detail environments from an additional source

- **36 new environment models** were added from the Tevy CC0 model library, beyond the existing Mint catalogue.
- Actual triangle counts range from **24,964 to 65,650**. Selection required LOD0 geometry, a minimum triangle count, substantial dimensions and no low-poly tag.
- The workflow checks downloaded file sizes, SHA-256 hashes, GLB structure and triangle counts against the source manifest.

### Other library content

The collection also includes animals, civilian vehicles, furniture, roads, streets, trees, natural set dressing, food, plants and decor. The catalogue records each model's source page, direct model URL, licence, attribution, local path, technical metadata, file size and SHA-256 checksum.

## Browse and download

- [Complete asset catalogue](assets/ASSET_CATALOG.md)
- [Asset registry (machine-readable)](assets/asset_registry.json)
- [Search index (machine-readable)](assets/asset_library_index.json)
- [Per-asset licence and attribution register](assets/ASSET_LICENSES_AND_ATTRIBUTION.txt)
- [All committed GLB model files](assets/library/)

The repository stores the actual model files under `assets/library/`; access does not depend on an expiring Actions artifact. Anyone can browse, download or fork the public repository. Check the individual licence record before redistributing a model.

## Asset policy

Only imported models are used as visible assets. Mannequins, display dummies and robots are not accepted as human characters. For the verified walk-enabled set, the registry requires an actual skinned skeleton and an embedded `Walk` clip. A human-looking GLB is not treated as animated merely because it contains a mesh or armature.

Human flat-colour treatment uses a single matte material while retaining source geometry, skinning, skeletons and animation data. Rigging and animation status are recorded per asset.

The reusable library is organised into six categories: `human`, `animal`, `vehicle`, `furniture`, `environment` and `decor`.

## Sources and licences

The existing room/interior models are from Mint's public CC0 collection, and the existing high-detail environment models include Tevy's CC0 catalogue. The multi-source expansion adds original Kenney and Quaternius CC0 models alongside CodeLove, Mint and Tevy. Original publishers are distinguished from file-hosting mirrors. Earlier CodeLove models retain their original per-collection MIT or CC0 terms. Licence information is stored per model; do not assume one licence applies to the whole library.

## Build or refresh the library

Open **Actions** and run **Build and publish expanded documentary asset library**, or push changes to one of the acquisition scripts or workflow. The job rebuilds the base collections, acquires the curated additions, validates skeletons and animation clips, checks model structure and file integrity, regenerates the registry/catalogue/licence register, commits actual models to `main`, and uploads a convenience ZIP as a 14-day Actions artifact.

The ZIP is a convenience copy; the individual model files committed under `assets/library/` remain publicly available in the repository.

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

The importer verifies the file hash and refuses missing, modified or unregistered models. Check each model's recorded rig and animation state before using it in a scene.


## American two-party system documentary archive

A dedicated image-first historical collection is acquired and published by GitHub Actions. The workflow imports actual source-licensed archival portraits, maps, newspaper material, political cartoons, places and National Archives document scans (no generated historical images).

- Research and production plan: [American Two-Party System research dossier](docs/AMERICAN_TWO_PARTY_SYSTEM_ASSET_RESEARCH.md)
- Asset collection (published after the acquisition workflow succeeds): [American Two-Party System asset folder](assets/documentary/american_two_party_system/)
- Machine-readable catalogue: [Asset registry](assets/documentary/american_two_party_system/asset_registry.json)
- Human-readable catalogue: [Asset catalogue](assets/documentary/american_two_party_system/ASSET_CATALOG.md)


## Multi-source asset acquisition

All archival image and 3D asset imports follow the [multi-source acquisition policy](docs/MULTI_SOURCE_ASSET_ACQUISITION_POLICY.md): at least two independent original providers, per-item licence/provenance, file validation and checksums. The workflows attempt multiple independent archives and model catalogues; failed providers do not silently become successful imports.


## Meme and MCU media archive

A separate media-acquisition workflow targets up to 10,000 rights-labelled meme/reaction images from Openverse and Wikimedia Commons. Each downloaded item is labelled with source, creator, stated licence, attribution and SHA-256; famous template references with unclear reuse terms are kept in a manual-review index.

- [Meme archive acquisition guide](meme_media_archive/README.md)
- [Acquisition script](meme_media_archive/build_archive.py)
- [MCU reference index design](meme_media_archive/README.md#important-distinction-mcu-index-vs-actual-clips)

The MCU section is kept separate. It creates 1,000 YARN/GIPHY discovery searches, not 1,000 verified or downloaded MCU clips. Movie/TV footage is not redistributed by this workflow; a YARN or GIPHY listing is not a reuse licence. Run the workflow from GitHub Actions or download the release asset once a build completes.


## Meme and modern internet-culture library

Browse the [modern meme library](assets/memes/README.md) and its [CSV index](assets/memes/modern_meme_index.csv). It includes curated 2023–2026 reaction formats, keeps the older classics and the user's two requested reference types, and links every trend entry to a research source. The actual downloadable image count is reported separately by the archive build; reference entries are not counted as downloaded media.


## Expanded meme collection

The meme library now has 727 catalogue rows: 39 classic reference labels, 188 modern index rows and 500 additional expanded reference rows. After deduplicating the repeated “Chill Guy” entry, that is 726 distinct labels. This is a reference catalogue count, not a downloaded image count.

- [500 additional meme references](assets/memes/expanded_meme_index.csv)
- [Meme library overview and count methodology](assets/memes/README.md)

Only media with an appropriate public-domain/CC0, CC BY or CC BY-SA licence is eligible for general-reuse downloads. The reference indexes contain search links, not copies of the underlying copyrighted images/videos.
