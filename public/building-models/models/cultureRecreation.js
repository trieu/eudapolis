import { BuildingModel } from "../BuildingModel.js";
/** culture recreation building models. */
export class CultureRecreationModel extends BuildingModel {
  static categories = ["culture_recreation"];
  static variants = {
    "sports_center": "sportsCenter",
    "museum": "museum",
    "theater": "theater",
    "art_gallery": "artGallery",
    "swimming_pool": "swimmingPool",
    "stadium": "stadium"
  };
  build(ctx) {
    const variant = BuildingModel.pick(CultureRecreationModel.variants, ctx.type);
    if (!variant) throw new Error("Unknown culture or recreation building type: " + ctx.type);
    this[variant](ctx);
  }
  sportsCenter(ctx) {
    const { add, palette: { dark, stone, wood, glass, white, gold, blue, leaf } } = ctx;
    const towerFrame = ctx.mat("sports-center-frame", "#334a52", { metalness: .2, gloss: 62 });
    const towerGlass = ctx.mat("sports-center-glass", "#58c5d0", {
      metalness: .12, gloss: 82, emissive: "#16444a"
    });
    const courtSurface = ctx.mat("sports-center-court", "#d96f35");
    const courtPaint = ctx.mat("sports-center-court-lines", "#f7f0d7");
    const palms = ctx.mat("sports-center-palm-leaves", "#319653");

    add("Sports center campus lawn", "box", [0, .035, 0], [.98, .055, .94], leaf);
    add("Sports center building foundation", "box", [-.225, .105, -.075], [.48, .09, .68], dark);
    add("Sports center tower", "box", [-.225, .75, -.075], [.43, 1.18, .62], stone);

    for (let floor = 0; floor < 5; floor++) {
      const y = .32 + floor * .19;
      add("Sports center floor glass facade", "box", [-.225, y, .244], [.385, .145, .025], towerGlass);
      add("Sports center floor band", "box", [-.225, y - .09, .253], [.435, .035, .045], towerFrame);
      for (const x of [-.425, -.225, -.025]) {
        add("Sports center vertical window mullion", "box", [x, y, .263], [.018, .15, .018], towerFrame);
      }
      add("Sports center side glazing", "box", [-.007, y, -.075], [.025, .145, .52], towerGlass);
    }

    add("Sports center ground floor glazing", "box", [-.225, .25, .25], [.37, .22, .025], towerGlass);
    add("Sports center ground floor entrance", "box", [-.225, .2, .268], [.09, .19, .025], dark);
    add("Sports center tower roof", "box", [-.225, 1.39, -.075], [.48, .07, .68], wood);
    add("Sports center roof rim front", "box", [-.225, 1.43, .265], [.48, .055, .035], ctx.mat("sports-center-roof-rim", "#c84a1b"));
    add("Sports center roof rim back", "box", [-.225, 1.43, -.415], [.48, .055, .035], ctx.mat("sports-center-roof-rim", "#c84a1b"));
    for (const x of [-.45, .0]) {
      add("Sports center roof rim side", "box", [x, 1.43, -.075], [.035, .055, .68], ctx.mat("sports-center-roof-rim", "#c84a1b"));
      add("Sports center rooftop ventilation unit", "box", [x + .08, 1.47, -.16], [.12, .07, .1], towerFrame);
      add("Sports center rooftop fan", "cylinder", [x + .08, 1.51, -.16], [.06, .015, .06], stone);
      for (const angle of [0, 60, 120]) {
        const radians = angle * Math.PI / 180;
        add("Sports center rooftop fan blade", "box",
          [x + .08 + Math.cos(radians) * .022, 1.521, -.16 + Math.sin(radians) * .022],
          [.045, .006, .008], white, [0, angle, 0]);
      }
    }

    add("Sports center entrance canopy", "box", [-.01, .39, .31], [.28, .035, .22], gold);
    add("Sports center canopy post", "box", [-.11, .22, .38], [.025, .3, .025], towerFrame);
    add("Sports center canopy post", "box", [.09, .22, .38], [.025, .3, .025], towerFrame);
    add("Sports center canopy support", "box", [-.01, .35, .29], [.25, .025, .025], white);

    add("Sports center basketball court base", "box", [.225, .075, .16], [.46, .035, .43], stone);
    add("Sports center basketball court", "box", [.225, .097, .16], [.405, .012, .37], courtSurface);
    for (const z of [-.025, .345]) {
      add("Sports center basketball baseline", "box", [.225, .106, z], [.405, .006, .006], courtPaint);
    }
    for (const x of [.025, .425]) {
      add("Sports center basketball sideline", "box", [x, .106, .16], [.006, .006, .37], courtPaint);
    }
    add("Sports center basketball center line", "box", [.225, .107, .16], [.006, .006, .36], courtPaint);
    add("Sports center basketball center circle", "torus", [.225, .109, .16], [.07, .006, .006], courtPaint);
    for (const x of [.06, .39]) {
      add("Sports center basketball key", "box", [x, .108, .16], [.09, .006, .17], courtPaint);
      add("Sports center basketball arc", "torus", [x, .109, .16], [.12, .006, .12], courtPaint);
      add("Sports center basketball hoop pole", "cylinder", [x, .2, .16], [.018, .2, .018], towerFrame);
      add("Sports center basketball backboard", "box", [x, .315, .16], [.12, .09, .018], white);
      add("Sports center basketball backboard target", "box", [x, .315, .171], [.045, .025, .008], blue);
      add("Sports center basketball rim", "torus", [x, .27, .16], [.045, .008, .008], gold);
    }

    for (const [x, z] of [[.08, -.4], [.24, -.4], [.4, -.4]]) {
      add("Sports center palm trunk", "cylinder", [x, .23, z], [.04, .44, .04], wood,
        [0, 0, x > .4 ? -5 : 0]);
      add("Sports center palm crown", "sphere", [x, .47, z], [.1, .07, .1], palms);
      for (const angle of [-150, -105, -60, -15, 30, 75, 120]) {
        const radians = angle * Math.PI / 180;
        add("Sports center palm frond", "box",
          [x + Math.cos(radians) * .075, .49, z + Math.sin(radians) * .075],
          [.17, .014, .03], palms, [0, angle, Math.cos(radians) * 22]);
      }
      add("Sports center palm planter", "cylinder", [x, .078, z], [.095, .045, .095], stone);
    }

    add("Sports center campus sidewalk", "box", [.2, .065, -.4], [.5, .035, .1], white);
    add("Sports center court entrance", "box", [.02, .13, .16], [.045, .07, .08], wood);
  }

