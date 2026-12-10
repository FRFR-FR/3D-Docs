# Multi-source asset acquisition policy

## Hard rule

Every import batch must use at least **two independent source providers**. A source is the original catalogue or creator/publisher of the asset, not merely a mirror/CDN hosting the file. The direct download URL, source page, creator/provider, licence, attribution, file dimensions or model metadata, and SHA-256 checksum must be recorded per asset.

The workflow should aim for as many credible providers as the category supports, not stop after the first successful provider. One provider's rate limit, outage, or missing API credential must not prevent other providers from being attempted.

## Historical and documentary images

The American two-party-system archive attempts:

1. Library of Congress — item-level rights statements and high-resolution image resources.
2. The Metropolitan Museum of Art Open Access — only objects with `isPublicDomain=true`, CC0.
3. Smithsonian Open Access — optional API key; only media where the individual media record says `usage.access=CC0`.
4. US National Archives — actual public-domain scans of founding documents.
5. Wikimedia Commons — individual file licence metadata; Public Domain, CC0, CC BY and CC BY-SA accepted; NC and ND rejected; retries and `Retry-After` backoff on rate limits.

No generated portraits, recreated maps, synthetic manuscript scans, or fabricated historical scenes are allowed. Unknown rights are not treated as permission. Source resolution is screened before the derivative is admitted; images are never upscaled.

## 3D models, environments, animals, people, vehicles and animation

Existing collection sources include CodeLove, Mint, and Tevy. New imports are intended to broaden this with individually credited catalogue sources including Kenney, KayKit, Quaternius, Poly Pizza, pmndrs, Poly Haven and ambientCG where the item is offered as CC0. A catalogue mirror is not counted as an original source by itself: the original pack/creator/source family is recorded.

Only genuine, downloadable GLB assets are imported. Rigging and animation metadata are extracted from the GLB file, not inferred from names. An asset is marked animated only when embedded animation channels are actually present. Embedded motion is indexed as an animation entry that points back to its original GLB; it is not described as a separate animation file unless it is one.

Mannequins, robots presented as people, dummy bodies, and generated stand-ins are excluded. Source and licence checks are performed per item. Environmental assets are screened for triangle count/scene completeness where that metadata is available.

## Publication gate

The workflow must verify actual files exist in the public repository, have valid GLB/JPEG/PNG structure, contain recorded provenance and a licence, and match their SHA-256 checksum. A catalogue or downloader script alone does not count as a published asset. Failed or incomplete runs must not claim the target count was reached.

## Optional credentials

- `SMITHSONIAN_API_KEY`: optional free Smithsonian Open Access API key.
- `3DVALLEY_API_KEY`: optional free key for the 3D Valley CC0 model library. Its library is free; generation/editing tools are not used by this importer.

If an optional key is absent, the workflow logs that provider as skipped and continues with the other independent sources.
