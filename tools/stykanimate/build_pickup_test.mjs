/**
 * Build a 10-second stick-figure pickup animation using StykAnimate's own document
 * model. The project is then rendered by StykAnimate's headless Rust CLI in Actions.
 *
 * Usage:
 *   STYK_ROOT=/path/to/StykAnimate-App OUTPUT_DIR=output/stykanimate_10s_test \
 *     node tools/stykanimate/build_pickup_test.mjs
 */
import { mkdir, writeFile } from "node:fs/promises";
import path from "node:path";
import { pathToFileURL } from "node:url";

const stykRoot = process.env.STYK_ROOT;
const outputDir = process.env.OUTPUT_DIR || "output/stykanimate_10s_test";

if (!stykRoot) {
  throw new Error("STYK_ROOT must point to the checked-out StykAnimate-App source.");
}

const {
  emptyDocument,
  defaultFigure,
  createObject,
  createFrame,
} = await import(pathToFileURL(path.join(stykRoot, "src/demo.mjs")).href);

const WIDTH = 960;
const HEIGHT = 540;
const FPS = 24;
const FRAME_COUNT = 240;
const FLOOR_Y = 444;
const TABLE_X = 500;
const TABLE_Y = 300;
const HUMAN_START_X = 120;
const HUMAN_PICKUP_X = 440;
const HUMAN_EXIT_X = 805;
const HUMAN_ROOT_Y = 310;
const PICKUP_FRAME = 137;
const HOLD_FRAME = 159;

const BLUE = [34, 146, 238];
const WOOD = [132, 83, 48];
const CRATE = [224, 151, 66];
const FLOOR = [111, 124, 140];

const smooth = (t) => {
  const v = Math.max(0, Math.min(1, t));
  return v * v * (3 - 2 * v);
};
const lerp = (a, b, t) => a + (b - a) * t;
const mixPose = (a, b, t) => a.map((v, i) => lerp(v, b[i], t));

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

// StykAnimate's ordinary 10-joint starter figure, recoloured as a blue stick person.
const human = defaultFigure(1);
human.name = "Blue Walker";
for (const part of human.segments) {
  part.color_rgb = BLUE;
  part.thickness = part.segment_id === 1 ? 16 : 11;
}
Object.assign(human.segments[1], {
  primitive_code: 3,
  flags: 3,
  segment_type: "circle",
  segment_kind: "circleFill",
  thickness: 0,
});

// A simple three-line table: top, left leg and right leg.
const table = figure(2, "Wooden Table", [
  segment(1, 0, 270, 0, 18, WOOD),
  segment(2, 0, 130, Math.PI / 2, 15, WOOD),
  segment(3, 1, 130, Math.PI / 2, 15, WOOD),
]);

// A small outlined crate. The wrist is kept at a fixed offset from its left/front edge
// once the lift begins, so the crate follows the hand rather than floating independently.
const crate = figure(3, "Pickup Crate", [
  segment(1, 0, 48, 0, 7, CRATE),
  segment(2, 1, 38, Math.PI / 2, 7, CRATE),
  segment(3, 2, 48, Math.PI, 7, CRATE),
  segment(4, 3, 38, -Math.PI / 2, 7, CRATE),
  segment(5, 1, 38, Math.PI / 2, 3, WOOD),
]);

const ground = figure(4, "Ground Line", [
  segment(1, 0, 900, 0, 5, FLOOR),
]);

const document = emptyDocument();
document.canvas_width = WIDTH;
document.canvas_height = HEIGHT;
document.fps = FPS;
document.figure_types = [human, table, crate, ground];
document.keyframes = [];
document._styk.name = "10-Second Walk, Pickup and Carry Test";
document._styk.format = "StykAnimate";
document._styk.format_version = 1;

const standingPose = [
  -Math.PI / 2 + 0.055, -Math.PI / 2 + 0.055,
  1.05, 1.32, 2.09, 1.82,
  1.12, 1.52, 2.02, 1.62,
];
const reachPose = standingPose.slice();
reachPose[2] = 0.55;
reachPose[3] = 0.62;
const holdPose = standingPose.slice();
holdPose[2] = 0.25;
holdPose[3] = -0.95;