  museum(ctx) {
    const { type, x, y } = ctx;
    const { stone, dark, wood, glass, white, red, gold, blue, leaf, accent } = ctx.materials;
    const add = ctx.add;
    add("Museum steps", "box", [0, .1, .37], [.88, .08, .32], stone);
    add("Museum foundation", "box", [0, .17, -.08], [.94, .12, .72], dark);
    add("Museum gallery", "box", [0, .42, -.14], [.78, .48, .55], stone);
    add("Museum roof", "box", [0, .68, -.14], [.88, .09, .65], white);
    for (const x of [-.33, -.11, .11, .33]) {
      add("Museum front column", "cylinder", [x, .4, .25], [.065, .52, .065], white);
      add("Museum column capital", "box", [x, .67, .25], [.12, .06, .12], gold);
    }
    add("Museum pediment", "cone", [0, .79, .29], [.9, .24, .2], white, [90, 0, 0]);
    add("Museum sculpture plinth", "box", [0, .22, .4], [.18, .22, .18], dark);
    add("Museum sculpture", "sphere", [0, .47, .4], [.2, .3, .16], gold);
    add("Museum entrance", "box", [0, .34, .27], [.16, .3, .04], wood);
  }

  theater(ctx) {
    const { type, x, y } = ctx;
    const { stone, dark, wood, glass, white, red, gold, blue, leaf, accent } = ctx.materials;
    const add = ctx.add;
    add("Theater foundation", "box", [0, .08, 0], [.98, .16, .92], dark);
    add("Theater facade", "box", [0, .38, -.04], [.78, .56, .68], red);
    add("Theater roof", "box", [0, .68, -.04], [.9, .1, .78], dark);
    add("Theater marquee", "box", [0, .72, .39], [.78, .17, .08], gold);
    for (const x of [-.33, -.17, .17, .33]) {
      add("Theater entrance column", "cylinder", [x, .36, .39], [.055, .5, .055], white);
    }
    add("Theater entry", "box", [0, .29, .39], [.26, .38, .045], dark);
    add("Theater stage curtains", "box", [0, .44, .42], [.2, .23, .025], red);
    add("Theater ticket window", "box", [.34, .34, .4], [.13, .18, .035], glass);
  }

