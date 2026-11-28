import * as pc from "playcanvas";

/**
 * Low-poly articulated pedestrian for the PlayCanvas city scene.
 *
 * What changed compared with the primitive-based version:
 *  - Body parts are real tapered meshes (lathe surfaces) instead of non-uniformly
 *    scaled capsules, so shoulders, thighs, calves, head, hands and shoes keep
 *    clean, human silhouettes (no squashed caps, no ball-like shoulders).
 *  - Human proportions (~7.3 heads tall, legs ~54% of height, shoulders ~2 head
 *    widths, hands hanging at mid-thigh).
 *  - Gait: stride, cadence and ground contact are derived from walking speed, so
 *    feet do not skate. The pelvis drops/rises naturally, pelvis and shoulders
 *    counter-rotate, knees flex during swing, feet roll heel-to-toe, elbows bend.
 *  - Smooth turning at waypoints, idle breathing when stopped, soft blob shadow,
 *    small per-pedestrian height variation.
 *
 * Needs PlayCanvas >= 1.58 (pc.Mesh setters / pc.MeshInstance).
 * The model is ~1.75 units tall at scale 1 (the old one was ~1.55), so the default
 * `scale` is 0.9 to keep the same on-screen size as before.
 */

const MATERIALS_BY_PARENT = new WeakMap();
const MESHES_BY_DEVICE = new WeakMap();

const DEFAULT_COLORS = Object.freeze({
  skin: "#b87955",
  skinLight: "#d49a72",
  skinShade: "#a96f53",
  shirt: "#2864c7",
  shirtDark: "#16438d",
  shirtHighlight: "#4382d7",
  drawstring: "#ddd6c9",
  pack: "#48515a",
  packHighlight: "#5b646b",
  strap: "#3d454c",
  pants: "#27313d",
  pantsDark: "#18212b",
  shoes: "#4a5056",
  shoeHighlight: "#c2c0b9",
  sole: "#252a2e",
  hair: "#241b18",
  hairHighlight: "#382923",
  eyes: "#241b18",
  eyeWhite: "#f1e8dc",
  lips: "#87504d",
  belt: "#3a2d28"
});

const DEG = 180 / Math.PI;
const RAD = Math.PI / 180;
const TAU = Math.PI * 2;

/**
 * Hip swing uses a rounded triangle wave instead of a pure sine: the hip angle then
 * changes at an almost constant rate during stance, which keeps the planted foot
 * still on the ground (a sine makes it slide at mid-stance).
 */
const GAIT_ROUNDNESS = .92;
const GAIT_SLOPE = .76; // mean slope of the rounded triangle wave during stance
const TRI_NORM = Math.asin(GAIT_ROUNDNESS);
const roundedTriangle = phase => Math.asin(GAIT_ROUNDNESS * Math.sin(phase)) / TRI_NORM;

const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
const lerp = (a, b, t) => a + (b - a) * t;

/** Skeleton dimensions (units ~ metres, +Z is forward, ground is y = 0). */
export const DIM = Object.freeze({
  thigh: .44,
  shin: .40,
  ankle: .075,      // ankle joint height above the ground
  hipDrop: .03,     // hip joint sits this far below the pelvis origin
  hipHalf: .085,
  shoulderX: .19,
  shoulderY: .47,   // above pelvis origin
  upperArm: .30,
  forearm: .26,
  neckTop: .64,
  headPivot: .665,
  headPivotToChin: .09
});

/* -------------------------------------------------------------------------- */
/* Geometry helpers (pure functions, no PlayCanvas dependency)                */
/* -------------------------------------------------------------------------- */

/**
 * Smooths a [[y, radius], ...] profile (ascending y) with a Catmull-Rom spline on
 * the radius. y stays monotonic so the surface never folds.
 */
