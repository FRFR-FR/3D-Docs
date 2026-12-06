/**
 * 20-second, 9:16 StykAnimate edit with exactly three stick-figure characters.
 * The pickaxe and woodcutting axe are carried as visual props; neither is used
 * in the choreography. The action is a non-contact sequence of dodges, feints,
 * spins, hops and near-misses.
 */
import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";
import { pathToFileURL } from "node:url";

const stykRoot = process.env.STYK_ROOT;
const outputDir = process.env.OUTPUT_DIR || "output/stykanimate_20s_three_character";
if (!stykRoot) throw new Error("STYK_ROOT must point to StykAnimate-App.");

const { emptyDocument, defaultFigure, createObject, createFrame } =
  await import(pathToFileURL(path.join(stykRoot, "src/demo.mjs")).href);

const WIDTH = 540;
const HEIGHT = 960;
const FPS = 24;
const DURATION = 20;
const FRAME_COUNT = FPS * DURATION;
const FLOOR_Y = 820;
const ROOT_Y = 680;
const FIGURE_SCALE = 0.78;
const BASE_X = [115, 270, 425];

const COLORS = {
  blue: [33, 154, 255],
  coral: [255, 83, 83],
  gold: [255, 198, 48],
  dark: [28, 39, 64],
  steel: [170, 190, 210],
  wood: [151, 94, 52],
  white: [238, 245, 255],
  cyan: [66, 220, 255],
};

const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
const smooth = (t) => {
  const v = clamp(t, 0, 1);
  return v * v * (3 - 2 * v);
};
const lerp = (a, b, t) => a + (b - a) * t;

function segment(id, parentId, length, angle, thickness, color, extra = {}) {
  return {
    segment_id: id,
    parent_id: parentId,
    length,
    angle_rad: angle,
    thickness,
    bend_rad: 0,
    primitive_code: 0,
    aux_code: 0,
    flags: 0,
    segment_type: "line",
    segment_kind: "line",
    color_rgb: color,
    transparency: 0,
    visible: true,
    z_order: id,
    ...extra,
  };
}

function figure(id, name, segments) {
  return {
    figure_type_id: id,
    name,
    segment_count: segments.length,
    segments,
    polyfills: [],
    image_assets: [],
    text_assets: [],
  };
}

function makeCharacter(id, name, color) {
  const f = defaultFigure(id);
  f.name = name;
  for (const part of f.segments) {
    part.color_rgb = color;
    part.thickness = part.segment_id === 1 ? 15 : 10;
  }
  // Keep the native circular head and colour it consistently with the body.
  Object.assign(f.segments[1], {
    primitive_code: 3,
    flags: 3,
    segment_type: "circle",
    segment_kind: "circleFill",
    thickness: 0,
  });
  return f;
}

const blue = makeCharacter(1, "Blue", COLORS.blue);
const coral = makeCharacter(2, "Coral", COLORS.coral);
const gold = makeCharacter(3, "Gold", COLORS.gold);

// The props are deliberately kept as visible carried gear behind their owners.
const miningPickaxe = figure(4, "Mining Pickaxe", [
  segment(1, 0, 104, -1.18, 8, COLORS.wood),
  segment(2, 1, 35, 0.02, 11, COLORS.steel),
  segment(3, 1, 31, Math.PI - 0.02, 11, COLORS.steel),
  segment(4, 2, 18, -0.62, 9, COLORS.steel),
  segment(5, 3, 18, Math.PI + 0.62, 9, COLORS.steel),
]);
const woodcuttingAxe = figure(5, "Woodcutting Axe", [
  segment(1, 0, 104, -1.42, 8, COLORS.wood),
  segment(2, 1, 34, -0.08, 13, COLORS.steel),
  segment(3, 2, 28, 1.55, 10, COLORS.steel),
  segment(4, 1, 12, -2.2, 7, COLORS.steel),
]);

