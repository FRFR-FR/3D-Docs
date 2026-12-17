# Meme and MCU Media Archive

This folder adds an automated, multi-source acquisition workflow to 3D-Docs.

## What it does

- Searches openly indexed meme/reaction images through **Openverse** and **Wikimedia Commons**.
- Attempts to download up to **10,000 unique image files**, subject to actual search results, source availability, API limits, validation, and deduplication.
- Labels each downloaded image with the search term, title, creator, original page, direct media URL, declared licence, licence URL, attribution, provider, file size, SHA-256 and local archive path.
- Keeps failed, restricted, or uncertain candidate records in a separate CSV for manual review.
- Includes an initial reference index of famous meme templates, including Nazaré Confusa (the maths lady), Confused Nick Young, the suspicious/side-eye dog and the laptop-explanation meme description.
- Creates a separate MCU section with 1,000 YARN/GIPHY discovery searches.

## Important distinction: MCU index vs. actual clips

The MCU section is a **1,000-row discovery index**, not a claim that 1,000 clips have been downloaded or individually verified. It links searches for MCU titles, characters, lines and reaction moments to YARN-indexed search results and GIPHY. MCU film/TV video is not mirrored into this ZIP. A clip appearing on YARN or GIPHY does not grant permission to redistribute it. Fair use is a fact-specific legal defence, not a blanket licence.

## Licence labels

The archive preserves the source's declared rights information. CC0 and public-domain labels, CC BY, CC BY-SA, non-commercial variants and no-derivatives variants are explicitly distinguished. A downloaded file is **not automatically cleared for every use**. Verify the original page, rights holder, licence version and any third-party material in the image before publishing or monetising it.

Openverse specifically cautions that it cannot guarantee the accuracy of a work's licence information. This archive therefore preserves source URLs and attribution fields so each item can be checked. Images with no stated licence are retained as reference records where discovered, not represented as free-to-use files.

## Build and publish

The workflow starts automatically when this folder or its workflow file is pushed to main, and can also be run manually from GitHub Actions. It searches both providers, validates downloaded image bytes, deduplicates by SHA-256, produces CSV/JSON catalogues and a ZIP, uploads a 90-day Actions artifact, and creates a public GitHub Release asset when the ZIP is below the conservative single-asset size threshold.

The search target is 10,000 files; it is a target, not a guaranteed result count. The final count is written to ARCHIVE_STATS.json inside the generated archive.


## Modern meme expansion

The acquisition script now searches an expanded 2023–2026 modern meme set and writes a separate modern meme reference CSV and JSON into the ZIP. The curated list includes 2026's current formats from meme.com, Memegician and Boston University's December 16 roundup, plus recent 2025–2023 formats. The special dog and laptop-pair descriptions from the user are separately labelled so they do not get confused with unrelated dog or office photos.

The committed [modern meme index in the main asset library](../assets/memes/README.md) is the browseable reference list.


## 500 additional meme references

The public repository's expanded index now contains 500 additional distinct labelled references. The acquisition engine reads `assets/memes/expanded_meme_index.csv` and appends all 500 search phrases to its multi-source search seeds.

The engine's general-reuse download filter is restricted to public domain/CC0, CC BY and CC BY-SA. Non-commercial-only (NC) and no-derivatives (ND) assets are not downloaded into the general-reuse media pack. All candidates, including restricted or unclear licences, are preserved in the manual-review CSV. This index is not a 500-file image archive.


## New reaction indexes wired into acquisition

The meme search seed loader now reads three separate library indexes on every build:
- `assets/memes/expanded_meme_index.csv` — the earlier 500-entry expansion.
- `assets/memes/spongebob_meme_index.csv` — 100 SpongeBob character and scene reactions.
- `assets/memes/additional_meme_index.csv` — 500 further references across classic reactions, animals, gaming, film/TV/anime and viral videos/audio.

These 600 new references are query/catalogue entries, not a claim that 600 image files have already been acquired. The next successful build searches their query phrases through Openverse and Wikimedia Commons and only includes media files with acceptable declared reuse metadata. The special skeleton-brain and pencil-sketch descriptions are preserved as user-described search aliases and require visual matching before use.