export function smoothProfile(points, subdiv = 3) {
  const out = [];
  const n = points.length;
  for (let i = 0; i < n - 1; i++) {
    const [y1, r1] = points[i];
    const [y2, r2] = points[i + 1];
    const r0 = points[Math.max(0, i - 1)][1];
    const r3 = points[Math.min(n - 1, i + 2)][1];
    for (let s = 0; s < subdiv; s++) {
      const t = s / subdiv;
      const t2 = t * t;
      const t3 = t2 * t;
      const r = .5 * (
        2 * r1 +
        (-r0 + r2) * t +
        (2 * r0 - 5 * r1 + 4 * r2 - r3) * t2 +
        (-r0 + 3 * r1 - 3 * r2 + r3) * t3
      );
      out.push([lerp(y1, y2, t), Math.max(0, r)]);
    }
  }
  out.push(points[n - 1]);
  return out;
}

/**
 * Tapered capsule. The TOP cap centre is the origin (y = 0) and the bottom cap
 * centre is at y = -length, so the origin is a natural joint position and the
 * rounded ends act as ball joints. `centered` puts the origin in the middle.
 */
export function capsuleProfile(length, rTop, rBottom, { steps = 4, centered = false } = {}) {
  const shift = centered ? length / 2 : 0;
  const pts = [];
  for (let k = 0; k <= steps; k++) {
    const a = -Math.PI / 2 + (k / steps) * (Math.PI / 2);
    pts.push([-length + rBottom * Math.sin(a) + shift, k === 0 ? 0 : rBottom * Math.cos(a)]);
  }
  for (let k = 0; k <= steps; k++) {
    const a = (k / steps) * (Math.PI / 2);
    pts.push([rTop * Math.sin(a) + shift, k === steps ? 0 : rTop * Math.cos(a)]);
  }
  return pts;
}

export function sphereProfile(r, steps = 6) {
  const pts = [];
  const n = steps * 2;
  for (let k = 0; k <= n; k++) {
    const a = -Math.PI / 2 + (k / n) * Math.PI;
    pts.push([r * Math.sin(a), k === 0 || k === n ? 0 : r * Math.cos(a)]);
  }
  return pts;
}

/** Linear interpolation of the radius of an ascending profile at height y. */
export function radiusAt(profile, y) {
  if (y <= profile[0][0]) return profile[0][1];
  for (let i = 1; i < profile.length; i++) {
    if (y <= profile[i][0]) {
      const [y0, r0] = profile[i - 1];
      const [y1, r1] = profile[i];
      return lerp(r0, r1, (y - y0) / (y1 - y0));
    }
  }
  return profile[profile.length - 1][1];
}

/** Z of the front surface of an elliptical lathe at height y and lateral offset x. */
export function surfaceZ(profile, sz, y, x = 0) {
  const r = radiusAt(profile, y);
  const t = r > 0 ? clamp(x / r, -1, 1) : 0;
  return r * sz * Math.sqrt(1 - t * t);
}

/**
 * Revolves a profile around the Y axis. sx / sz make the cross-section elliptical
 * (normals are corrected for it). Triangles are counter-clockwise from outside.
 */
export function buildLatheData(profile, segments = 12, sx = 1, sz = 1) {
  const cols = segments + 1;
  const positions = [];
  const normals = [];
  const uvs = [];
  const indices = [];
  const n = profile.length;

  for (let i = 0; i < n; i++) {
    const [y, r] = profile[i];
    const prev = profile[Math.max(0, i - 1)];
    const next = profile[Math.min(n - 1, i + 1)];
    let nr = next[0] - prev[0];
    let ny = -(next[1] - prev[1]);
    if (r < 1e-6) {
      nr = 0;
      ny = i === 0 ? -1 : 1;
    } else {
      const len = Math.hypot(nr, ny) || 1;
      nr /= len;
      ny /= len;
    }

    for (let j = 0; j < cols; j++) {
      const a = (j / segments) * TAU;
      const sa = Math.sin(a);
      const ca = Math.cos(a);
      positions.push(r * sa * sx, y, r * ca * sz);
      const nx = (nr * sa) / sx;
      const nz = (nr * ca) / sz;
      const l = Math.hypot(nx, ny, nz) || 1;
      normals.push(nx / l, ny / l, nz / l);
      uvs.push(j / segments, i / (n - 1));
    }
  }

  for (let i = 0; i < n - 1; i++) {
    for (let j = 0; j < segments; j++) {
      const a = i * cols + j;
      const b = a + 1;
      const c = a + cols;
      const d = c + 1;
      indices.push(a, b, d, a, d, c);
    }
  }
  return { positions, normals, uvs, indices };
}

