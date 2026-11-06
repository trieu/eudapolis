import { BuildingModel } from "../BuildingModel.js";
/** transport networks building models. */
export class TransportNetworkModel extends BuildingModel {
  static categories = ["transport_networks"];
  static variants = {
    "airport": "airport",
    "port": "port",
    "freight_terminal": "freightTerminal",
    "ferry_terminal": "ferryTerminal"
  };
  build(ctx) {
    const variant = BuildingModel.pick(TransportNetworkModel.variants, ctx.type);
    if (!variant) throw new Error("Unknown transport network building type: " + ctx.type);
    this[variant](ctx);
  }
  airport(ctx) {
    const { type, x, y } = ctx;
    const { stone, dark, roof, wood, glass, white, red, gold, blue, accent } = ctx.materials;
    const add = ctx.add;
    const tarmac = ctx.mat("airport-tarmac", "#53636a");
    const runwayLine = ctx.mat("airport-runway-line", "#f7e9ae", { emissive: "#655e38" });
    const plane = ctx.mat("airport-plane", "#f8fafc", { gloss: 72 });
    add("Airport apron", "box", [0, .045, 0], [.98, .07, .96], tarmac);
    add("Airport terminal", "box", [0, .3, -.22], [.8, .42, .42], white);
    add("Airport glass facade", "box", [0, .32, .005], [.7, .27, .035], glass);
    add("Airport terminal roof", "box", [0, .54, -.22], [.88, .08, .5], accent);
    add("Airport runway", "box", [0, .09, .37], [.98, .025, .18], dark);
    for (const px of [-.32, -.16, 0, .16, .32]) {
      add("Airport runway marker", "box", [px, .108, .37], [.065, .012, .018], runwayLine);
    }
    add("Airport control tower", "box", [.34, .58, -.27], [.16, .95, .17], stone);
    add("Airport control room", "box", [.34, 1.08, -.27], [.25, .17, .25], glass);
    add("Airport tower roof", "box", [.34, 1.18, -.27], [.29, .055, .29], accent);
    add("Airport aircraft fuselage", "cylinder", [-.2, .2, .36], [.14, .12, .5], plane, [90, 0, 0]);
    add("Airport aircraft wings", "box", [-.2, .2, .34], [.62, .035, .16], plane);
    add("Airport aircraft tail", "box", [-.2, .23, .56], [.27, .035, .12], plane);
    add("Airport aircraft fin", "box", [-.2, .27, .56], [.045, .12, .12], blue);
  }