const ground = figure(6, "Stage Floor", [
  segment(1, 0, 480, 0, 5, COLORS.dark),
]);
const sideLights = figure(7, "Arena Side Lights", [
  segment(1, 0, 760, -Math.PI / 2, 4, COLORS.cyan),
  segment(2, 0, 760, -Math.PI / 2, 4, COLORS.coral),
]);
const beatBurst = figure(8, "Beat Burst", [
  segment(1, 0, 24, 0, 5, COLORS.cyan),
  segment(2, 0, 24, Math.PI / 3, 5, COLORS.white),
  segment(3, 0, 24, (2 * Math.PI) / 3, 5, COLORS.gold),
  segment(4, 0, 24, Math.PI, 5, COLORS.coral),
  segment(5, 0, 24, (4 * Math.PI) / 3, 5, COLORS.white),
  segment(6, 0, 24, (5 * Math.PI) / 3, 5, COLORS.cyan),
]);

const document = emptyDocument();
document.canvas_width = WIDTH;
document.canvas_height = HEIGHT;
document.fps = FPS;
document.figure_types = [
  blue, coral, gold, miningPickaxe, woodcuttingAxe, ground, sideLights, beatBurst,
];
document.keyframes = [];
document._styk.name = "Three-Character Brazilian Phonk Showdown";
document._styk.format = "StykAnimate";
document._styk.format_version = 1;

const BASE_POSE = [
  -Math.PI / 2 + 0.02, -Math.PI / 2 + 0.02,
  1.05, 1.32, 2.02, 1.65,
  1.12, 1.52, 2.00, 1.68,
];

const GUARD_POSE = [
  -Math.PI / 2 + 0.04, -Math.PI / 2 + 0.04,
  -0.95, -0.42, -2.22, -2.76,
  1.02, 1.72, 2.12, 1.30,
];

const DUCK_POSE = [
  -Math.PI / 2 + 0.22, -Math.PI / 2 + 0.22,
  -0.45, 0.18, -2.72, -2.15,
  0.72, 2.10, 2.42, 1.26,
];

const LEAP_POSE = [
  -Math.PI / 2 - 0.05, -Math.PI / 2 - 0.05,
  -1.22, -0.40, -1.95, -2.65,
  0.65, 2.32, 2.45, 1.10,
];

const SPIN_POSE = [
  -Math.PI / 2 + 0.12, -Math.PI / 2 + 0.12,
  -0.65, 0.48, -2.60, -3.10,
  0.90, 1.95, 2.20, 1.15,
];

const VICTORY_POSE = [
  -Math.PI / 2, -Math.PI / 2,
  -1.30, -1.82, -1.85, -1.30,
  1.06, 1.55, 2.06, 1.58,
];

function blendPose(a, b, t) {
  return a.map((v, i) => lerp(v, b[i], t));
}

