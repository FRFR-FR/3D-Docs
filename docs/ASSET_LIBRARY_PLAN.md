# Expanded Documentary Asset Library — Sources and Validation

## Scope

The reusable library stores complete imported models in six categories:
- human characters;
- animals;
- vehicles;
- furniture;
- environments (rooms, architecture, roads, street elements, trees and vegetation);
- decor (lamps, signs, tabletop assets, food and plants).

Mannequins, display dummies and robots are not accepted as human characters. The project may use simplified, single-colour human materials, but the underlying source must be a complete human character model.

## Expansion targets

Every refresh must acquire and verify at least:
- 30 additional distinct human character models;
- 40 additional furniture models;
- 20 additional complete room/interior/environment models;
- 15 additional decor/set-dressing models.

The current expansion also targets extra road/street assets, streetlights, trees, food and indoor plants. The actual counts are taken from the completed registry and Actions logs, not estimated from catalogue headlines.

## Flat-colour human cast

The additional human collection uses imported human character GLBs. All material slots are replaced by one opaque, rough, matte PBR material per character. The palette is pure white, blue, yellow, red and orange; blue appears more than once in the rotation to provide a wider range of recurring roles. Source mesh geometry, armatures and embedded animation data remain intact where present.

This is a material override, not a claim that the source geometry is blank-faced or faceless. The source must still be a human model and must not be a mannequin, dummy, robot, animal or fantasy creature. Rigging and animation counts are extracted from the downloaded GLB, never assumed.

## Sources and licence handling

### Previous human, animal and vehicle collection
The original acquisition workflow keeps CodeLove and Mint model source pages, direct URLs, creator/source notes, per-model MIT or CC0 declarations, attribution text, SHA-256 and rig/clip metadata from the original registry.

### New furniture, environment, decor and character collection
Source catalogue: https://github.com/mintdotgg/free-3d-models

The Mint public catalogue identifies its model files as CC0 1.0 Universal and provides individual preview pages and direct GLB download links. The downloader reads the published category indexes and preserves the source page and direct file URL for each imported model. The source repository and per-model source links are retained in the provenance manifest.

Selected categories:
- `characters.md` — additional human character candidates; robot, mannequin, creature, fantasy and weapon-themed names are filtered out.
- `furniture.md` — chairs, benches, tables, desks, beds, sofas, cabinets and shelving.
- `buildings.md` — complete room interiors, offices, studios, classrooms, shops, galleries and dioramas.
- `street-props.md` — road sections, street layouts, intersections, bus stops, streetlights and urban set elements.
- `trees.md` and `plants.md` — trees and indoor/outdoor greenery.
- `food.md` — food and drink tabletop models.

Do not remove the upstream source URLs or CC0 notice from the record when redistributing.

## Labels and catalogue

Every entry receives:
- a unique asset ID and human-readable name;
- category and subcategory;
- local repository path;
- source page and direct model file URL;
- creator/source field and exact licence string;
- attribution notice;
- file size and SHA-256;
- format, mesh count, skeleton/bone count and embedded animation clip names where present;
- a material colour tag for colour-coded human models.

`assets/ASSET_CATALOG.md` labels the previous and new assets together. `assets/asset_registry.json` and `assets/asset_library_index.json` provide machine-readable data. `assets/ASSET_LICENSES_AND_ATTRIBUTION.txt` is the per-file redistribution record.

## White studio ground

The imported Photo Studio Interior source model is included as a dedicated neutral stage. All of its model materials are replaced with a single pure-white matte material, providing a white studio/ground environment for explanatory scenes. This remains an imported room asset rather than a procedurally modelled replacement.

## Validation gates

The build must verify:
1. GLB v2 header, file length and JSON chunk.
2. Required mesh data exists.
3. Every added asset has a valid, unique ID and complete source/licence metadata.
4. Every registered local model exists and matches its SHA-256.
5. All new categories are within the six-category allow-list.
6. No mannequin-named assets are registered.
7. At least 30 new human models have flat material overrides and all five requested colour groups are represented.
8. At least 40 new furniture models are present.
9. At least 20 new room/environment models are present.
10. At least 15 new decor models are present.
11. Rigged state and animation clips are recorded from the GLB structure only.

## Public storage and packaging

The actual model files are committed to the public repository under `assets/library/`, alongside the full registry, catalogue and per-asset licence register. This makes each imported model browseable and downloadable from the `main` branch. A ZIP convenience pack is also uploaded as a GitHub Actions artifact with a 14-day expiry; the repository copies are the permanent public source.

## Known limitations

- A flat material does not erase the model's underlying facial or clothing geometry. Review the final cast in Blender for visual consistency.
- Some source characters are static. Check the stored `rigged` and `animation_clip_count` fields before assigning actions.
- Room models vary in scale, composition and completeness. Inspect their contents and dimensions in Blender before blocking a shot.
- Licence notices and upstream links are preserved per asset. Public availability does not replace the need to follow each model's licence.
