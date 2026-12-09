# Human, Animal and Vehicle Asset Library — Acquisition Plan

## 1. Hard category policy

The reusable library may contain only:
1. full human character models;
2. animal models;
3. vehicle models.

Explicitly forbidden: mannequins, blank display dummies, robot characters, exosuits, scenery, environments, furniture, and standalone props. The registry is rebuilt from scratch during each acquisition run, so old Poly Haven prop records are not carried forward. The Blender importer enforces the same allow-list.

Human characters must be actual human models, not mannequin silhouettes. Preserve the downloaded model's full human geometry and source textures. Do not count recolours, clothing swaps, alternate LODs, or duplicated formats as new characters.

## 2. Age and gender coverage

The acquisition target is 30+ distinct human models with broad male/female and age coverage:
- adult and young adult men and women;
- visibly older/elderly men and women;
- child boys and girls;
- babies and infants.

Each file is individually recorded. Gender and age labels are inferred only from the model's published name/category and are retained as catalogue metadata, not as a claim about a real person.

The script requires at least 30 distinct humans, at least 30 rigged humans, at least 10 male and 10 female humans, and minimum coverage for older people, children and infants. The final GitHub Actions log gives the exact verified count for each group.

## 3. Human model sources

### CodeLove — rigged adult humans
Collection: https://models.codelove.in/models/collection/rigged-adults/

The catalogue describes 40 distinct rigged adult characters, including male and female variants. Its collection page identifies the models as MIT-licensed and suitable for animation. The sync script verifies each downloaded GLB's actual skins, joint count, meshes and animation list. A model is not counted as rigged from its thumbnail or page title alone.

### CodeLove — rigged children
Collection: https://models.codelove.in/models/collection/rigged-children/

This catalogue contains four rigged child characters, including boy and girl variants. The sync script tags all members of this collection as child and checks the actual GLB structure before registration.

### CodeLove — rigged professions
Collection: https://models.codelove.in/models/collection/rigged-professions/

The professions catalogue provides further rigged human roles and wardrobe variety. The downloader excludes entries whose names indicate soldier, police, weapon, or gun-related roles. It checks actual rigging and deduplicates entries by model ID, so the same model appearing in multiple lists is not counted twice.

### CodeLove — selected everyday and age-specific characters
Collection: https://models.codelove.in/models/collection/q-animated-characters/

The script selects only specific ordinary human character variants rather than importing the complete catalogue. Its allow-list includes casual, chef, cowboy, kimono, suit, worker and older/younger doctor variants, with both male and female entries where offered. It excludes unrelated fantasy or action models.

This selected collection is labelled CC0 1.0 in the source catalogue. The registry retains the source page and licence record for each downloaded file.

## 4. Baby and infant models

Source catalogue: https://mint.gg/free-3d-models/

The acquisition script requests specific human baby, newborn, infant, toddler, boy and girl models, including:
- Baby in Onesie;
- Realistic Newborn Baby;
- Baby Crawling;
- Baby Sitting Up;
- Realistic Baby;
- Toddler Boy;
- Toddler Character;
- Realistic Boy and Realistic Girl;
- Realistic Little Girl;
- Schoolboy and Schoolgirl;
- Young Boy and Young Girl;
- Cartoon Baby Character.

Mint labels these free models CC0 1.0. They are imported as GLB models and inspected. Most are **static meshes**, not rigged characters. They are included as static baby/child visual references and must never be advertised as having walk, talk, crawl or other animation unless the downloaded GLB actually contains a working rig and clips. The workflow verifies the file's GLB structure and records its real rig/clip state.

If a static baby model is needed in a scene, animation must not be faked by claiming it has a rig. It can only be used for a shot that does not require articulated movement, or replaced later by a genuinely rigged licensed baby model.

## 5. Animal sources

### CodeLove — rigged animals
Collection: https://models.codelove.in/models/collection/rigged-animals/

The published rigged collection includes livestock, pets and wildlife species, with models such as dogs, cats, horses, cattle, deer, goats, sheep, pigs, ducks and other birds. Its source catalogue identifies the collection as MIT. The downloader verifies the actual embedded skin and joint count.

### Additional animal collections
Where available, the workflow checks these catalogue groups:
- https://models.codelove.in/models/collection/q-animated-animals/
- https://models.codelove.in/models/collection/q-animated-fish/
- https://models.codelove.in/models/collection/q-farm-animals/
- https://models.codelove.in/models/collection/q-low-poly-animals/

Unavailable collection pages or individual files are logged as skipped; they are not fabricated. Each animal remains separately tagged and deduplicated.

## 6. Vehicle sources