/* -------------------------------------------------------------------------- */
/* Shapes                                                                      */
/* -------------------------------------------------------------------------- */

const TORSO_SZ = .62;
const TORSO_PROFILE = smoothProfile([
  [-.04, 0], [-.035, .12], [-.02, .155], [.06, .152], [.16, .135], [.24, .142],
  [.34, .17], [.42, .18], [.49, .158], [.535, .11], [.565, .055], [.577, 0]
], 3);

const HEAD_SZ = 1.14;
const HEAD_PROFILE = smoothProfile([
  [0, 0], [.004, .022], [.014, .04], [.03, .056], [.055, .07], [.085, .079],
  [.125, .084], [.17, .086], [.205, .077], [.228, .048], [.236, 0]
], 3);

const SLEEVE_PROFILE = [
  [-.292, .0435],
  ...Array.from({ length: 5 }, (_, k) => {
    const a = (k / 4) * (Math.PI / 2);
    return [.052 * Math.sin(a), k === 4 ? 0 : .052 * Math.cos(a)];
  })
];

/** Shape name -> lathe definition. Meshes are created lazily and shared. */
const SHAPES = {
  sphere: { profile: sphereProfile(.5, 6), segments: 14 },
  torso: { profile: TORSO_PROFILE, segments: 24, sz: TORSO_SZ },
  hem: { profile: [[-.048, .14], [-.04, .162], [-.01, .163], [-.004, .156]], segments: 24, sz: TORSO_SZ },
  pelvis: {
    profile: smoothProfile([
      [-.14, 0], [-.135, .06], [-.11, .115], [-.07, .148], [-.02, .157], [.04, .15], [.08, .115], [.1, 0]
    ], 3),
    segments: 20,
    sz: .66
  },
  collar: {
    profile: smoothProfile([[.5, .085], [.53, .092], [.575, .08], [.6, .062]], 3),
    segments: 16,
    sz: .92
  },
  neck: { profile: capsuleProfile(.12, .047, .045), segments: 12 },
  head: { profile: HEAD_PROFILE, segments: 20, sz: HEAD_SZ },
  hairCap: {
    profile: smoothProfile([[.165, .0885], [.185, .0925], [.205, .0905], [.226, .077], [.243, .048], [.251, 0]], 3),
    segments: 20,
    sz: 1.24
  },
  thigh: {
    profile: smoothProfile([
      [-.5, 0], [-.488, .03], [-.455, .056], [-.38, .066], [-.28, .078],
      [-.15, .09], [-.06, .094], [0, .09], [.05, .07], [.09, 0]
    ], 2),
    segments: 14
  },
  shin: {
    profile: smoothProfile([
      [-.43, 0], [-.425, .03], [-.41, .047], [-.32, .049], [-.2, .056],
      [-.12, .062], [-.05, .062], [0, .06], [.04, .042], [.06, 0]
    ], 2),
    segments: 14
  },
  sleeve: { profile: SLEEVE_PROFILE, segments: 14 },
  cuff: { profile: [[-.318, .043], [-.31, .0462], [-.285, .0462], [-.28, .044]], segments: 14 },
  forearm: { profile: capsuleProfile(.26, .036, .027), segments: 12, sz: .92 },
  hand: { profile: capsuleProfile(.05, .028, .02), segments: 10, sx: 1.05, sz: .5 },
  watchBand: { profile: [[-.011, .0305], [.011, .0305]], segments: 14 },
  pack: { profile: capsuleProfile(.12, .13, .13, { centered: true }), segments: 20, sz: .62 },
  shoe: { profile: capsuleProfile(.19, .036, .04), segments: 14, sx: 1.06, sz: .82 },
  sole: { profile: capsuleProfile(.19, .038, .042), segments: 14, sx: 1.1, sz: .36 }
};

