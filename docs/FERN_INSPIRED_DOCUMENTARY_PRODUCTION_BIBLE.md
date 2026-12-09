# Fern-Inspired 3D Documentary Production Bible

**Repository:** FRFR-FR/3D-Docs  
**Purpose:** a repeatable, asset-first Blender pipeline for original 3D documentaries that share broad production qualities visible in Fern's public work without copying its shots, scripts, characters, or proprietary designs.

## 1. Scope and research limits

Fern describes its channel as armchair documentaries and says its work began with animation to explain complex information, later expanding into on-the-ground reporting and interviews. Its public team page identifies separate art directors, 3D animators, writers, editors, fact-checkers, producers, and narrators. Fern is therefore a studio workflow, not one person's fixed Blender preset. The public pages do not disclose a complete software stack, camera specification, lighting rig, render settings, or internal asset library.

This is a reverse-engineered production target based on public channel material, visible examples, official team information, and video credits. It is not an official Fern production manual and should not be treated as a frame-by-frame recipe. The goal is to build an original visual system with comparable clarity, cinematic intent, scene specificity, and editorial discipline.

Reference links:
- Fern channel: https://www.youtube.com/@fern-tv
- Fern about and team: https://www.watchfern.com/about
- Fern channel homepage: https://www.watchfern.com/
- Example recent video and music credits: https://www.youtube.com/watch?v=grBaH7LMnEY

## 2. The central visual principle

Treat each scene as a miniature documentary reconstruction of a real place, activity, object, or system. The environment must explain the story. The character must have a readable role. The camera must make the important fact easy to understand.

The desired result is **stylized documentary realism**:
- believable scale, proportions, architecture, furniture, and props;
- recognisable human characters with readable human geometry and natural silhouettes; approved cast may use single-colour matte materials (white, blue, yellow, red or orange) for clear role coding, but must never be mannequins or display dummies;
- controlled, restrained materials rather than shiny game-like plastic;
- cinematic light motivated by the location and time of day;
- clear compositions with strong foreground, middle-ground, and background separation;
- continuous but purposeful camera or character movement;
- a consistent visual language across every scene in the episode.

A scene should never look like an empty room containing a generic stand-in. It should look like a specific room that a real person could use, with the correct furniture, clutter, signs of use, lighting sources, and objects needed by the story.

## 3. Character design and continuity

### 3.1 Human characters

Use imported, rigged characters as the base. Use full human character geometry with natural proportions and coherent faces. For Fern-inspired explanatory scenes, apply a single matte colour across the imported human model to create a clean, colour-coded figure; this is a material treatment, not a mannequin substitute. Keep role continuity through character ID, pose, staging and action.

Character readability comes from:
- clothing and silhouette: office worker, technician, investigator, commuter, researcher, courier, executive, or other story-specific role;
- body shape and posture: relaxed, hurried, attentive, tired, confident, or uncertain;
- props: laptop, bag, clipboard, phone, tool case, papers, or other relevant objects;
- staging: where the character stands, what they look at, and what they interact with;
- consistent scale and wardrobe across scenes.

Build a small cast of reusable archetypes, not one generic person duplicated everywhere. Keep a character ID, rig ID, wardrobe variant, scale, material preset, and allowed animation list in the asset registry. Reuse the same character for the same named role throughout an episode.

### 3.2 Animal characters

Use actual imported, rigged animal assets only where the story requires them. An animal must have a suitable skeleton, deformation, and motion clips; a static model with a moving camera is not a substitute for an animated animal. Keep species, scale, coat/fur treatment, and markings consistent across shots.

### 3.3 Animation quality

The animation must have weight and clear contacts:
- walk cycles must travel in the direction the body faces;
- feet must not slide, float, or penetrate the floor;
- hands must reach the intended object, make visible contact, and remain attached during a pickup or carry;
- the prop must not move before contact;
- sitting, standing, turning, reaching, and carrying need anticipation and follow-through;
- secondary motion should be subtle and consistent;
- animation must match the narration's verb and timing.

Use imported clips and retarget them to compatible rigs. Store the clip name, source, licence, frame range, root-motion behaviour, and compatible skeleton in the animation index. Prefer non-violent everyday acting clips such as walk, idle, sit, stand, gesture, talk, laugh, eat, carry, point, work, and friendly interaction. The library should not include combat choreography.

## 4. Wardrobe, materials, and palette

