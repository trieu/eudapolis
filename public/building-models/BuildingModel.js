import { BUILDING_CATEGORY_COLORS, FALLBACK_ACCENT_HEX, SHARED_PALETTE } from "./palette.js";

const paletteCache = new WeakMap();

/** Shared materials for one CityMapView, created once and reused by every model. */
function paletteFor(view) {
  let palette = paletteCache.get(view);
  if (!palette) {
    palette = {};
    for (const [key, [hex, options]] of Object.entries(SHARED_PALETTE)) {
      palette[key] = view.createMaterial(key, hex, options);
    }
    Object.freeze(palette);
    paletteCache.set(view, palette);
  }
  return palette;
}

/**
 * Everything a model needs to draw one building: where it is, what it is, and
 * helpers to add primitives. Models only talk to this object, never to CityMapView.
 */
export class BuildContext {
  constructor(view, group, { type, x, y, category }) {
    this.view = view;
    this.group = group;
    this.type = type;
    this.x = x;
    this.y = y;
    this.category = category;

    /** add(name, shape, [x,y,z], [sx,sy,sz], material, [rx,ry,rz]?) */
    this.add = (name, shape, position, size, material, rotation) =>
      view.addScenePrimitive(group, name, shape, position, size, material, rotation);
    /** mat(key, hex, options?) - cached by key on the view. */
    this.mat = (key, hex, options) => view.createMaterial(key, hex, options);
    this.addTree = (tx, tz) => {
      this.add("Tree trunk", "cylinder", [tx, .23, tz], [.07, .4, .07], this.palette.trunk);
      this.add("Tree crown", "sphere", [tx, .54, tz], [.32, .36, .32], this.palette.leaf);
    };
  }

  get palette() { return paletteFor(this.view); }

  /** The category colour material (grey-blue when the category is unknown). */
  get accent() {
    return this.mat(`catalog-${this.category}`, BUILDING_CATEGORY_COLORS[this.category] || FALLBACK_ACCENT_HEX);
  }

  /** Palette + accent in the shape the legacy add*Model helpers expect. */
  get materials() { return { ...this.palette, accent: this.accent }; }

  /** {dx, dy} of the adjacent river tile, or null. Only waterfront models need it. */
  riverDirection() { return this.view.getAdjacentRiverDirection(this.x, this.y); }
}

/**
 * Base class for a building model. A model is stateless: build(ctx) adds the
 * primitives for one building into ctx.group. Register it by the catalog
 * `types` and/or `categories` it draws (exact type wins over category).
 */
export class BuildingModel {
  static types = [];
  static categories = [];

  /** Own-property lookup so a type called "constructor" can't hit Object.prototype. */
  static pick(table, key) {
    return Object.hasOwn(table, key) ? table[key] : undefined;
  }

  build(ctx) {
    throw new Error(`${this.constructor.name} must implement build(ctx).`);
  }
}