function createLatheMesh(device, def) {
  const data = buildLatheData(def.profile, def.segments ?? 12, def.sx ?? 1, def.sz ?? 1);
  const mesh = new pc.Mesh(device);
  mesh.setPositions(data.positions);
  mesh.setNormals(data.normals);
  mesh.setUvs(0, data.uvs);
  mesh.setIndices(data.indices);
  mesh.update(pc.PRIMITIVE_TRIANGLES);
  return mesh;
}

function getMesh(device, shape) {
  let cache = MESHES_BY_DEVICE.get(device);
  if (!cache) {
    cache = new Map();
    MESHES_BY_DEVICE.set(device, cache);
  }
  let mesh = cache.get(shape);
  if (!mesh) {
    mesh = createLatheMesh(device, SHAPES[shape]);
    cache.set(shape, mesh);
  }
  return mesh;
}

function resolveDevice(app, parent) {
  const found = app ?? parent.app ?? (pc.AppBase ?? pc.Application)?.getApplication?.();
  if (!found?.graphicsDevice) {
    throw new Error("WalkingPedestrian could not find the PlayCanvas app. Pass `app` in the options.");
  }
  return found.graphicsDevice;
}

/* -------------------------------------------------------------------------- */
/* Pedestrian                                                                  */
/* -------------------------------------------------------------------------- */

export class WalkingPedestrian {
  constructor({
    name = "Walking pedestrian",
    parent,
    path,
    speed = .4,
    colors = {},
    scale = .9,
    loop = true,
    app = null,
    blobShadow = true,
    turnSpeed = 8,
    variation = .05
  }) {
    if (!parent) throw new Error("WalkingPedestrian requires a parent entity.");
    if (!Array.isArray(path) || path.length < 2) {
      throw new Error("WalkingPedestrian requires at least two path points.");
    }

    this.path = path;
    this.speed = speed;
    this.scale = scale * (1 + (Math.random() * 2 - 1) * variation);
    this.loop = loop;
    this.turnSpeed = turnSpeed;
    this.blobShadow = blobShadow;
    this.currentWaypoint = 0;
    this.walkTime = Math.random() * TAU;
    this.walkBlend = 0;
    this.idleTime = Math.random() * 10;
    this.yaw = 0;
    this.finished = false;
    this.device = resolveDevice(app, parent);
    this.restHipY = DIM.ankle + DIM.shin + DIM.thigh + DIM.hipDrop;

    this.colorPalette = { ...DEFAULT_COLORS, ...colors };
    this.materials = MATERIALS_BY_PARENT.get(parent);
    if (!this.materials) {
      this.materials = new Map();
      MATERIALS_BY_PARENT.set(parent, this.materials);
    }

    this.createMaterials(this.colorPalette);
    this.createCharacter(name, parent);
    this.entity.setLocalPosition(...this.path[0]);
    this.faceFirstSegment();
    this.animate(0, false);
  }

  /* ------------------------------ materials ------------------------------ */

  createMaterials(colors) {
    for (const color of Object.values(colors)) {
      if (this.materials.has(color)) continue;
      const material = new pc.StandardMaterial();
      material.diffuse = new pc.Color().fromString(color);
      material.specular = new pc.Color(.045, .04, .035);
      material.shininess = 10;
      material.update();
      this.materials.set(color, material);
    }
    if (!this.materials.has("__blob")) {
      const blob = new pc.StandardMaterial();
      blob.diffuse = new pc.Color(0, 0, 0);
      blob.emissive = new pc.Color(0, 0, 0);
      blob.useLighting = false;
      blob.opacity = .28;
      blob.blendType = pc.BLEND_NORMAL;
      blob.depthWrite = false;
      blob.update();
      this.materials.set("__blob", blob);
    }
  }

  material(name) {
    return this.materials.get(this.colorPalette[name]) || this.materials.get(this.colorPalette.shirt);
  }

  /* ------------------------------ part helpers --------------------------- */