The people and the environment should belong to one art direction. Do not mix a photoreal person with a toy-like room or a glossy game asset with matte architectural models unless the contrast is deliberate.

Recommended material language:
- skin surfaces: matte, soft, with restrained roughness variation;
- clothing: cloth-like roughness, seams and folds where supplied by the imported model, no excessive specular sheen;
- furniture and architecture: physically plausible roughness, subtle edge wear, believable wood, metal, glass, concrete, and fabric;
- glass: controlled reflections and transparency so the silhouette remains legible;
- environment props: use the material supplied by the licensed asset first, then adjust only enough to bring the scene into the same palette.

Use a restrained base palette: neutral greys, warm off-whites, dark charcoal, muted browns, natural greens, and location-specific colours. Add one or two saturated story accents to direct attention. The accent can be a person, object, route, screen, or area of the set. Do not colour every object as a hero object.

Use a consistent colour-management pipeline. The repository default is AgX; maintain it as the baseline and compare representative frames before changing it. Avoid crushed blacks, clipped highlights, over-saturated red/blue lighting, and excessive bloom.

## 5. Environments and set dressing

Environment choice is one of the biggest quality multipliers. Each scene should be built from a scene-specific set plan.

### 5.1 Environment categories

Maintain reusable imported environment collections for:
- homes and apartments;
- offices and boardrooms;
- workshops, factories, and warehouses;
- laboratories and technical rooms;
- server rooms and data centres;
- streets, shops, and public buildings;
- transport interiors and exterior streetscapes;
- rural, forest, coastal, and industrial outdoor locations;
- historic interiors and period streets.

A full-room asset is preferable when it is sufficiently accurate and licence-clear. Otherwise assemble the location from imported architectural kits, furniture, lighting, and props. Do not create procedural primitives as the main subject; Python should import, arrange, rig, shade, light, and animate external assets.

### 5.2 Set-dressing checklist

Before animating, list what the audience should see:
- architectural shell and floor plan;
- large furniture and machinery;
- story-critical hero props;
- secondary objects that make the place believable;
- practical light sources;
- background dressing that establishes time, geography, and purpose.

Do not add decorative clutter that competes with the narrated fact. Every significant object should have a reason to be in the scene.

### 5.3 Spatial continuity

Keep doors, windows, furniture, desks, computer displays, and key props in consistent locations while a scene continues. Match camera direction between adjacent shots where possible. Build a top-down blocking map for complex rooms before placing the camera.

## 6. Lighting

The light must communicate the place and the story, not merely make the objects visible.

Use a motivated lighting hierarchy:
1. **Key:** a large soft source matching the apparent window, overhead fixture, sun, or practical lamp.
2. **Fill:** restrained ambient lift to preserve information in the shadow side.
3. **Rim or separation:** subtle edge separation when the character merges into the background.
4. **Practical sources:** visible lamps, monitors, windows, streetlights, or industrial fixtures that justify local illumination.
5. **Environment contribution:** an HDRI or world light for broad ambient response, kept low enough not to flatten the key direction.

Useful scene patterns:
- daytime office: broad window key, neutral fill, soft contact shadows;
- night office: monitor or desk practicals, a restrained cool ambience, selective warm pools;
- factory: strong motivated overhead fixtures, darker corners, visible depth through the space;
- outdoor overcast: broad soft sky, low contrast, detailed background;
- late evening: warm practicals against a cool ambient environment.

Add ambient occlusion/contact shadows carefully. They should anchor feet and furniture, not create black outlines. Use volumetric haze only when it has a physical reason and improves depth. Avoid heavy fog as a universal preset.

## 7. Camera and composition

### 7.1 Shot-size system

Build a repeatable shot vocabulary:
- **Establishing wide:** explain where the scene is and how the space is organised.
- **Wide action:** show the full character and the important action.
- **Medium:** show body language and interaction with props.
- **Close detail:** show a screen, hand, object, document, machine part, or other factual detail.
- **Overhead or high angle:** explain a floor plan, route, process, layout, or movement through a location.
- **Low angle:** use sparingly when a building, machine, or person must feel imposing.
- **POV or over-shoulder:** reveal what the character sees, reads, or operates.

### 7.2 Lens starting points

