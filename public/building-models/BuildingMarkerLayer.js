import * as pc from "playcanvas";

const ANCHOR_HEIGHT = 1.45;          // marker anchor above the tile (world units)
const SCREEN_MARGIN = 36;            // px outside the stage before a marker is hidden
const HIT_HEIGHTS = [.12, 1.65];     // hit box = a cell-sized prism, projected to the screen
const HIT_OFFSETS = [-.42, .42];

/**
 * The HTML icon/label chips floating above buildings. Elements are created once per
 * building and repositioned in place; screen positions are recomputed at most once
 * per animation frame, with no per-update allocations.
 */
export class BuildingMarkerLayer {
  constructor(view) {
    this.view = view;
    this.items = [];            // [{ key, x, y, element, screenX, screenY, hitBounds, ... }]
    this.byKey = new Map();
    this.hovered = null;
    this.frame = 0;
    this._world = new pc.Vec3();
    this._screen = new pc.Vec3();
  }

  get root() { return this.view.buildingMarkersRoot; }

  add(key, x, y, definition, layout = {
    width: 1, height: 1, markerOffsetX: 0, markerOffsetZ: 0
  }) {
    if (!this.root) return null;
    const element = document.createElement("span");
    element.className = "city-building-marker";
    element.setAttribute("aria-hidden", "true");
    element.dataset.tile = key;
    element.hidden = true; // shown by the first update, so it never flashes at (0, 0)
    const iconElement = document.createElement("span");
    iconElement.className = "city-building-marker-icon";
    const labelElement = document.createElement("span");
    labelElement.className = "city-building-marker-label";
    element.append(iconElement, labelElement);
    const marker = {
      key, x, y, layout, element, iconElement, labelElement, name: null, icon: null,
      screenX: Number.NaN, screenY: Number.NaN, hitBounds: null, left: Number.NaN, top: Number.NaN
    };
    this.refresh(marker, definition);
    this.root.append(element);
    this.items.push(marker);
    this.byKey.set(key, marker);
    if (key === this.hovered) element.classList.add("is-hovered");
    return marker;
  }

  /** Update the text only when the definition changed (e.g. after a language switch). */
  refresh(marker, definition) {
    if (marker.name !== definition.name) {
      marker.name = definition.name;
      marker.element.title = definition.name;
      marker.labelElement.textContent = definition.name;
    }
    if (marker.icon !== definition.icon) {
      marker.icon = definition.icon;
      marker.iconElement.textContent = definition.icon;
    }
  }

  remove(key) {
    const marker = this.byKey.get(key);
    if (!marker) return;
    marker.element.remove();
    this.byKey.delete(key);
    this.items.splice(this.items.indexOf(marker), 1);
  }

  clear() {
    this.root?.replaceChildren();
    this.items.length = 0;
    this.byKey.clear();
  }

  /** Move the hover highlight; touches only the previous and the new marker. */
  setHovered(key) {
    if (key === this.hovered) return;
    this.byKey.get(this.hovered)?.element.classList.remove("is-hovered");
    this.hovered = key || null;
    this.byKey.get(this.hovered)?.element.classList.add("is-hovered");
  }

  /** Reposition at most once per frame, or right now with `immediate`. */
  requestUpdate(immediate = false) {
    if (immediate || typeof requestAnimationFrame !== "function") {
      this.#cancelFrame();
      this.update();
    } else if (!this.frame) {
      this.frame = requestAnimationFrame(() => { this.frame = 0; this.update(); });
    }
  }

  /** Apply a pending update now; call before reading screenX/hitBounds for picking. */
  flush() {
    if (!this.frame) return;
    this.#cancelFrame();
    this.update();
  }

  update() {
    const view = this.view;
    const camera = view.cameraEntity?.camera;
    if (!camera || !this.root || !this.items.length) return;
    const canvasRect = view.canvas.getBoundingClientRect();
    const stageRect = this.root.getBoundingClientRect();
    const offsetX = canvasRect.left - stageRect.left, offsetY = canvasRect.top - stageRect.top;
    const world = this._world, cell = view.CELL;
    for (const marker of this.items) {
      const worldX = view.gridXToWorld(marker.x) + marker.layout.markerOffsetX;
      const worldZ = view.gridYToWorld(marker.y) + marker.layout.markerOffsetZ;
      const screen = camera.worldToScreen(world.set(worldX, ANCHOR_HEIGHT, worldZ), this._screen);
      const left = screen.x + offsetX, top = screen.y + offsetY;
      const visible = Number.isFinite(left) && Number.isFinite(top) &&
        left >= -SCREEN_MARGIN && left <= stageRect.width + SCREEN_MARGIN &&
        top >= -SCREEN_MARGIN && top <= stageRect.height + SCREEN_MARGIN;
      if (marker.element.hidden === visible) marker.element.hidden = !visible; // write only on change
      if (!visible) {
        marker.screenX = marker.screenY = Number.NaN;
        marker.hitBounds = null;
        marker.left = marker.top = Number.NaN;
        continue;
      }
      marker.screenX = canvasRect.left + screen.x;
      marker.screenY = canvasRect.top + screen.y;
      if (marker.left !== left) { marker.left = left; marker.element.style.left = `${left}px`; }
      if (marker.top !== top) { marker.top = top; marker.element.style.top = `${top}px`; }
      marker.hitBounds = this.#hitBounds(
        camera, worldX, worldZ, cell, marker.layout, canvasRect, marker.hitBounds
      );
    }
  }

  #hitBounds(camera, worldX, worldZ, cell, layout, canvasRect, reuse) {
    let left = Infinity, right = -Infinity, top = Infinity, bottom = -Infinity;
    const offsetX = layout.width === 1 ? -HIT_OFFSETS[0] : layout.width / 2 - .04;
    const offsetZ = layout.height === 1 ? -HIT_OFFSETS[0] : layout.height / 2 - .04;
    for (const y of HIT_HEIGHTS) {
      for (const dx of [-offsetX, offsetX]) {
        for (const dz of [-offsetZ, offsetZ]) {
          const point = camera.worldToScreen(this._world.set(worldX + dx * cell, y, worldZ + dz * cell), this._screen);
          if (!Number.isFinite(point.x) || !Number.isFinite(point.y)) continue;
          const px = point.x + canvasRect.left, py = point.y + canvasRect.top;
          if (px < left) left = px;
          if (px > right) right = px;
          if (py < top) top = py;
          if (py > bottom) bottom = py;
        }
      }
    }
    if (left === Infinity) return null;
    const bounds = reuse ?? {};
    bounds.left = left; bounds.right = right; bounds.top = top; bounds.bottom = bottom;
    return bounds;
  }

  #cancelFrame() {
    if (this.frame && typeof cancelAnimationFrame === "function") cancelAnimationFrame(this.frame);
    this.frame = 0;
  }
}