  part(parent, name, shape, material, { pos = [0, 0, 0], rot = [0, 0, 0], scale = [1, 1, 1], cast = false, receive = true } = {}) {
    const part = new pc.Entity(name);
    part.addComponent("render", {
      meshInstances: [new pc.MeshInstance(getMesh(this.device, shape), material)],
      castShadows: cast,
      receiveShadows: receive
    });
    part.setLocalPosition(...pos);
    part.setLocalEulerAngles(...rot);
    part.setLocalScale(...scale);
    parent.addChild(part);
    return part;
  }

  /** Ellipsoid with the given full diameters. */
  ball(parent, name, material, size, pos, rot = [0, 0, 0], cast = false) {
    return this.part(parent, name, "sphere", material, { pos, rot, scale: size, cast });
  }

  node(parent, name, pos) {
    const e = new pc.Entity(name);
    e.setLocalPosition(...pos);
    parent.addChild(e);
    return e;
  }

  /* ------------------------------ character ------------------------------ */

  createCharacter(name, parent) {
    this.entity = new pc.Entity(name);
    this.entity.setLocalScale(this.scale, this.scale, this.scale);
    parent.addChild(this.entity);

    if (this.blobShadow) {
      this.part(this.entity, "BlobShadow", "sphere", this.materials.get("__blob"), {
        pos: [0, .012, 0],
        scale: [.7, .006, .5],
        receive: false
      });
    }

    // hips (pelvis) is the root of the animated skeleton; it moves up/down with the gait
    this.hips = this.node(this.entity, "Hips", [0, this.restHipY, 0]);
    this.body = this.hips;

    this.part(this.hips, "Pelvis", "pelvis", this.material("pants"), { cast: true });
    this.leftLeg = this.createLeg("Left", -1);
    this.rightLeg = this.createLeg("Right", 1);

    this.spine = this.node(this.hips, "Spine", [0, 0, 0]);
    this.createTorso();
    this.createHoodieDetails();
    this.createBackpack();
    this.createNeckAndHead();
    this.leftArm = this.createArm("Left", -1);
    this.rightArm = this.createArm("Right", 1);
  }

  createTorso() {
    this.part(this.spine, "Torso", "torso", this.material("shirt"), { cast: true });
    this.part(this.spine, "HoodieHem", "hem", this.material("shirtDark"));
  }

  createHoodieDetails() {
    const spine = this.spine;
    const shirtDark = this.material("shirtDark");
    const front = (y, x = 0) => surfaceZ(TORSO_PROFILE, TORSO_SZ, y, x);

    // hood bunched behind the neck + collar around it
    this.ball(spine, "Hood", shirtDark, [.2, .13, .14], [0, .545, -.072]);
    this.part(spine, "Collar", "collar", shirtDark);

    // kangaroo pocket (flattened ellipsoid resting on the belly)
    this.ball(spine, "KangarooPocket", shirtDark, [.17, .085, .05], [0, .2, front(.2, .04)]);

    for (const side of [-1, 1]) {
      const x = side * .032;
      const z = front(.4, .032) + .003;
      this.ball(spine, `HoodString${side}`, this.material("drawstring"), [.012, .11, .012], [x, .4, z]);
      this.ball(spine, `HoodStringEnd${side}`, this.material("drawstring"), [.02, .03, .02], [x, .335, z]);
    }
  }

  createBackpack() {
    const spine = this.spine;
    const pack = this.material("pack");
    const highlight = this.material("packHighlight");
    const strap = this.material("strap");
    const backZ = -surfaceZ(TORSO_PROFILE, TORSO_SZ, .29);
    const packHalfDepth = .13 * .62;
    const packZ = backZ - packHalfDepth + .012;

    this.part(spine, "Backpack", "pack", pack, { pos: [0, .29, packZ], cast: true });
    this.ball(spine, "BackpackPocket", highlight, [.2, .16, .07], [0, .22, packZ - packHalfDepth - .002]);
    this.ball(spine, "BackpackHandle", strap, [.05, .014, .03], [0, .49, packZ]);

    for (const side of [-1, 1]) {
      const x = side * .085;
      this.ball(spine, `BackpackStrap${side}`, strap, [.05, .36, .024], [x, .3, surfaceZ(TORSO_PROFILE, TORSO_SZ, .3, x) + .004]);
      this.ball(spine, `BackpackShoulderStrap${side}`, strap, [.055, .026, .18], [side * .095, .548, -.01]);
    }
  }

