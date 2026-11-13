import { BuildingModel } from "../BuildingModel.js";
/** transport networks building models. */
export class TransportNetworkModel extends BuildingModel {
  static categories = ["transport_networks"];
  static variants = {
    "airport": "airport",
    "port": "port",
    "freight_terminal": "freightTerminal",
    "ferry_terminal": "ferryTerminal",
    "parking_garage": "parkingGarage"
  };
  build(ctx) {
    const variant = BuildingModel.pick(TransportNetworkModel.variants, ctx.type);
    if (!variant) throw new Error("Unknown transport network building type: " + ctx.type);
    this[variant](ctx);
  }

  parkingGarage(ctx) {
    const { add, palette: { dark, stone, blue, white, gold, glass } } = ctx;
    const concrete = ctx.mat("parking-garage-concrete", "#c5c6bf");
    const deck = ctx.mat("parking-garage-deck", "#a9aba4");
    const asphalt = ctx.mat("parking-garage-asphalt", "#555e63");
    const safety = ctx.mat("parking-garage-safety", "#e7b94f");
    const cars = [
      ctx.mat("parking-garage-car-blue", "#3478b9", { gloss: 65 }),
      ctx.mat("parking-garage-car-red", "#bd5142", { gloss: 65 }),
      ctx.mat("parking-garage-car-gold", "#d9a83f", { gloss: 65 }),
      ctx.mat("parking-garage-car-white", "#e4e6df", { gloss: 65 })
    ];
    const levels = [.18, .48, .78];

    add("Parking garage foundation", "box", [0, .055, 0], [.98, .11, .94], dark);
    add("Parking garage entry apron", "box", [0, .1, .4], [.82, .025, .16], asphalt);

    for (const x of [-.42, .42]) {
      for (const z of [-.36, .36]) {
        add("Parking garage column", "box", [x, .54, z], [.06, 1.04, .06], concrete);
      }
    }

    for (const [levelIndex, deckY] of levels.entries()) {
      add("Parking garage deck", "box", [0, deckY, -.015], [.9, .055, .82], deck);
      add("Parking garage driving lane", "box", [0, deckY + .03, -.015], [.3, .008, .68], asphalt);

      for (const x of [-.39, -.08, .08, .39]) {
        add("Parking garage parking stall line", "box", [x, deckY + .035, .08],
          [.012, .009, .42], white);
      }
      for (const x of [-.34, .34]) {
        add("Parking garage wheel stop", "box", [x, deckY + .045, .37],
          [.22, .025, .025], safety);
      }
      add("Parking garage front guardrail", "box", [0, deckY + .13, .395],
        [.78, .025, .025], concrete);
      for (const x of [-.36, -.12, .12, .36]) {
        add("Parking garage guardrail post", "box", [x, deckY + .085, .395],
          [.022, .09, .022], concrete);
      }
      for (const x of [-.42, .42]) {
        add("Parking garage side guardrail", "box", [x, deckY + .13, 0],
          [.025, .025, .68], concrete);
      }

      for (const [slot, carX] of [-.23, .23].entries()) {
        this.addGarageCar(ctx, carX, .14, deckY + .035,
          cars[(levelIndex * 2 + slot) % cars.length], levelIndex, slot);
      }
    }

    add("Parking garage roof deck", "box", [0, 1.08, -.015], [.92, .055, .84], concrete);
    add("Parking garage rooftop stall line", "box", [0, 1.11, -.015], [.012, .009, .62], white);
    add("Parking garage rooftop parking bay", "box", [.24, 1.11, -.015], [.012, .009, .62], white);
    for (const x of [-.42, .42]) {
      add("Parking garage roof guardrail post", "box", [x, 1.15, .33], [.035, .14, .035], concrete);
    }
    add("Parking garage roof fascia", "box", [0, 1.16, .4], [.78, .1, .05], blue);

    this.addGarageRamp(ctx, -.2, .34, -.29, 31, asphalt, safety);
    this.addGarageRamp(ctx, .2, .64, -.29, -31, asphalt, safety);

    add("Parking garage booth canopy", "box", [-.34, .37, .3], [.24, .04, .2], blue);
    add("Parking garage entrance sign", "box", [.27, 1.23, .435], [.25, .26, .035], blue);
    add("Parking garage P sign stem", "box", [.215, 1.23, .458], [.025, .16, .012], white);
    add("Parking garage P sign top", "box", [.26, 1.30, .458], [.09, .025, .012], white);
    add("Parking garage P sign middle", "box", [.26, 1.23, .458], [.085, .025, .012], white);
    add("Parking garage P sign bowl", "box", [.30, 1.265, .458], [.025, .065, .012], white);
    add("Parking garage entry booth", "box", [-.37, .22, .29], [.15, .24, .16], stone);
    add("Parking garage booth window", "box", [-.37, .26, .375], [.1, .1, .02], glass);
    add("Parking garage ticket post", "cylinder", [-.17, .17, .38], [.045, .22, .045], dark);
    add("Parking garage ticket display", "box", [-.17, .28, .38], [.08, .08, .06], gold);
    add("Parking garage entry barrier", "box", [0, .34, .38], [.34, .025, .025], white, [0, 0, -4]);
    for (const x of [-.38, .38]) {
      add("Parking garage roof light", "box", [x, 1.12, -.3], [.07, .025, .045], gold);
    }
  }

