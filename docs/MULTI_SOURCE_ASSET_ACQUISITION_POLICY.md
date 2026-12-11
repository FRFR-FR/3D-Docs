# Multi-source asset acquisition policy

## Hard rule

Every import batch must use at least **two independent original publishers or source families**. A mirror or CDN is only a delivery mechanism; it is not counted as an independent publisher. Each imported file records its source provider, creator, pack, source page, direct file URL, licence, attribution, technical metadata and SHA-256 checksum.

Use as many suitable providers as a category supports. If a provider fails, the other providers must still be attempted. Do not publish a one-source batch as multi-source, and do not claim an asset is public until the real file is committed and verified in the public repository.

## Historical and documentary images

The American two-party-system image importer attempts the following seven independent sources. HTTP 403/429 provider failures trigger a circuit breaker so one blocked archive cannot stall the whole import:

1. **Art Institute of Chicago** — API search explicitly filters `is_public_domain=true`; original artwork record and IIIF image URL are retained. Its IIIF image host returned HTTP 403 in CI, so the importer now disables it immediately after the first blocked download.
2. **Cleveland Museum of Art** — only records with `share_license_status=CC0` are accepted; print-resolution or full-size image links are selected from the per-item record.
3. **The Metropolitan Museum of Art** — only records with `isPublicDomain=true` are accepted from its Open Access API.
4. **US National Archives** — actual high-resolution founding-document scans with the Archives' public-domain statement.
5. **Library of Congress** — public JSON/image API with no API key; items are accepted only when the individual item record has an explicit public-domain or no-known-restrictions rights statement. Downloadable image resources must meet the source-resolution gate. Its API returned HTTP 429 in CI, so the importer now stops querying it for that run.
6. **National Gallery of Art** — official open-data CSVs are joined on NGA object IDs; only image rows with `openaccess=1` are accepted. The NGA data dictionary defines this field as an image with no usage restrictions under the Open Access policy, and the official image policy releases these images under CC0. Actual IIIF image files are downloaded and dimension-checked.
7. **Wikimedia Commons** — limited fallback; each file is checked independently and only public domain, CC0, CC BY or CC BY-SA is accepted. NC and ND are rejected. If the provider rate-limits the runner, it is disabled for the remainder of the run rather than repeatedly sleeping for 60 seconds.

The Smithsonian API key is not required by the working pipeline and is not treated as an active provider. Library of Congress imports are rights-screened per item and skipped if their rights statement or downloadable high-resolution file cannot be verified. The National Gallery of Art pipeline relies on each published image's `openaccess=1` field, not merely the CC0 status of its metadata dataset. It normalises official mixed-case CSV headers (such as `objectID`, `beginYear`, and `iiifURL`). The downloader also handles gzip compression correctly: requests decompresses the body, so decompressed file size is not compared with the compressed HTTP Content-Length.

No generated portraits, recreated maps, synthetic manuscript scans, or fabricated historical scenes are allowed. Unknown rights are not permission. The source image must meet the minimum resolution; derivatives are never upscaled.

## 3D models, environments, animals, people, vehicles and animation

The existing public library includes these original source families:
- **CodeLove** — existing human, animal and vehicle assets, with their original MIT or CC0 terms.
- **Mint** — existing people, vehicles, furniture, room/interior scenes and decor.
- **Tevy** — existing high-detail environment models.

The multi-source importer expands the source mix using:
- **Kenney** — original CC0 packs including Cube Pets, Animated Characters and Car Kit. The model files are delivered through a public GitHub GLB catalogue; the original Kenney pack page and creator are recorded separately from the mirror.
- **Quaternius** — CC0 humanoid and animated-animal packs, pirate ships, rovers, spaceships and environments. Self-contained glTF files are converted to single-file GLB without generating or changing their mesh, skin or animation channels.
- **Gobkit** — CC0 animated GLB animal and human packs. Only models whose downloaded files contain a real mesh, a skin with joints and embedded animation channels are imported. The catalogue's model-specific URLs and clip-name metadata are retained; the source style is explicitly marked as low-poly stylized. The original creator and the CC0 evidence page are recorded separately from the GitHub mirror.

For the relevant category audit, the current source-family minimum is:
- People: CodeLove, Mint, Kenney, Quaternius and Gobkit, where the per-asset records support each entry.
- Animals: CodeLove, Kenney, Quaternius and Gobkit.
- Vehicles: CodeLove, Mint, Kenney and Quaternius.
- Environments: Mint and Tevy, with Quaternius added only when a real environment passes the geometry threshold.
- Animation: CodeLove, Kenney, Quaternius and Gobkit, indexed only where animation channels actually exist in the source GLB.

Only genuine downloadable model geometry is imported. Rigging and embedded animation clips are read from the file, not inferred from names. A model is classed as animated only when actual animation channels are present. The animation catalogue entries point back to their original GLB; a registry view is not misrepresented as a separate animation file.

Humans must be real full character meshes with a verified skeleton; mannequins, dummy bodies, robots presented as people and generated stand-ins are excluded. Animal models must contain a real rig/skeleton. Environment assets must pass the geometry quality threshold (minimum 7,000 triangles for the new Quaternius environment additions). All original source and licence data is retained.

## Publication gate

Before publication the workflows verify:
- At least two independent source families for people, animals, vehicles, environments and animation.
- Actual image/model files exist in the repository and are valid JPEG/PNG/GLB assets.
- Every asset has a source page, source file URL, creator/provider and licence.
- SHA-256 matches the exact file committed to the repository.
- Imported animation entries are backed by real clip data in the linked model.
- Duplicate IDs are rejected.

A source catalogue, manifest or downloader script does **not** count as a published asset. Failed or incomplete runs must not claim the target count was reached.