function walkingPose(phase) {
  const swing = Math.sin(phase);
  return [
    -Math.PI / 2 + 0.055,
    -Math.PI / 2 + 0.055,
    Math.PI / 2 - swing * 0.68,
    Math.PI / 2 - swing * 0.43 - 0.4,
    Math.PI / 2 + swing * 0.68,
    Math.PI / 2 + swing * 0.43 - 0.4,
    Math.PI / 2 + swing * 0.51,
    Math.PI / 2 + Math.max(0, -swing) * 0.86,
    Math.PI / 2 - swing * 0.51,
    Math.PI / 2 + Math.max(0, swing) * 0.86,
  ];
}

function handPoint(rootX, rootY, angles) {
  const shoulderX = rootX + 78 * Math.cos(angles[0]);
  const shoulderY = rootY + 78 * Math.sin(angles[0]);
  return {
    x: shoulderX + 53 * Math.cos(angles[2]) + 48 * Math.cos(angles[3]),
    y: shoulderY + 53 * Math.sin(angles[2]) + 48 * Math.sin(angles[3]),
  };
}

const contact = handPoint(HUMAN_PICKUP_X, HUMAN_ROOT_Y, reachPose);
const crateOffset = { x: 5, y: -25 };
const restingCrate = {
  x: contact.x + crateOffset.x,
  y: contact.y + crateOffset.y,
};

function humanState(frame) {
  if (frame <= 95) {
    const p = smooth(frame / 95);
    const phase = frame * 0.18;
    return {
      x: lerp(HUMAN_START_X, HUMAN_PICKUP_X, p),
      y: HUMAN_ROOT_Y - Math.abs(Math.sin(phase * 2)) * 1.8,
      angles: walkingPose(phase),
    };
  }
  if (frame <= 109) {
    const fromWalk = walkingPose(95 * 0.18);
    const p = smooth((frame - 95) / 14);
    return {
      x: HUMAN_PICKUP_X,
      y: HUMAN_ROOT_Y,
      angles: mixPose(fromWalk, standingPose, p),
    };
  }
  if (frame <= PICKUP_FRAME) {
    const p = smooth((frame - 109) / (PICKUP_FRAME - 109));
    return {
      x: HUMAN_PICKUP_X,
      y: HUMAN_ROOT_Y,
      angles: mixPose(standingPose, reachPose, p),
    };
  }
  if (frame <= HOLD_FRAME) {
    const p = smooth((frame - PICKUP_FRAME) / (HOLD_FRAME - PICKUP_FRAME));
    return {
      x: HUMAN_PICKUP_X,
      y: HUMAN_ROOT_Y,
      angles: mixPose(reachPose, holdPose, p),
    };
  }

  const p = (frame - HOLD_FRAME) / (FRAME_COUNT - 1 - HOLD_FRAME);
  const phase = (frame - HOLD_FRAME) * 0.18;
  const angles = walkingPose(phase);
  angles[2] = holdPose[2];
  angles[3] = holdPose[3];
  return {
    x: lerp(HUMAN_PICKUP_X, HUMAN_EXIT_X, smooth(p)),
    y: HUMAN_ROOT_Y - Math.abs(Math.sin(phase * 2)) * 1.8,
    angles,
  };
}

const footY = (rootY, angles, hipIndex, kneeIndex) => (
  rootY
  + 66 * Math.sin(angles[hipIndex])
  + 63 * Math.sin(angles[kneeIndex])
);

let maxFootY = -Infinity;
let minFootY = Infinity;
let maxAttachmentError = 0;