function poseAt(actorIndex, frame) {
  const beat = (frame / FPS) * (140 / 60) * Math.PI * 2;
  const bob = Math.sin(beat + actorIndex * 1.9) * 2.5;
  const walk = BASE_POSE.slice();
  const swing = Math.sin(beat + actorIndex * 1.2);
  walk[2] = 1.05 - swing * 0.48;
  walk[3] = 1.32 - swing * 0.33;
  walk[4] = 2.02 + swing * 0.48;
  walk[5] = 1.65 + swing * 0.33;
  walk[6] = 1.12 + swing * 0.24;
  walk[7] = 1.52 + Math.max(0, -swing) * 0.60;
  walk[8] = 2.00 - swing * 0.24;
  walk[9] = 1.68 + Math.max(0, swing) * 0.60;

  if (frame < 62) {
    return { pose: blendPose(BASE_POSE, GUARD_POSE, smooth(frame / 62)), y: ROOT_Y + bob };
  }
  if (frame < 122) {
    return { pose: blendPose(GUARD_POSE, walk, smooth((frame - 62) / 60)), y: ROOT_Y + bob };
  }
  if (frame < 188) {
    const local = frame - 122;
    if (actorIndex === 0) {
      const t = local / 66;
      return { pose: t < 0.55 ? blendPose(GUARD_POSE, DUCK_POSE, smooth(t / 0.55)) : blendPose(DUCK_POSE, GUARD_POSE, smooth((t - 0.55) / 0.45)), y: ROOT_Y + 24 * Math.sin(Math.PI * t) };
    }
    if (actorIndex === 1) {
      const t = local / 66;
      return { pose: t < 0.52 ? blendPose(GUARD_POSE, LEAP_POSE, smooth(t / 0.52)) : blendPose(LEAP_POSE, GUARD_POSE, smooth((t - 0.52) / 0.48)), y: ROOT_Y - 86 * Math.sin(Math.PI * t) };
    }
    const t = local / 66;
    return { pose: t < 0.5 ? blendPose(GUARD_POSE, SPIN_POSE, smooth(t / 0.5)) : blendPose(SPIN_POSE, GUARD_POSE, smooth((t - 0.5) / 0.5)), y: ROOT_Y - 24 * Math.sin(Math.PI * t) };
  }
  if (frame < 260) {
    const local = frame - 188;
    const t = local / 72;
    if (actorIndex === 0) {
      return { pose: blendPose(GUARD_POSE, LEAP_POSE, Math.sin(Math.PI * t)), y: ROOT_Y - 72 * Math.sin(Math.PI * t) };
    }
    if (actorIndex === 1) {
      return { pose: blendPose(GUARD_POSE, DUCK_POSE, Math.sin(Math.PI * t)), y: ROOT_Y + 18 * Math.sin(Math.PI * t) };
    }
    return { pose: blendPose(GUARD_POSE, SPIN_POSE, Math.sin(Math.PI * t)), y: ROOT_Y - 40 * Math.sin(Math.PI * t) };
  }
  if (frame < 348) {
    const t = (frame - 260) / 88;
    const active = [DUCK_POSE, SPIN_POSE, LEAP_POSE][actorIndex];
    return {
      pose: blendPose(GUARD_POSE, active, 0.5 + 0.5 * Math.sin(t * Math.PI * 4 + actorIndex)),
      y: ROOT_Y - (actorIndex === 1 ? 55 : 34) * Math.max(0, Math.sin(t * Math.PI * 4 + actorIndex)),
    };
  }
  if (frame < 426) {
    const t = (frame - 348) / 78;
    const active = actorIndex === 0 ? SPIN_POSE : actorIndex === 1 ? LEAP_POSE : DUCK_POSE;
    return {
      pose: blendPose(GUARD_POSE, active, Math.pow(Math.sin(t * Math.PI * 3 + actorIndex), 2)),
      y: ROOT_Y - 66 * Math.max(0, Math.sin(t * Math.PI * 3 + actorIndex)),
    };
  }
  const t = smooth((frame - 426) / 30);
  return { pose: blendPose(GUARD_POSE, VICTORY_POSE, t), y: ROOT_Y - 16 * Math.sin(t * Math.PI) };
}

function actorX(actorIndex, frame) {
  const base = BASE_X[actorIndex];
  if (frame < 62) {
    const starts = [-45, 585, 270];
    return lerp(starts[actorIndex], base, smooth(frame / 62));
  }
  if (frame < 122) return base + 4 * Math.sin(frame * 0.10 + actorIndex);
  if (frame < 188) {
    const t = (frame - 122) / 66;
    return base + [34, -12, -30][actorIndex] * Math.sin(Math.PI * t);
  }
  if (frame < 260) {
    const t = (frame - 188) / 72;
    return base + [-24, 30, 8][actorIndex] * Math.sin(Math.PI * t);
  }
  if (frame < 426) {
    return base + (18 + actorIndex * 4) * Math.sin((frame - 260) * 0.12 + actorIndex * 1.8);
  }
  return base + [0, 0, 0][actorIndex];
}

function footY(rootY, angles, hipIndex, kneeIndex) {
  return rootY + FIGURE_SCALE * (
    66 * Math.sin(angles[hipIndex]) + 63 * Math.sin(angles[kneeIndex])
  );
}

let maxFootY = -Infinity;
let minFootY = Infinity;
let totalCharacterInstances = 0;
let totalBeatBursts = 0;
const characterFigures = [blue, coral, gold];