  createNeckAndHead() {
    this.part(this.spine, "Neck", "neck", this.material("skin"), { pos: [0, DIM.neckTop, .008] });

    this.head = this.node(this.spine, "Head", [0, DIM.headPivot, .012]);
    // all face coordinates below are measured from the chin
    const skull = this.node(this.head, "HeadModel", [0, -DIM.headPivotToChin, 0]);
    const face = (y, x = 0) => surfaceZ(HEAD_PROFILE, HEAD_SZ, y, x);

    this.part(skull, "Face", "head", this.material("skinLight"), { cast: true });
    this.part(skull, "HairCap", "hairCap", this.material("hair"), { pos: [0, 0, -.01] });
    this.ball(skull, "BackHair", this.material("hair"), [.172, .15, .13], [0, .115, -.052]);
    this.ball(skull, "HairTuft", this.material("hairHighlight"), [.05, .014, .1], [.03, .248, -.01], [0, 0, 10]);

    for (const side of [-1, 1]) {
      this.ball(skull, `Ear${side}`, this.material("skin"), [.016, .045, .032], [side * .082, .115, -.004]);

      const ez = face(.125, .032);
      this.ball(skull, `EyeWhite${side}`, this.material("eyeWhite"), [.026, .017, .014], [side * .032, .125, ez - .002]);
      this.ball(skull, `Eye${side}`, this.material("eyes"), [.012, .012, .008], [side * .032, .125, ez + .0035]);

      this.ball(skull, `Eyebrow${side}`, this.material("hair"), [.034, .007, .01], [side * .033, .152, face(.152, .033) - .001], [0, 0, side * -8]);
    }

    this.ball(skull, "Nose", this.material("skinShade"), [.02, .03, .03], [0, .093, face(.093) + .004]);
    this.ball(skull, "Mouth", this.material("lips"), [.036, .008, .012], [0, .052, face(.052)]);
  }

  createArm(name, side) {
    const upper = this.node(this.spine, `${name}UpperArm`, [side * DIM.shoulderX, DIM.shoulderY, 0]);
    const shirt = this.material("shirt");

    this.ball(upper, `${name}Deltoid`, shirt, [.115, .12, .115], [0, -.005, 0], [0, 0, 0], true);
    this.part(upper, `${name}Sleeve`, "sleeve", shirt, { cast: true });
    this.part(upper, `${name}Cuff`, "cuff", this.material("shirtDark"));

    const elbow = this.node(upper, `${name}Elbow`, [0, -DIM.upperArm, 0]);
    this.part(elbow, `${name}Forearm`, "forearm", this.material("skin"));

    const wrist = this.node(elbow, `${name}Wrist`, [0, -DIM.forearm, 0]);
    this.part(wrist, `${name}Hand`, "hand", this.material("skinLight"), { rot: [-6, 0, 0] });
    this.ball(wrist, `${name}Thumb`, this.material("skinLight"), [.016, .042, .018], [-side * .022, -.036, .012], [0, 0, side * 10]);

    if (side > 0) {
      this.part(elbow, `${name}WatchBand`, "watchBand", this.material("strap"), { pos: [0, -.215, 0] });
      this.ball(elbow, `${name}WatchFace`, this.material("packHighlight"), [.008, .022, .022], [side * .031, -.215, 0]);
    }

    return { upper, elbow, wrist, side };
  }