  addGarageRamp(ctx, x, y, z, angle, surface, marking) {
    const { add } = ctx;
    add("Parking garage ramp", "box", [x, y, z], [.48, .035, .15], surface, [0, 0, angle]);
    for (const side of [-1, 1]) {
      add("Parking garage ramp curb", "box", [x, y, z + side * .085],
        [.48, .055, .018], marking, [0, 0, angle]);
    }
  }

  addGarageCar(ctx, x, z, floorY, material, level, slot) {
    const { add, palette: { dark, glass, white, gold } } = ctx;
    const name = `Parking garage car ${level + 1}-${slot + 1}`;
    add(`${name} chassis`, "box", [x, floorY + .045, z], [.25, .035, .38], dark);
    add(`${name} body`, "box", [x, floorY + .09, z], [.27, .075, .4], material);
    add(`${name} hood`, "box", [x, floorY + .115, z + .125], [.24, .025, .12], material);
    add(`${name} cabin`, "box", [x, floorY + .15, z - .015], [.21, .075, .2], material);
    add(`${name} windshield`, "box", [x, floorY + .16, z + .075], [.185, .05, .016], glass);
    add(`${name} rear window`, "box", [x, floorY + .16, z - .11], [.185, .05, .016], glass);
    for (const side of [-1, 1]) {
      add(`${name} side window`, "box", [x + side * .137, floorY + .15, z - .015],
        [.012, .05, .15], glass);
    }
    for (const wheelZ of [z - .1, z + .1]) {
      for (const side of [-1, 1]) {
        add(`${name} wheel`, "cylinder", [x + side * .135, floorY + .045, wheelZ],
          [.055, .055, .055], dark, [0, 0, 90]);
      }
    }
    for (const lightX of [x - .06, x + .06]) {
      add(`${name} headlight`, "box", [lightX, floorY + .105, z + .185],
        [.03, .025, .012], gold);
    }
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
    const riverDirection = ctx.riverDirection();
    const direction = riverDirection ?? { dx: 1, dy: 0 };
    const dx = direction.dx, dz = direction.dy;
    let tangentX = -dz, tangentZ = dx;
    const { view, x, y } = ctx;
    const fitsAlongShore = sign => {
      const landX = x + tangentX * sign, landY = y + tangentZ * sign;
      const riverX = landX + dx, riverY = landY + dz;
      return landX >= 0 && landX < view.W && landY >= 0 && landY < view.H &&
        riverX >= 0 && riverX < view.W && riverY >= 0 && riverY < view.H &&
        view.RX[landY] !== landX && view.RX[riverY] === riverX;
    };
    const length = riverDirection && (fitsAlongShore(1) || fitsAlongShore(-1)) ? 2 : 1;
    if (length === 2 && !fitsAlongShore(1)) {
      tangentX = -tangentX;
      tangentZ = -tangentZ;
    }

    const alongX = tangentX !== 0;
    const cell = view.CELL;
    const alongScale = length / 2;
    const alongCenter = length === 2 ? .5 : 0;
    const point = (across, along, height) => [
      (dx * across + tangentX * (alongCenter + along * alongScale)) * cell,
      height,
      (dz * across + tangentZ * (alongCenter + along * alongScale)) * cell
    ];
    const size = (along, height, across) => alongX
      ? [along * alongScale * cell, height, across * cell]
      : [across * cell, height, along * alongScale * cell];
    const add = (name, shape, across, along, height, dimensions, material, rotation) =>
      ctx.add(name, shape, point(across, along, height), size(...dimensions), material, rotation);
    const quay = ctx.mat("port-quay", "#8e9390");
    const edge = ctx.mat("port-quay-edge", "#5a6261");
    const crane = ctx.mat("port-gantry-white", "#f1f3ed");
    const hull = ctx.mat("port-cargo-ship-hull", "#263642");
    const red = ctx.mat("port-container-red", "#c84c38");
    const blue = ctx.mat("port-container-blue", "#3478b9");
    const yellow = ctx.mat("port-container-gold", "#e7b94f");
    const pale = ctx.palette.white;

    const container = (name, across, along, bottom, material) => {
      add(`${name} body`, "box", across, along, bottom + .075, [.28, .15, .18], material);
      for (const offset of [-.09, -.03, .03, .09]) {
        add(`${name} rib`, "box", across + .092, along + offset, bottom + .075,
          [.009, .13, .006], edge);
      }
    };
    const brace = (across, start, end, lower, upper) => {
      const a = point(across, start, lower), b = point(across, end, upper);
      const vx = b[0] - a[0], vy = b[1] - a[1], vz = b[2] - a[2];
      const span = Math.hypot(vx, vy, vz);
      const rotation = [
        Math.atan2(vz, vy) * 180 / Math.PI,
        0,
        -Math.atan2(vx, vy) * 180 / Math.PI
      ];
      ctx.add("Port crane diagonal brace", "box",
        [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2],
        [.018, span, .018], crane, rotation);
    };

    add("Port container yard foundation", "box", 0, 0, .045, [1.92, .08, .96], quay);
    add("Port quay edge", "box", .44, 0, .11, [1.92, .14, .08], edge);
    add("Port cargo terminal", "box", -.27, -.72, .22, [.32, .28, .32], ctx.palette.stone);
    add("Port cargo terminal roof", "box", -.27, -.72, .38, [.36, .05, .36], edge);
    add("Port terminal glazing", "box", -.1, -.72, .25, [.23, .12, .015], ctx.palette.glass);

    const colors = [red, blue, yellow, red, blue];
    for (let i = 0; i < colors.length; i++) {
      const along = -.38 + i * .31;
      container("Port shore container", -.28, along, .09, colors[i]);
      container("Port shore container", -.07, along, .09, colors[(i + 2) % colors.length]);
      if (i % 2 === 0) container("Port stacked shore container", -.28, along, .24, colors[(i + 1) % colors.length]);
    }

    const cranePositions = length === 2 ? [-.5, .5] : [0];
    for (const along of cranePositions) {
      for (const across of [.19, .43]) {
        for (const offset of [-.17, .17]) {
          add("Port crane leg", "box", across, along + offset, .61, [.028, 1.04, .028], crane);
        }
        brace(across, along - .17, along + .17, .12, 1.08);
        brace(across, along + .17, along - .17, .12, 1.08);
      }
      for (const offset of [-.17, .17]) {
        add("Port crane crossbeam", "box", .5, along + offset, 1.16, [.03, .035, 1.05], crane);
        add("Port crane top rail", "box", .5, along + offset, 1.26, [.025, .025, .95], crane);
      }
      for (const across of [.19, .43, .8]) {
        add("Port crane cross tie", "box", across, along, 1.16, [.36, .025, .025], crane);
      }
      add("Port crane trolley", "box", .75, along, 1.11, [.12, .06, .12], yellow);
      add("Port crane cable", "cylinder", .75, along, .94, [.012, .32, .012], ctx.palette.dark);
      add("Port cargo hook", "box", .75, along, .76, [.12, .035, .1], yellow);
    }

    if (!riverDirection) return;
    add("Port cargo pier", "box", .48, 0, .09, [1.92, .08, .16], quay);
    for (const along of [-.75, 0, .75]) {
      add("Port mooring bollard", "cylinder", .4, along, .16, [.055, .12, .055], ctx.palette.dark);
    }

    add("Port cargo ship hull", "box", 1, -.04, .14, [1.48, .22, .68], hull);
    add("Port cargo ship bow", "sphere", 1, .69, .14, [.42, .22, .68], hull);
    add("Port cargo ship stern", "sphere", 1, -.77, .14, [.22, .22, .68], hull);
    add("Port cargo ship waterline", "box", 1, -.04, .105, [1.42, .045, .69], red);
    add("Port cargo ship deck", "box", 1, -.04, .26, [1.43, .025, .58], edge);
    for (const across of [.69, 1.31]) {
      add("Port cargo ship railing", "box", across, -.04, .31, [1.34, .025, .02], pale);
    }
    add("Port cargo ship bridge", "box", 1, -.6, .43, [.26, .32, .4], pale);
    add("Port cargo ship bridge upper deck", "box", 1, -.6, .62, [.2, .1, .36], pale);
    add("Port cargo ship bridge roof", "box", 1, -.6, .69, [.24, .035, .4], edge);
    for (const across of [.8, 1.2]) {
      add("Port cargo ship windows", "box", across, -.6, .48, [.2, .08, .012], ctx.palette.glass);
    }
    add("Port cargo ship funnel", "box", 1, -.66, .76, [.08, .12, .09], red);
    add("Port cargo ship mast", "cylinder", 1, -.55, .81, [.018, .22, .018], ctx.palette.dark);
    for (let i = 0; i < 4; i++) {
      const along = -.3 + i * .3;
      for (const across of [.9, 1.1]) {
        container("Port ship cargo container", across, along, .275, colors[(i + (across > 1 ? 1 : 0)) % colors.length]);
      }
      if (i === 1 || i === 2) {
        container("Port stacked ship cargo container", .9, along, .425, colors[(i + 2) % colors.length]);
      }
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