for (let frameIndex = 0; frameIndex < FRAME_COUNT; frameIndex += 1) {
  const objects = [];
  const floorObject = createObject(ground, 90, 30, FLOOR_Y);
  const lightsObject = createObject(sideLights, 91, 13, 785);
  lightsObject.scale = 0.92;
  objects.push(floorObject, lightsObject);

  const states = [];
  for (let actorIndex = 0; actorIndex < 3; actorIndex += 1) {
    const state = poseAt(actorIndex, frameIndex);
    const x = actorX(actorIndex, frameIndex);
    const y = state.y;
    states.push({ x, y, angles: state.pose });

    const lowestRight = footY(y, state.pose, 6, 7);
    const lowestLeft = footY(y, state.pose, 8, 9);
    maxFootY = Math.max(maxFootY, lowestRight, lowestLeft);
    minFootY = Math.min(minFootY, lowestRight, lowestLeft);

    // Tool props stay mounted at the carrier's side/back, separate from the action.
    if (actorIndex === 0) {
      const prop = createObject(miningPickaxe, 200, x - 43, y - 46, { scale: 0.54 });
      objects.push(prop);
    } else if (actorIndex === 1) {
      const prop = createObject(woodcuttingAxe, 201, x + 38, y - 42, { scale: 0.58 });
      objects.push(prop);
    }

    const character = createObject(characterFigures[actorIndex], 100 + actorIndex, x, y, {
      scale: FIGURE_SCALE,
      angles: state.pose,
    });
    objects.push(character);
    totalCharacterInstances += 1;
  }

  // Small graphic beat flashes occupy empty space between performers; no contact is shown.
  const beatFrames = (FPS * 60) / 140;
  const nearestBeat = Math.round(frameIndex / beatFrames);
  const burstCenter = nearestBeat * beatFrames;
  const burstAge = frameIndex - burstCenter;
  if (burstAge >= 0 && burstAge < 7 && nearestBeat % 2 === 1 && frameIndex > 30) {
    const t = burstAge / 7;
    const burstX = nearestBeat % 4 === 1 ? 190 : 350;
    const burstY = 485 + (nearestBeat % 3) * 35;
    const flash = createObject(beatBurst, 300 + nearestBeat, burstX, burstY, {
      scale: 0.55 + 0.9 * (1 - t),
    });
    objects.push(flash);
    totalBeatBursts += 1;
  }

  const keyframe = createFrame(objects, 1);
  keyframe._styk = { easing: { interpolation: "constant" } };
  document.keyframes.push(keyframe);
}

if (document.keyframes.length !== FRAME_COUNT) {
  throw new Error("Expected exactly " + FRAME_COUNT + " frames.");
}
if (totalCharacterInstances !== FRAME_COUNT * 3) {
  throw new Error("Character-count validation failed; each frame must contain exactly three characters.");
}
if (maxFootY > FLOOR_Y + 8) {
  throw new Error("Floor clearance validation failed: lowest foot Y=" + maxFootY.toFixed(2));
}

await mkdir(outputDir, { recursive: true });
const projectName = "stykanimate_20s_three_character_showdown.styk";
const projectPath = path.join(outputDir, projectName);
await writeFile(projectPath, JSON.stringify(document, null, 2) + "\n", "utf8");

const report = {
  app: "StykAnimate",
  app_source: "https://github.com/filippocalippo/StykAnimate-App",
  pinned_engine_commit: "886faaafc199e034b7a12dd2822b6e4073554abc",
  title: "Three-Character Brazilian Phonk Showdown",
  duration_seconds: DURATION,
  fps: FPS,
  frame_count: FRAME_COUNT,
  canvas: { width: WIDTH, height: HEIGHT, aspect_ratio: "9:16" },
  render_target: { width: 720, height: 1280 },
  character_count: 3,
  characters: ["Blue", "Coral", "Gold"],
  visual_props: ["Mining pickaxe carried as a back/side prop", "Woodcutting axe carried as a back/side prop"],
  choreography: "Non-contact stick-figure action: guarded poses, dodges, ducking, spins, hops, feints and near-misses. Props remain carried and are not used in the choreography.",
  soundtrack: "Original 140 BPM phonk-inspired instrumental generated locally by make_phonk.py; no third-party music samples.",
  validation: {
    expected_characters_per_frame: 3,
    observed_character_instances: totalCharacterInstances,
    floor_y: FLOOR_Y,
    max_foot_y: Number(maxFootY.toFixed(3)),
    min_foot_y: Number(minFootY.toFixed(3)),
    beat_flash_instances: totalBeatBursts,
  },
  editable_project: projectName,
};
await writeFile(path.join(outputDir, "animation_report.json"), JSON.stringify(report, null, 2) + "\n", "utf8");
console.log(JSON.stringify({ projectPath, report }, null, 2));