  createLeg(name, side) {
    const hip = this.node(this.hips, `${name}Hip`, [side * DIM.hipHalf, -DIM.hipDrop, 0]);
    this.part(hip, `${name}UpperLeg`, "thigh", this.material("pants"), { cast: true });

    const knee = this.node(hip, `${name}Knee`, [0, -DIM.thigh, 0]);
    this.part(knee, `${name}LowerLeg`, "shin", this.material("pants"), { cast: true });

    const foot = this.node(knee, `${name}Foot`, [0, -DIM.shin, 0]);
    this.createSneaker(foot, name);

    return { hip, knee, foot, side, toeOut: side * 5 };
  }

  createSneaker(foot, name) {
    const lay = [90, 0, 0]; // lathe axis (Y) -> forward (Z)
    this.part(foot, `${name}Sole`, "sole", this.material("shoeHighlight"), { pos: [0, -.06, .155], rot: lay });
    this.part(foot, `${name}Sneaker`, "shoe", this.material("shoes"), { pos: [0, -.023, .155], rot: lay, cast: true });
    this.ball(foot, `${name}Tongue`, this.material("shoeHighlight"), [.045, .01, .05], [0, .0075, .075], [-10, 0, 0]);
    this.ball(foot, `${name}Lace1`, this.material("sole"), [.045, .005, .008], [0, .0092, .088]);
    this.ball(foot, `${name}Lace2`, this.material("sole"), [.045, .005, .008], [0, .0085, .112]);
  }

  /* -------------------------------- gait --------------------------------- */

  /**
   * Derives cadence and stride from the walking speed so that the stance foot
   * stays planted: v = legLength * sin(hipAmplitude) * omega * slope.
   */
  gait() {
    const v = this.speed / this.scale;
    const legLen = DIM.thigh + DIM.shin;
    const idealOmega = v / (legLen * Math.sin(20 * RAD) * GAIT_SLOPE);
    const omega = clamp(idealOmega, 3.2, 9);
    const sinA = clamp(v / (legLen * omega * GAIT_SLOPE), .08, .5);
    const amplitude = Math.asin(sinA);
    const k = clamp(amplitude / (26 * RAD), 0, 1);

    return {
      omega,
      sinA,
      amplitude,
      hipBias: 2 * RAD,
      kneePeak: lerp(.28, 1, k),
      heelStrike: lerp(.05, .22, k),
      toeOff: lerp(.12, .5, k),
      armAmplitude: lerp(.1, .42, k),
      elbow: lerp(.1, .42, k),
      pelvisYaw: lerp(1.5, 4.5, k) * RAD,
      lean: lerp(1.5, 4.5, k)
    };
  }

  poseLeg(leg, phase, g, w) {
    const s = Math.sin(phase);
    const hip = (Math.asin(g.sinA * roundedTriangle(phase)) + g.hipBias) * w;
    const knee = (.06 + g.kneePeak * Math.max(0, Math.cos(phase + .55))) * w;
    const toeUp = (g.heelStrike * Math.max(0, s) - g.toeOff * Math.max(0, -s)) * w;

    leg.hip.setLocalEulerAngles(-hip * DEG, 0, 0);
    leg.knee.setLocalEulerAngles(knee * DEG, 0, 0);
    // keep the foot flat on the ground, then roll heel -> toe
    leg.foot.setLocalEulerAngles((-toeUp + hip - knee) * DEG, leg.toeOut, 0);

    // vertical distance between hip joint and ankle joint
    return DIM.thigh * Math.cos(hip) + DIM.shin * Math.cos(hip - knee);
  }

  poseArm(arm, phase, g, w) {
    const s = Math.sin(phase);
    const swing = g.armAmplitude * s * w;
    const elbow = .12 + g.elbow * (.5 + .5 * s) * w;
    arm.upper.setLocalEulerAngles(-swing * DEG, 0, arm.side * 3.5);
    arm.elbow.setLocalEulerAngles(-elbow * DEG, 0, 0);
  }

