# Theranos first-five-minutes Blender master

The Blender master is 41,428,261 bytes. GitHub's browser uploader accepts files up to 25 MiB each, so the exact master is split into three verified byte-for-byte parts. The export workflow reassembles them before launching Blender; no asset or scene data is regenerated.

## Upload the master parts

Upload all three files below into this `production/` folder in one GitHub commit:

- `Theranos_First_Five_Minutes_Animated_Project.blend.part00` (15,728,640 bytes)
- `Theranos_First_Five_Minutes_Animated_Project.blend.part01` (15,728,640 bytes)
- `Theranos_First_Five_Minutes_Animated_Project.blend.part02` (9,970,981 bytes)

The expected SHA-256 for the reconstructed `.blend` is:

`fdfd7c0755e3d418c7512ada29f04ac07fc9d4bdc034290d187537a5c95c4a0c`

The workflow verifies the three part hashes and the reconstructed master hash before rendering.

## Export specification

- 1,280 × 720
- 24 fps
- 7,200 frames
- Exactly 300 seconds
- H.264 MP4

The saved Blender master contains packed image dependencies (five packed images and zero unpacked image files). It currently contains no sequencer audio strips, so the MP4 exported from this exact project will be silent.

## Start the export

After all three parts are committed, the `Export Theranos first five minutes from Blender master` GitHub Actions workflow starts automatically. Its final MP4 is published as the Actions artifact `Theranos-First-Five-Minutes-720p-24fps-MP4`.