  port(ctx) {
    const { type, x, y } = ctx;
    const { stone, dark, roof, wood, glass, white, red, gold, blue, accent } = ctx.materials;
    const add = ctx.add;
    const riverDirection = ctx.riverDirection();
    const dx = riverDirection?.dx || 0, dz = riverDirection?.dy || 0;
    const alongX = Boolean(dz);
    const quay = ctx.mat("port-quay", "#777d78");
    const containerRed = ctx.mat("port-container-red", "#ce5a42");
    const containerBlue = ctx.mat("port-container-blue", "#3478b9");
    const terminalX = -dx * .24, terminalZ = -dz * .24;
    add("Port quay foundation", "box", [terminalX, .045, terminalZ], [.96, .08, .9], quay);
    add("Port cargo terminal", "box", [terminalX, .3, terminalZ], [.62, .46, .52], stone);
    add("Port cargo terminal roof", "box", [terminalX, .55, terminalZ], [.72, .08, .6], accent);
    const terminalFrontX = terminalX + dx * .28, terminalFrontZ = terminalZ + dz * .28;
    add("Port terminal glazing", "box", [terminalFrontX, .34, terminalFrontZ],
      Math.abs(dx) ? [.025, .22, .45] : [.45, .22, .025], glass);
    add("Port terminal entrance", "box", [terminalFrontX, .23, terminalFrontZ],
      Math.abs(dx) ? [.03, .28, .14] : [.14, .28, .03], wood);
    const quayBand = [dx * .22, .1, dz * .22];
    add("Port loading quay", "box", quayBand,
      Math.abs(dx) ? [.45, .12, .94] : [.94, .12, .45], dark);
    const craneX = -dx * .3, craneZ = -dz * .3;
    for (const side of [-1, 1]) {
      add("Port crane leg", "box", [craneX + (alongX ? 0 : side * .28), .48,
        craneZ + (alongX ? side * .28 : 0)], [.07, .82, .07], accent);
    }
    add("Port crane crossbeam", "box", [craneX, .91, craneZ],
      alongX ? [.09, .08, .72] : [.72, .08, .09], accent);
    add("Port crane boom", "box", [craneX + dx * .12, .79, craneZ + dz * .12],
      alongX ? [.075, .045, .58] : [.58, .045, .075], gold, [0, 0, alongX ? -25 : 25]);
    const hookX = dx * .42, hookZ = dz * .42;
    add("Port crane cable", "cylinder", [hookX, .55, hookZ], [.025, .54, .025], dark);
    add("Port cargo hook", "torus", [hookX, .28, hookZ], [.09, .06, .025], gold);
    for (const [cx, material] of [[-.28, containerRed], [0, containerBlue], [.28, containerRed]]) {
      add("Port container", "box", [cx - dx * .27, .23, -dz * .27],
        [.24, .28, .24], material);
    }
    if (riverDirection) {
      const pierPosition = [dx * .53, .12, dz * .53];
      add("Port cargo pier", "box", pierPosition,
        alongX ? [.26, .1, .68] : [.68, .1, .26], wood);
      for (const side of [-1, 1]) {
        add("Port mooring bollard",
          "cylinder",
          [pierPosition[0] + (alongX ? 0 : side * .13), .22,
            pierPosition[2] + (alongX ? side * .34 : 0)],
          [.055, .16, .055], dark);
      }
      const vesselX = dx * .91, vesselZ = dz * .91;
      const hull = ctx.mat("port-cargo-ship-hull", "#e7edf0", { gloss: 72 });
      add("Port cargo ship hull", "box", [vesselX, .14, vesselZ],
        alongX ? [.32, .15, .76] : [.76, .15, .32], hull);
      add("Port cargo ship deck", "box", [vesselX, .225, vesselZ],
        alongX ? [.27, .035, .6] : [.6, .035, .27], wood);
      add("Port cargo ship bridge", "box",
        [vesselX - (alongX ? 0 : .2), .38, vesselZ - (alongX ? .2 : 0)],
        [.25, .3, .24], white);
      add("Port cargo ship windows", "box",
        [vesselX - (alongX ? 0 : .2), .4, vesselZ - (alongX ? .2 : 0) + (alongX ? 0 : .13)],
        alongX ? [.27, .12, .025] : [.18, .12, .025], blue);
      for (const offset of [-.16, 0, .16]) {
        add("Port ship cargo container", "box",
          [vesselX + (alongX ? offset : 0), .32,
            vesselZ + (alongX ? 0 : offset)],
          alongX ? [.12, .16, .2] : [.2, .16, .12],
          offset === 0 ? containerRed : containerBlue);
      }
    } else {
      add("Port quay warning bollard", "cylinder", [0, .2, .42], [.08, .2, .08], gold);
    }
  }

  freightTerminal(ctx) {
    const { type, x, y } = ctx;
    const { stone, dark, roof, wood, glass, white, red, gold, blue, accent } = ctx.materials;
    const add = ctx.add;
    const rail = ctx.mat("freight-rail", "#46535a", { metalness: .32, gloss: 72 });
    add("Freight terminal foundation", "box", [0, .05, 0], [.98, .08, .94], stone);
    add("Freight terminal shed", "box", [0, .36, -.2], [.72, .56, .42], white);
    add("Freight terminal roof", "box", [0, .66, -.2], [.84, .09, .52], accent);
    add("Freight loading door", "box", [0, .3, .025], [.36, .34, .035], dark);
    add("Freight door frame", "box", [0, .49, .05], [.43, .04, .035], gold);
    for (const tx of [-.3, .3]) {
      add("Freight rail", "box", [tx, .11, .38], [.045, .025, .9], rail);
    }
    for (const tz of [-.28, -.08, .12, .32]) {
      add("Freight sleeper", "box", [0, .09, tz], [.78, .025, .08], wood);
    }
    add("Freight container", "box", [-.25, .2, -.24], [.34, .26, .3], red);
    add("Freight container", "box", [.2, .2, -.24], [.34, .26, .3], blue);
    add("Freight loading gantry", "box", [0, .83, .4], [.86, .07, .08], dark);
    for (const tx of [-.38, .38]) {
      add("Freight gantry support", "box", [tx, .47, .4], [.06, .75, .06], dark);
    }
  }

