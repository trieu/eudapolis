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
    const { type, x, y } = ctx;
    const { stone, dark, wood, glass, white, red, gold, blue, leaf, accent } = ctx.materials;
    const add = ctx.add;
    const track = ctx.mat("sports-stadium-track", "#a94e37");
    const turf = ctx.mat("sports-stadium-turf", "#3d965a");
    const court = ctx.mat("sports-multi-court", "#3478b9");
    const pool = ctx.mat("sports-pool-water", "#35a9c5", {
      gloss: 88, metalness: .12, emissive: "#0d5264"
    });
    const seats = ctx.mat("sports-stands-seats", "#d9a849");

    add("Sports campus foundation", "box", [0, .045, 0], [.98, .08, .96], dark);
    add("Sports stadium athletics track", "sphere", [0, .12, -.17], [.72, .045, .42], track);
    add("Sports stadium outer lane", "torus", [0, .15, -.17], [.66, .009, .37], white);
    add("Sports stadium inner lane", "torus", [0, .154, -.17], [.57, .009, .3], gold);
    add("Sports stadium football pitch", "box", [-.02, .16, -.17], [.46, .025, .2], turf);
    add("Sports stadium halfway line", "box", [-.02, .177, -.17], [.012, .01, .18], white);
    add("Sports stadium center circle", "torus", [-.02, .18, -.17], [.11, .009, .065], white);
    for (const x of [-.2, .16]) {
      add("Sports stadium penalty box", "box", [x, .178, -.17], [.075, .01, .12], white);
      add("Sports stadium goal", "box", [x, .23, -.17], [.035, .1, .075], white);
    }

    add("Sports stadium grandstand", "box", [-.02, .18, -.43], [.68, .12, .1], stone);
    for (let row = 0; row < 3; row++) {
      add("Sports stadium seating row", "box", [-.02, .25 + row * .055, -.39 - row * .04],
        [.64 - row * .08, .045, .035], seats);
    }
    add("Sports stadium scoreboard", "box", [-.02, .52, -.48], [.25, .16, .04], dark);
    add("Sports stadium scoreboard display", "box", [-.02, .53, -.455], [.19, .09, .015], red);
    for (const x of [-.32, .28]) {
      add("Sports stadium floodlight mast", "cylinder", [x, .43, -.31], [.025, .6, .025], white);
      add("Sports stadium floodlight bank", "box", [x, .74, -.31], [.13, .065, .07], gold);
    }

    add("Sports multi-use court", "box", [-.31, .105, .31], [.27, .035, .2], court);
    add("Sports court boundary", "box", [-.31, .126, .31], [.24, .009, .17], white);
    add("Sports court center line", "box", [-.31, .132, .31], [.012, .008, .16], gold);
    add("Sports basketball hoop", "torus", [-.31, .27, .2], [.07, .02, .07], red);
    add("Sports basketball backboard", "box", [-.31, .31, .2], [.15, .11, .025], white);
    add("Sports tennis court", "box", [0, .105, .31], [.27, .035, .2], turf);
    add("Sports tennis court lines", "box", [0, .128, .31], [.24, .009, .17], white);
    add("Sports tennis net", "box", [0, .18, .31], [.24, .07, .018], dark);
    add("Sports tennis net post", "cylinder", [-.12, .18, .31], [.02, .14, .02], white);
    add("Sports tennis net post", "cylinder", [.12, .18, .31], [.02, .14, .02], white);

    add("Sports swimming pool", "box", [.31, .105, .31], [.27, .035, .2], pool);
    for (const x of [.25, .31, .37]) {
      add("Sports swimming pool lane", "box", [x, .128, .31], [.012, .008, .18], white);
    }
    add("Sports aquatic center", "box", [.31, .3, .02], [.24, .34, .2], stone);
    add("Sports aquatic center roof", "box", [.31, .49, .02], [.28, .055, .24], accent);
    add("Sports aquatic center windows", "box", [.31, .31, .125], [.18, .2, .025], glass);

    add("Sports indoor multi-sport arena", "box", [.4, .32, -.16], [.16, .42, .32], stone);
    add("Sports indoor arena glass", "box", [.4, .34, .005], [.12, .24, .025], glass);
    add("Sports indoor arena roof", "box", [.4, .55, -.16], [.2, .055, .36], accent);
    add("Sports indoor court", "box", [.4, .12, -.16], [.12, .02, .24], court);
    add("Sports indoor court line", "box", [.4, .135, -.16], [.012, .008, .21], white);

    add("Sports locker rooms", "box", [-.4, .25, -.17], [.16, .32, .26], white);
    add("Sports locker room entrance", "box", [-.4, .21, -.02], [.08, .22, .025], blue);
    add("Sports first aid station", "box", [-.4, .2, .08], [.17, .24, .16], white);
    add("Sports first aid cross upright", "box", [-.4, .22, .165], [.04, .13, .02], red);
    add("Sports first aid cross bar", "box", [-.4, .24, .165], [.11, .035, .02], red);
    add("Sports stadium entrance", "box", [0, .13, .46], [.28, .08, .1], wood);
    add("Sports center ticket booth", "box", [-.17, .23, .43], [.12, .22, .1], gold);
    add("Sports center ticket window", "box", [-.17, .25, .485], [.075, .08, .02], glass);
    add("Sports center sign", "box", [0, .3, .46], [.3, .1, .035], gold);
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
    const { add, palette: { dark, stone, leaf, white, gold, red } } = ctx;
    const turf = ctx.mat("stadium-turf", "#3d965a");
    const seats = ctx.mat("stadium-seats", "#d9a849");
    add("Stadium foundation", "box", [0, .045, 0], [.98, .08, .94], dark);
    add("Stadium football pitch", "box", [0, .13, 0], [.58, .035, .44], turf);
    add("Stadium halfway line", "box", [0, .15, 0], [.012, .012, .42], white);
    add("Stadium center circle", "torus", [0, .155, 0], [.12, .01, .1], white);
    for (let row = 0; row < 3; row++) {
      add("Stadium grandstand tier", "box", [0, .19 + row * .07, -.35 - row * .06],
        [.84 - row * .1, .055, .08], stone);
      add("Stadium seating row", "box", [0, .23 + row * .07, -.34 - row * .06],
        [.78 - row * .1, .035, .045], seats);
    }
    add("Stadium scoreboard", "box", [0, .67, -.48], [.3, .18, .04], dark);
    add("Stadium scoreboard display", "box", [0, .68, -.455], [.22, .1, .015], red);
    for (const x of [-.4, .4]) {
      add("Stadium floodlight mast", "cylinder", [x, .47, -.25], [.025, .78, .025], white);
      add("Stadium floodlight bank", "box", [x, .88, -.25], [.17, .08, .08], gold);
    }
    add("Stadium entry gate", "box", [0, .18, .43], [.42, .2, .08], stone);
  }
}