These are practical starting values for this project, not claimed Fern camera metadata:
- 24–28 mm for establishing views and compact interiors;
- 35–50 mm for most medium documentary shots;
- 65–85 mm for close details and compressed portraits;
- avoid extreme wide-angle distortion unless the geography itself is the subject.

Maintain a coherent lens language through a sequence. Do not change focal length randomly to create artificial variety.

### 7.3 Movement

Use controlled, motivated movement:
- slow push-in to reveal a detail or increase emphasis;
- lateral track to follow a character or reveal a row of objects;
- pull-back to reveal scale or context;
- crane or elevated move to show the geometry of a location;
- restrained orbit to explain the spatial relationship between objects;
- locked-off framing when a fact or diagram needs time to be understood.

A still image should not simply sit on screen. Add a motivated camera move, character action, environmental movement, or a meaningful change in light. Avoid robotic diagonal drifts, constant circling, or movement that has no narrative purpose.

### 7.4 Focus and depth

Use depth of field to guide attention, not hide incomplete environments. Keep enough depth of field to read the room and the key action. Use a tighter focus plane only for genuine detail shots. Keep the focus target stable and test the beginning, middle, and end of every camera move.

## 8. Editing, pacing, and story rhythm

Fern's public positioning is long-form armchair documentary storytelling. The practical lesson for this project is to make every shot advance the explanation.

A useful editorial sequence:
1. **Cold open:** open on a concrete moment, contradiction, consequence, or unanswered question.
2. **Promise:** make clear what the audience will understand by the end.
3. **Context:** introduce the people, place, system, and stakes.
4. **Progression:** move through the events or explanation in logical order.
5. **Escalation:** reveal a complication, failed assumption, or new piece of evidence.
6. **Payoff:** resolve the central question and explain why it matters now.

Suggested starting rhythm for our renders:
- create a new visual beat whenever the narration introduces a new place, action, fact, comparison, or consequence;
- keep simple explanatory shots long enough to read;
- use short inserts for details, reactions, or evidence;
- alternate wide, medium, close, and graphic explanation instead of repeating the same composition;
- use a new shot or a visible internal action every few seconds when the narration is moving quickly, but allow longer holds for complex information.

Do not treat those timings as a fixed rule. A shot should last as long as its information needs. Pacing is a relationship between narration, visual change, music, sound effects, and comprehension.

### 8.1 Visual change without visual noise

A new shot does not always require a new environment. A single environment can support multiple useful angles and actions. Reuse a set when the story remains in the same place, but vary shot scale, blocking, character action, and focal point. Avoid excessive reuse of the identical rendered clip.

### 8.2 Graphics

Use 3D diagrams, maps, routes, charts, evidence boards, and object cutaways when they explain a factual relationship. Integrate these into the visual world or make them clean editorial inserts. Do not turn the video into a sequence of PowerPoint slides. Text should be short and necessary. This channel's project defaults remain no subtitles/captions unless specifically requested.

## 9. Narration, music, and sound

### 9.1 Narrator

Create an original narrator voice with a calm, confident documentary delivery. Aim for:
- clear diction and natural consonants;
- medium, controlled pace;
- warm, neutral tone;
- measured emphasis on names, dates, numbers, and story turns;
- restrained pitch movement rather than a constant trailer voice;
- brief pauses before reveals and after important facts;
- enough emotional variation to keep the narration human, without overacting.

For this repository, use the project's Qwen3 Voice Design workflow and an original neutral documentary voice description. Do not clone or impersonate a Fern narrator.

A narration pass should be checked for pronunciation, pacing, breath gaps, emphasis, and alignment with the visual action. Fix the script or voice direction before trying to solve every mismatch in the edit.

### 9.2 Music

Use properly licensed tracks or original music. Fern video descriptions can include detailed music credits; a recent public example lists multiple tracks and credits from licensed music libraries. That is useful evidence of the importance of music selection, but it is not permission to reuse those tracks.

Create a small music palette:
- restrained investigative bed;
- curious or exploratory bed;
- tense but controlled pulse;
- reflective ending bed;
- short transitions and stingers.

Music should sit below the voice and change when the story's emotional state changes. Avoid one loop at the same volume for the entire episode.

### 9.3 Sound effects

Sound effects should reinforce action: room tone, footsteps, doors, fabric, typing, paper, machinery, distant traffic, object handling, and transitions. Use a few precise, quiet sounds rather than constant loud effects. Sync every important prop interaction to contact.

## 10. Scene construction and Blender implementation