  artGallery(ctx) {
    const { type, x, y } = ctx;
    const { stone, dark, wood, glass, white, red, gold, blue, leaf, accent } = ctx.materials;
    const add = ctx.add;
    add("Art gallery foundation", "box", [0, .06, 0], [.98, .12, .92], dark);
    add("Art gallery pavilion", "box", [0, .32, -.08], [.78, .48, .66], white);
    add("Art gallery glass front", "box", [0, .34, .26], [.65, .3, .035], glass);
    add("Art gallery roof", "box", [0, .59, -.08], [.92, .08, .78], white);
    add("Art gallery skylight", "box", [0, .65, -.08], [.44, .025, .3], blue);
    add("Art gallery entrance", "box", [0, .22, .29], [.16, .28, .04], wood);
    for (const x of [-.31, .31]) {
      add("Art gallery sculpture plinth", "box", [x, .18, .4], [.16, .18, .16], stone);
      add("Art gallery sculpture", "sphere", [x, .39, .4], [.18, .24, .14], accent);
    }
    add("Art gallery wall art", "box", [0, .43, .29], [.19, .16, .025], gold);
  }

  swimmingPool(ctx) {
    const { type, x, y } = ctx;
    const { stone, dark, wood, glass, white, red, gold, blue, leaf, accent } = ctx.materials;
    const add = ctx.add;
    const water = ctx.mat("swimming-pool-water", "#35a9c5", {
      gloss: 88, metalness: .12, emissive: "#0d5264"
    });
    add("Swimming pool deck", "box", [0, .08, 0], [.98, .12, .96], stone);
    add("Swimming pool basin", "box", [0, .13, 0], [.76, .04, .72], blue);
    add("Swimming pool water", "box", [0, .16, 0], [.69, .025, .64], water);
    for (const x of [-.22, 0, .22]) {
      add("Swimming pool lane divider", "box", [x, .18, 0], [.012, .012, .59], white);
    }
    add("Swimming pool end marker", "box", [0, .18, -.29], [.68, .012, .018], gold);
    add("Swimming pool diving board", "box", [-.34, .4, -.34], [.24, .035, .1], white);
    add("Swimming pool diving stand", "box", [-.43, .27, -.34], [.055, .26, .055], blue);
    add("Swimming pool ladder rail", "cylinder", [.39, .27, .18], [.035, .35, .035], dark);
    add("Swimming pool changing pavilion", "box", [.29, .28, -.36], [.28, .4, .25], accent);
    add("Swimming pool pavilion roof", "box", [.29, .5, -.36], [.34, .06, .3], white);
  }