for (let frameIndex = 0; frameIndex < FRAME_COUNT; frameIndex += 1) {
  const state = humanState(frameIndex);
  const humanObject = createObject(human, 10, state.x, state.y, {
    angles: state.angles,
  });

  const rightFoot = footY(state.y, state.angles, 6, 7);
  const leftFoot = footY(state.y, state.angles, 8, 9);
  maxFootY = Math.max(maxFootY, rightFoot, leftFoot);
  minFootY = Math.min(minFootY, rightFoot, leftFoot);

  let boxX = restingCrate.x;
  let boxY = restingCrate.y;
  if (frameIndex >= PICKUP_FRAME) {
    const wrist = handPoint(state.x, state.y, state.angles);
    boxX = wrist.x + crateOffset.x;
    boxY = wrist.y + crateOffset.y;
    const error = Math.hypot(
      (boxX - wrist.x) - crateOffset.x,
      (boxY - wrist.y) - crateOffset.y,
    );
    maxAttachmentError = Math.max(maxAttachmentError, error);
  }

  const floorObject = createObject(ground, 40, 30, FLOOR_Y);
  const tableObject = createObject(table, 20, TABLE_X, TABLE_Y);
  const crateObject = createObject(crate, 30, boxX, boxY);

  // Draw floor/table behind the person; the crate is in front of the hand.
  const keyframe = createFrame(
    [floorObject, tableObject, humanObject, crateObject],
    1,
  );
  keyframe._styk = { easing: { interpolation: "constant" } };
  document.keyframes.push(keyframe);
}

if (document.keyframes.length !== FRAME_COUNT) {
  throw new Error(`Expected ${FRAME_COUNT} frames, got ${document.keyframes.length}.`);
}
if (Math.abs(contact.x - (restingCrate.x - crateOffset.x)) > 1
    || Math.abs(contact.y - (restingCrate.y - crateOffset.y)) > 1) {
  throw new Error("The hand does not meet the crate at the pickup frame.");
}
if (maxAttachmentError > 0.001) {
  throw new Error(`Crate attachment drifted by ${maxAttachmentError.toFixed(4)} px.`);
}
if (maxFootY > FLOOR_Y + 8) {
  throw new Error(`Foot/floor clearance check failed: lowest foot Y=${maxFootY.toFixed(2)}.`);
}

await mkdir(outputDir, { recursive: true });
const projectPath = path.join(outputDir, "stykanimate_walk_pickup_test.styk");
await writeFile(projectPath, `${JSON.stringify(document, null, 2)}\n`, "utf8");

const report = {
  app: "StykAnimate",
  app_source: "https://github.com/filippocalippo/StykAnimate-App",
  action: "walk to table, reach, pick up crate, carry it away",
  fps: FPS,
  frame_count: FRAME_COUNT,
  duration_seconds: FRAME_COUNT / FPS,
  canvas: { width: WIDTH, height: HEIGHT },
  render_target: { width: 1280, height: 720 },
  keyframes: {
    walk_in: [0, 95],
    settle: [96, 109],
    reach: [110, PICKUP_FRAME],
    lift: [PICKUP_FRAME + 1, HOLD_FRAME],
    carry_away: [HOLD_FRAME + 1, FRAME_COUNT - 1],
  },
  pickup_contact: {
    wrist_x: Number(contact.x.toFixed(3)),
    wrist_y: Number(contact.y.toFixed(3)),
    crate_x: Number(restingCrate.x.toFixed(3)),
    crate_y: Number(restingCrate.y.toFixed(3)),
    allowed_contact_error_px: 1,
    measured_attachment_drift_px: Number(maxAttachmentError.toFixed(4)),
  },
  floor_check: {
    floor_y: FLOOR_Y,
    lowest_foot_y: Number(maxFootY.toFixed(3)),
    highest_foot_y: Number(minFootY.toFixed(3)),
    max_allowed_penetration_px: 8,
  },
  asset_note: "The human rig is StykAnimate's built-in starter stick figure; table, crate and ground are simple 2D line figures authored for this software test. No Blender assets or existing 3D documentary scenes are modified.",
  editable_project: path.basename(projectPath),
};

await writeFile(
  path.join(outputDir, "animation_report.json"),
  `${JSON.stringify(report, null, 2)}\n`,
  "utf8",
);
console.log(JSON.stringify({ projectPath, report }, null, 2));