Use the repository's existing asset-first rule: import externally authored assets; do not create primitive meshes as the visible subject. Scripts may create cameras, lights, constraints, collections, markers, animation data, and render settings.

Per-scene JSON should specify:
- scene ID and duration;
- environment asset IDs;
- character IDs and wardrobe variants;
- prop IDs;
- action clip and frame range;
- character start/end transforms;
- contact targets and prop parent/constraint phases;
- camera type, lens, path, focus target, and movement;
- lighting preset and practical sources;
- output folder and render settings.

Build scenes in separate, repeatable 10-second segments. Each segment should be independently testable and should not overwrite successful renders from another scene.

### 10.1 Animation retargeting

Before using a clip:
- confirm that the source rig is known;
- confirm target rig mapping;
- normalise scale and forward axis;
- inspect root motion and in-place motion separately;
- check frame rate and clip start/end;
- test hips, shoulders, wrists, hands, knees, ankles, and foot contact;
- verify the clip at the actual render camera.

### 10.2 Prop interaction

For pickup, carry, place, and handover shots:
- establish the prop's world position;
- animate the character's approach;
- align the hand target to the actual prop grip point;
- require visible contact before attaching the prop;
- use a zero-offset constraint or a validated attachment transform;
- maintain attachment through the carry;
- release only at the intended placement phase;
- test from multiple views and at intermediate frames.

### 10.3 Rendering

Current project baseline:
- Blender 5.3.0;
- 1280 × 720;
- 24 fps;
- AgX colour management;
- Cycles with denoising and a measured sample budget;
- 2K textures as the default, with higher-resolution assets only when the hero shot needs them;
- H.264 MP4, yuv420p for delivery.

Benchmark before a full render. Render representative frames, estimate job duration, and fail early when the job is unlikely to complete. Keep output folders isolated per scene. Confirm exact frame count, duration, resolution, frame rate, codec, and file size with FFprobe.

## 11. Quality gates

A scene is not finished until it passes all relevant checks.

### Character and animation
- visible skinned mesh and valid armature;
- animation clip exists and is non-empty;
- correct forward direction;
- feet grounded and no obvious sliding;
- hands reach the intended targets;
- no floating, scale pops, or sudden pose changes.

### Set and props
- all registered assets exist;
- asset hashes match;
- no missing textures;
- furniture and objects sit on the floor or their intended support;
- no unmotivated floating props;
- no collisions or interpenetration in hero interactions;
- the room contains the scene-specific set dressing.

### Camera and lighting
- key subject remains in frame;
- camera does not clip through set geometry;
- focus target stays correct;
- highlights and shadows retain detail;
- the important fact is readable at 720p.

### Edit and audio
- narration matches the visible action;
- no unexplained dead air;
- sound effects match contact frames;
- music does not mask narration;
- every shot adds information or emotional context;
- no accidental captions, UI overlays, or blank title-card filler.

### Export
- exact resolution, frame rate, duration, and expected frame count;
- H.264 and yuv420p;
- non-zero audio stream for completed narrated episodes;
- no corrupted or truncated frames;
- final MP4 and QA report saved to the correct scene folder.

## 12. Recommended production workflow

1. Research and outline the story. Separate verified facts from assumptions.
2. Write narration with a clear question, stakes, progression, and payoff.
3. Break narration into 10-second scene blocks.
4. Create a visual beat sheet for each block: place, people, action, prop, camera, light, sound.
5. Search the asset registry before downloading anything.
6. Download only assets with verified licences and provenance.
7. Lock the recurring cast, scale, wardrobe, and environment design.
8. Assemble the scene from imported room, furniture, character, and prop assets.
9. Retarget an appropriate non-violent action clip and validate contact.
10. Animate camera and motivated environmental elements.
11. Render QA frames and validate geometry, motion, lighting, and composition.
12. Render the final 720p segment.
13. Edit segments to the narration, add licensed music and sound effects, and verify the final export.

## 13. What makes the difference between a kitbash and a documentary

A collection of good models is only the starting point. Quality comes from selecting the correct assets, matching their scale and materials, staging the action, lighting the set, and cutting to the narration. The same rig can look convincing in one scene and cheap in another if the clothing, posture, framing, or environment is wrong.

The standard for this repository is not “a person moved in a room.” It is “a specific person performed a readable action in a researched place, and the shot communicated a specific fact.”