  stadium(ctx) {
    const { add, palette: { dark, stone, wood, glass, leaf, white, gold, red } } = ctx;
    const concrete = ctx.mat("stadium-concrete", "#cfcac0");
    const shadow = ctx.mat("stadium-arch-shadow", "#34454c");
    const track = ctx.mat("stadium-running-track", "#a94e37");
    const turf = ctx.mat("stadium-turf", "#348b45");
    const turfLight = ctx.mat("stadium-turf-light", "#49a454");
    const seats = ctx.mat("stadium-seats", "#d9aa62");
    const seatGold = ctx.mat("stadium-seat-gold", "#f0c77e");
    const floodlight = ctx.mat("stadium-floodlight", "#fff3c4", { emissive: "#aa873c" });

    const sections = 24;
    const angleAt = index => index * Math.PI * 2 / sections;
    const rotationAt = angle => 90 - angle * 180 / Math.PI;
    const ellipsePosition = (rx, rz, angle, y) => [rx * Math.cos(angle), y, rz * Math.sin(angle)];
    const ellipseBox = (name, rx, rz, angle, y, length, height, depth, material) =>
      add(name, "box", ellipsePosition(rx, rz, angle, y), [length, height, depth], material,
        [0, rotationAt(angle), 0]);

    add("Stadium plaza foundation", "box", [0, .045, 0], [.98, .09, .94], dark);
    add("Stadium outer plinth", "cylinder", [0, .05, 0], [.96, .025, .91], concrete);

    for (let section = 0; section < sections; section++) {
      const angle = angleAt(section);
      const facadeLength = .112;
      const wallY = .235;
      const facadeOuterX = .438, facadeOuterZ = .354;
      const faceX = facadeOuterX + Math.cos(angle) * .014;
      const faceZ = facadeOuterZ + Math.sin(angle) * .014;

      ellipseBox("Stadium lower facade segment", .42, .337, angle, .205,
        facadeLength, .2, .085, stone);
      ellipseBox("Stadium arcade shadow", faceX, faceZ, angle, wallY,
        facadeLength * .42, .135, .018, shadow);
      for (const side of [-1, 1]) {
        const pillarAngle = angle + side * .019;
        ellipseBox("Stadium arcade pier", facadeOuterX, facadeOuterZ, pillarAngle,
          wallY, .018, .22, .075, concrete);
        ellipseBox("Stadium arcade capital", facadeOuterX, facadeOuterZ, pillarAngle,
          .35, .033, .035, .09, white);
      }
      ellipseBox("Stadium arcade arch", faceX, faceZ, angle, .316,
        facadeLength * .47, .038, .025, concrete);
      ellipseBox("Stadium facade sill", facadeOuterX, facadeOuterZ, angle, .12,
        facadeLength * .9, .035, .1, white);
      ellipseBox("Stadium facade upper band", facadeOuterX, facadeOuterZ, angle, .374,
        facadeLength * .93, .045, .12, white);
      ellipseBox("Stadium facade cornice", facadeOuterX, facadeOuterZ, angle, .407,
        facadeLength * .97, .024, .14, concrete);
    }

    for (let section = 0; section < sections; section++) {
      const angle = angleAt(section);
      const arcLength = .102;
      const outerRadiusX = .405, outerRadiusZ = .322;
      const innerRadiusX = .345, innerRadiusZ = .272;
      for (let row = 0; row < 3; row++) {
        const amount = row / 2;
        const rx = outerRadiusX - (outerRadiusX - innerRadiusX) * amount;
        const rz = outerRadiusZ - (outerRadiusZ - innerRadiusZ) * amount;
        const y = .21 + row * .045;
        ellipseBox("Stadium grandstand tread", rx, rz, angle, y,
          arcLength, .025, .075, row % 2 ? stone : concrete);
        ellipseBox("Stadium seating row", rx - Math.cos(angle) * .012,
          rz - Math.sin(angle) * .012, angle, y + .022,
          arcLength * .78, .025, .04, row % 2 ? seats : seatGold);
      }
    }

    for (let section = 0; section < sections; section++) {
      const angle = angleAt(section);
      ellipseBox("Stadium running track", .324, .249, angle, .32, .09, .014, .068, track);
      ellipseBox("Stadium track lane marking", .299, .228, angle, .33, .075, .006, .006, white);
    }

    add("Stadium football pitch", "box", [0, .34, 0], [.48, .018, .31], turf);
    for (let stripe = 0; stripe < 6; stripe++) {
      const x = -.2 + stripe * .08;
      add("Stadium pitch mowing stripe", "box", [x, .351, 0], [.04, .003, .294],
        stripe % 2 ? turf : turfLight);
    }
    for (const z of [-.143, .143]) {
      add("Stadium pitch boundary", "box", [0, .355, z], [.455, .006, .006], white);
    }
    for (const x of [-.227, .227]) {
      add("Stadium pitch boundary", "box", [x, .355, 0], [.006, .006, .286], white);
    }
    add("Stadium pitch halfway line", "box", [0, .36, 0], [.006, .006, .28], white);
    add("Stadium pitch center circle", "torus", [0, .363, 0], [.075, .006, .006], white);
    add("Stadium center spot", "sphere", [0, .365, 0], [.012, .008, .012], white);
    for (const side of [-1, 1]) {
      const goalX = side * .215;
      add("Stadium penalty box line", "box", [goalX, .36, 0], [.006, .006, .14], white);
      add("Stadium penalty box end line", "box", [side * .17, .36, 0], [.09, .006, .006], white);
      add("Stadium goal post", "cylinder", [side * .215, .395, -.045], [.012, .09, .012], white);
      add("Stadium goal post", "cylinder", [side * .215, .395, .045], [.012, .09, .012], white);
      add("Stadium goal crossbar", "box", [side * .215, .44, 0], [.012, .012, .102], white);
      add("Stadium goal net", "box", [side * .197, .395, 0], [.025, .075, .09], glass);
      add("Stadium goal support", "box", [side * .178, .36, 0], [.012, .055, .09], white);
    }

    for (const [x, z] of [[-.4, -.29], [.4, -.29], [-.4, .29], [.4, .29]]) {
      add("Stadium floodlight mast", "cylinder", [x, .55, z], [.018, .62, .018], dark);
      add("Stadium floodlight arm", "box", [x, .87, z], [.07, .018, .025], dark);
      add("Stadium floodlight bank", "box", [x, .88, z + .015], [.09, .065, .035], dark);
      for (const dx of [-.025, 0, .025]) {
        for (const dy of [-.015, .015]) {
          add("Stadium floodlight", "sphere", [x + dx, .88 + dy, z + .036],
            [.012, .012, .008], floodlight);
        }
      }
    }

    add("Stadium main entrance", "box", [0, .17, .445], [.2, .12, .08], wood);
    add("Stadium entrance canopy", "box", [0, .26, .445], [.32, .025, .12], white);
    add("Stadium scoreboard", "box", [0, .47, -.38], [.16, .085, .035], dark);
    add("Stadium scoreboard display", "box", [0, .47, -.359], [.11, .05, .012], red);
  }
}