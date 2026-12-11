# Multi-source asset acquisition policy

## Hard rule

Every import batch must use at least **two independent original publishers or source families**. A mirror or CDN is only a delivery mechanism; it is not counted as an independent publisher. Each imported file records its source provider, creator, pack, source page, direct file URL, licence, attribution, technical metadata and SHA-256 checksum.

Use as many suitable providers as a category supports. If a provider fails, the other providers must still be attempted. Do not publish a one-source batch as multi-source, and do not claim an asset is public until the real file is committed and verified in the public repository.

## Historical and documentary images

The American two-party-system image importer attempts the following five independent sources:

1. **Art Institute of Chicago** — API search explicitly filters `is_public_domain=true`; original artwork record and IIIF image URL are retained.
2. **Cleveland Museum of Art** — only records with `share_license_status=CC0` are accepted; print-resolution or full-size image links are selected from the per-item record.
3. **The Metropolitan Museum of Art** — only records with `isPublicDomain=true` are accepted from its Open Access API.
4. **US National Archives** — actual high-resolution founding-document scans with the Archives' public-domain statement.
5. **Wikimedia Commons** — limited fallback; each file is checked independently and only public domain, CC0, CC BY or CC BY-SA is accepted. NC and ND are rejected, and HTTP 429 uses backoff/Retry-After.

The Library of Congress was tested but returned repeated rate limits in the GitHub Actions runner, so it is not currently a blocking or required source. The Smithsonian API key is not required by the working pipeline and is not treated as an active provider.

No generated portraits, recreated maps, synthetic manuscript scans, or fabricated historical scenes are allowed. Unknown rights are not permission. The source image must meet the minimum resolution; derivatives are never upscaled.

## 3D models, environments, animals, people, vehicles and animation

The existing public library includes these original source families:
- **CodeLove** — existing human, animal and vehicle assets, with their original MIT or CC0 terms.
- **Mint** — existing people, vehicles, furniture, room/interior scenes and decor.
- **Tevy** — existing high-detail environment models.

The multi-source importer expands the source mix using:
- **Kenney** — original CC0 packs including Cube Pets, Animated Characters and Car Kit. The model files are delivered through a public GitHub GLB catalogue; the original Kenney pack page and creator are recorded separately from the mirror.
- **Quaternius** — CC0 humanoid and animated-animal packs, pirate ships, rovers, spaceships and environments. Self-contained glTF files are converted to single-file GLB without generating or changing their mesh, skin or animation channels. The original creator and the CC0 evidence page are recorded separately from the GitHub mirror.

For the relevant category audit, the current source-family minimum is:
- People: CodeLove, Mint, Kenney and Quaternius, where the per-asset records support each entry.
- Animals: CodeLove, Kenney and Quaternius.
- Vehicles: CodeLove, Mint, Kenney and Quaternius.
- Environments: Mint and Tevy, with Quaternius added only when a real environment passes the geometry threshold.
- Animation: CodeLove, Kenney and Quaternius, indexed only where animation channels actually exist in the source GLB.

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