  ferryTerminal(ctx) {
    const { type, x, y } = ctx;
    const { stone, dark, roof, wood, glass, white, red, gold, blue, accent } = ctx.materials;
    const add = ctx.add;
    const riverDirection = ctx.riverDirection();
    const dx = riverDirection?.dx || 0, dz = riverDirection?.dy || 0;
    const hull = ctx.mat("ferry-hull", "#e7edf0", { gloss: 70 });
    const cabin = ctx.mat("ferry-cabin", "#f8fafc");
    add("Ferry terminal plaza", "box", [0, .045, 0], [.98, .08, .92], stone);
    add("Ferry terminal building", "box", [0, .31, -.22], [.72, .5, .42], cabin);
    add("Ferry terminal glass", "box", [0, .34, .005], [.61, .28, .035], glass);
    add("Ferry terminal roof", "box", [0, .58, -.22], [.82, .09, .52], accent);
    add("Ferry terminal entrance", "box", [0, .2, .025], [.16, .27, .035], blue);
    add("Ferry terminal sign", "box", [0, .7, -.2], [.45, .08, .07], white);
    if (riverDirection) {
      const pierPosition = [dx * .58, .12, dz * .58];
      const pierSize = Math.abs(dx) ? [.86, .09, .2] : [.2, .09, .86];
      add("Ferry gangway", "box", pierPosition, pierSize, wood);
      const dockPosition = [dx * .97, .12, dz * .97];
      add("Ferry dock platform", "box", dockPosition, [.4, .11, .4], wood);
      const sideX = Math.abs(dx) ? 0 : .16;
      const sideZ = Math.abs(dx) ? .16 : 0;
      for (const side of [-1, 1]) {
        add("Ferry mooring bollard", "cylinder",
          [dockPosition[0] + side * sideX, .22, dockPosition[2] + side * sideZ],
          [.065, .16, .065], dark);
      }
      const boatX = dx * 1.28, boatZ = dz * 1.28;
      const alongX = Boolean(dz);
      add("Ferry boat hull", "box", [boatX, .14, boatZ],
        alongX ? [.82, .15, .34] : [.34, .15, .82], hull);
      add("Ferry boat deck", "box", [boatX, .225, boatZ],
        alongX ? [.62, .035, .29] : [.29, .035, .62], wood);
      add("Ferry boat cabin", "box", [boatX, .39, boatZ],
        alongX ? [.34, .3, .27] : [.27, .3, .34], white);
      add("Ferry boat windows", "box", [boatX, .42, boatZ + (alongX ? 0 : .18)],
        alongX ? [.28, .14, .025] : [.19, .14, .025], blue);
      add("Ferry boat roof", "box", [boatX, .56, boatZ],
        alongX ? [.4, .06, .33] : [.33, .06, .4], accent);
      add("Ferry boat bow", "cone", [boatX + (alongX ? .43 : 0), .18,
        boatZ + (alongX ? 0 : .43)], alongX ? [.2, .14, .34] : [.34, .14, .2], hull,
      alongX ? [0, 0, 90] : [90, 0, 0]);
      add("Ferry boat mast", "cylinder", [boatX, .69, boatZ - .05], [.025, .24, .025], dark);
    } else {
      add("Ferry terminal pier", "box", [0, .12, .42], [.2, .08, .7], wood);
    }
  }
}