### CodeLove — car kit
Collection: https://models.codelove.in/models/collection/car-kit/

The catalogue contains real vehicle models including ordinary cars, vans, taxis, transport and service vehicles. Its collection page identifies the pack as CC0. The script filters out loose wheels, tyres, debris, bumpers, plates and other standalone vehicle components. A complete vehicle model is required.

### Additional vehicle collections
The workflow checks:
- low-poly cars;
- public transport;
- racing kit;
- ships;
- train kit;
- watercraft kit.

These collections broaden the library where the source pages are reachable. A failed source page is recorded as unavailable rather than replaced with an unrelated download.

A vehicle model is not automatically animated. Before a vehicle is described as animated, inspect whether it contains separate wheels, pivots, steering, suspension, door rigs, and embedded clips. Static vehicle GLBs can be used as scene models while their motion rigs are developed separately.

## 7. Licence and provenance rules

Every registered file must include:
- unique asset ID and display name;
- category: human, animal, or vehicle;
- source page and direct model URL;
- creator or source collection;
- exact published licence;
- attribution text or licence notice;
- file path and byte size;
- SHA-256;
- format;
- rigging state, bone/joint count and clip names if verified;
- age and gender tags for human models where published naming supports them.

CodeLove's MIT assets must retain their MIT copyright and permission notice. CC0 assets are recorded as CC0 1.0 Universal. The licence record must travel with the model when the library ZIP is redistributed.

Do not assume every asset from a platform has the same licence. The source catalogue and its per-asset terms must be checked before adding new collections or models.

## 8. Automated validation

The acquisition workflow performs these checks:
1. valid HTTPS source;
2. valid GLB v2 header, file length and JSON chunk;
3. at least one mesh;
4. rigged flag only when a skin with joints is present;
5. animation names and counts extracted from the real GLB;
6. SHA-256 computed after download;
7. source URL, creator and licence fields present;
8. duplicate asset IDs rejected;
9. no categories outside humans/animals/vehicles;
10. all mannequin-named assets rejected;
11. static non-rigged humans accepted only for baby/child categories;
12. minimum human, gender, age, animal and vehicle coverage required before packaging.

The final index lists total counts by category, human gender and age, rigged state, and embedded animation availability.

## 9. Animation acquisition and use

Prefer rigged actors that can use reusable biped action sets. Source compatibility must be checked, not assumed. Animation names can be inconsistent, and some models have different bind poses, root motion, bone naming, or axis orientation.

For each rigged model:
- inspect its armature and joint list;
- record embedded clips;
- test idle, locomotion, turn and gesture clips if present;
- identify forward axis and scale;
- check foot contact and body deformation;
- validate the model in the actual Blender version;
- retarget shared non-violent everyday actions only after rig compatibility is established.

For animals, use species-specific locomotion and idle actions. Human clips should not be retargeted to animals.

The script records embedded animation clips but does not invent or attach extra clips to files that do not contain them. Any later retargeting pipeline must store the animation's own source, licence and compatible skeleton.

## 10. Vehicle rigging gate

Vehicle assets are accepted as vehicle models, but embedded motion is recorded only if it exists in the GLB. Before treating a vehicle as animated, confirm:
- separate wheel meshes and pivot transforms;
- front-wheel steering;
- correct axle orientation;
- wheel rotation;
- suspension movement where needed;
- doors and other articulated components;
- root path movement and scale.

Until this gate passes, mark the vehicle rigged false and do not claim it has animated driving, steering, doors or suspension.

## 11. Library packaging and storage

The workflow keeps binary assets outside ordinary Git commits:
- assets/library/humans/
- assets/library/animals/
- assets/library/vehicles/

It creates:
- assets/asset_registry.json;
- assets/asset_library_index.json;
- output/asset_library/3D-Docs-Humans-Animals-Vehicles.zip;
- output/asset_library/ASSET_LICENSES_AND_ATTRIBUTION.txt.

GitHub Actions caches only the three permitted asset folders. The asset bundle is uploaded as a 14-day workflow artifact. Download it to persistent storage before expiry.

## 12. Known limitations

- Rigged adult humans and child characters are available from the rigged catalogues; baby and infant models are the weak point in free libraries and are currently static unless proven otherwise.
- Animals are available from a dedicated rigged collection; some supplemental categories may be static.
- The vehicle catalogues are primarily model collections. Separate wheel and door animation quality varies and must be checked per model.
- Not every catalogue page or file endpoint is guaranteed to remain live. Failed downloads are logged and cannot count toward the minimum.
- The number of successful models is whatever passes the automated checks; it must be read from the completed workflow, not guessed from the source catalogue's headline count.