  animate(dt, moving = true) {
    const g = this.gait();
    this.walkBlend += ((moving ? 1 : 0) - this.walkBlend) * Math.min(1, dt * 8);
    if (!moving && this.walkBlend < .002) this.walkBlend = 0;
    const w = this.walkBlend;

    this.idleTime += dt;
    if (moving) this.walkTime += dt * g.omega;
    const phase = this.walkTime;

    const depthLeft = this.poseLeg(this.leftLeg, phase, g, w);
    const depthRight = this.poseLeg(this.rightLeg, phase + Math.PI, g, w);

    // lowest foot always touches the ground -> natural pelvis bob, no floating / sinking
    const hipsY = DIM.ankle + DIM.hipDrop + Math.max(depthLeft, depthRight);

    const sL = Math.sin(phase);
    const pelvisYaw = g.pelvisYaw * sL * w;
    const spineYaw = -pelvisYaw * 2.5;
    const roll = 2 * RAD * Math.cos(phase) * w;
    const sway = .012 * Math.cos(phase) * w;
    const lean = (1 + g.lean * w);

    this.hips.setLocalPosition(sway, hipsY, 0);
    this.hips.setLocalEulerAngles(0, pelvisYaw * DEG, roll * DEG);

    const breath = Math.sin(this.idleTime * 1.7) * .006 * (1 - w);
    this.spine.setLocalEulerAngles(lean, spineYaw * DEG, -roll * .6 * DEG);
    this.spine.setLocalScale(1 + breath * .5, 1 + breath, 1 + breath * .5);

    this.head.setLocalEulerAngles(2 - lean * .5, -(pelvisYaw + spineYaw) * .8 * DEG, 0);

    this.poseArm(this.leftArm, phase + Math.PI, g, w);
    this.poseArm(this.rightArm, phase, g, w);
  }

  /* ------------------------------ movement ------------------------------- */

  faceFirstSegment() {
    for (let i = 1; i < this.path.length; i++) {
      const dx = this.path[i][0] - this.path[0][0];
      const dz = this.path[i][2] - this.path[0][2];
      if (Math.hypot(dx, dz) > .025) {
        this.yaw = Math.atan2(dx, dz) * DEG;
        this.entity.setLocalEulerAngles(0, this.yaw, 0);
        return;
      }
    }
  }

  turnToward(dx, dz, dt) {
    const target = Math.atan2(dx, dz) * DEG;
    const diff = ((((target - this.yaw) % 360) + 540) % 360) - 180;
    this.yaw += diff * Math.min(1, dt * this.turnSpeed);
    this.yaw = ((((this.yaw + 180) % 360) + 360) % 360) - 180;
    this.entity.setLocalEulerAngles(0, this.yaw, 0);
  }

  /** Moves along the path. Returns true when the pedestrian actually moved. */
  advance(dt) {
    if (this.finished || this.path.length < 2) return false;

    const current = this.entity.getLocalPosition();
    let targetIndex = this.currentWaypoint + 1;
    let target = null;

    for (let attempt = 0; attempt <= this.path.length; attempt++) {
      if (targetIndex >= this.path.length) {
        if (!this.loop) {
          this.finished = true;
          return false;
        }
        targetIndex = 0;
      }

      const candidate = this.path[targetIndex];
      const dx = candidate[0] - current.x;
      const dz = candidate[2] - current.z;
      if (Math.hypot(dx, dz) > .025) {
        target = candidate;
        break;
      }
      this.currentWaypoint = targetIndex;
      targetIndex = this.currentWaypoint + 1;
    }
    if (!target) return false;

    const dx = target[0] - current.x;
    const dz = target[2] - current.z;
    const distance = Math.hypot(dx, dz);
    const step = Math.min(this.speed * dt, distance);
    const nextY = target[1] ?? current.y;
    this.entity.setLocalPosition(
      current.x + (dx / distance) * step,
      nextY,
      current.z + (dz / distance) * step
    );
    this.turnToward(dx, dz, dt);
    if (step >= distance - .0001) this.currentWaypoint = targetIndex;
    return true;
  }

  update(dt) {
    if (!(dt > 0) || this.entity.enabled === false) return;
    dt = Math.min(dt, .1);
    const moving = this.advance(dt);
    this.animate(dt, moving);
  }

  destroy() {
    this.entity?.destroy();
  }
}

export default WalkingPedestrian;