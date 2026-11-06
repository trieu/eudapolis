import { BuildingModel } from "../BuildingModel.js";
/** education building models. */
export class EducationModel extends BuildingModel {
  static types = ["school"];
  static categories = ["education"];
  static variants = {
    "school": "school",
    "childcare": "childcare",
    "university": "university",
    "library": "library",
    "vocational_school": "vocationalSchool",
    "adult_learning_center": "adultLearningCenter"
  };
  build(ctx) {
    const variant = BuildingModel.pick(EducationModel.variants, ctx.type);
    if (!variant) throw new Error("Unknown education building type: " + ctx.type);
    this[variant](ctx);
  }
  school(ctx) {
    const { type, x, y } = ctx;
    const { stone, dark, wood, glass, white, red, gold, blue, leaf, accent } = ctx.materials;
    const add = ctx.add;
    add("School campus foundation", "box", [0, .055, 0], [.98, .11, .94], dark);
    add("School main building", "box", [0, .39, -.13], [.68, .58, .48], gold);
    add("School main roof", "box", [0, .7, -.13], [.76, .08, .56], blue);
    add("School classroom wing", "box", [-.28, .31, -.34], [.34, .42, .3], stone);
    add("School classroom wing roof", "box", [-.28, .54, -.34], [.4, .06, .36], red);
    add("School entrance canopy", "box", [0, .52, .16], [.42, .07, .19], red);
    add("School entrance steps", "box", [0, .12, .38], [.38, .08, .18], white);
    add("School double entrance", "box", [0, .27, .12], [.2, .34, .035], wood);
    for (const x of [-.24, 0, .24]) {
      add("School classroom window", "box", [x, .47, .12], [.12, .16, .035], glass);
    }
    add("School playground", "box", [.31, .09, -.28], [.25, .035, .42], leaf);
    add("School flag pole", "cylinder", [.39, .82, -.22], [.035, .74, .035], dark);
    add("School flag", "box", [.48, 1.12, -.22], [.18, .12, .025], red);
    add("School bell", "sphere", [0, .82, -.13], [.12, .1, .12], gold);
  }

  childcare(ctx) {
    const { type, x, y } = ctx;
    const { stone, dark, wood, glass, white, red, gold, blue, leaf, accent } = ctx.materials;
    const add = ctx.add;
    add("Childcare campus foundation", "box", [0, .05, 0], [.96, .1, .92], dark);
    add("Childcare center", "box", [0, .3, -.2], [.68, .44, .48], white);
    add("Childcare center roof", "box", [0, .54, -.2], [.78, .08, .58], accent);
    add("Childcare entrance canopy", "box", [0, .46, .1], [.38, .06, .18], gold);
    add("Childcare entrance", "box", [0, .23, .05], [.17, .29, .035], wood);
    for (const x of [-.23, .23]) {
      add("Childcare colorful window", "box", [x, .34, .05], [.13, .15, .035], glass);
      add("Childcare window divider", "box", [x, .34, .075], [.022, .15, .018], white);
    }
    add("Childcare play yard", "box", [0, .08, .38], [.82, .035, .25], leaf);
    for (const x of [-.38, .38]) {
      add("Childcare yard fence post", "box", [x, .2, .4], [.04, .26, .04], wood);
    }
    add("Childcare playhouse", "box", [-.2, .2, .37], [.2, .22, .18], red);
    add("Childcare playhouse roof", "cone", [-.2, .34, .37], [.3, .16, .25], gold);
    add("Childcare slide", "box", [.23, .18, .4], [.1, .22, .24], blue, [25, 0, 0]);
  }

  university(ctx) {
    const { type, x, y } = ctx;
    const { stone, dark, wood, glass, white, red, gold, blue, leaf, accent } = ctx.materials;
    const add = ctx.add;
    add("University campus foundation", "box", [0, .055, 0], [.98, .11, .94], dark);
    add("University academic hall", "box", [0, .38, -.12], [.78, .55, .54], stone);
    add("University hall roof", "box", [0, .68, -.12], [.88, .08, .64], accent);
    add("University central pediment", "cone", [0, .82, .18], [.72, .24, .16], white, [90, 0, 0]);
    for (const x of [-.3, -.1, .1, .3]) {
      add("University entrance column", "cylinder", [x, .39, .24], [.045, .48, .045], white);
    }
    add("University entrance", "box", [0, .25, .26], [.16, .32, .035], wood);
    for (const x of [-.3, -.1, .1, .3]) {
      add("University classroom window", "box", [x, .48, .158], [.09, .16, .025], glass);
    }
    add("University bell tower", "box", [.3, .87, -.28], [.19, .9, .19], stone);
    add("University tower clock", "cylinder", [.3, 1.19, -.175], [.13, .13, .035], gold, [90, 0, 0]);
    add("University tower roof", "cone", [.3, 1.4, -.28], [.28, .25, .28], red);
    add("University campus lawn", "box", [-.28, .09, .38], [.34, .035, .16], leaf);
  }

  library(ctx) {
    const { type, x, y } = ctx;
    const { stone, dark, wood, glass, white, red, gold, blue, leaf, accent } = ctx.materials;
    const add = ctx.add;
    add("Library foundation", "box", [0, .055, 0], [.98, .11, .94], dark);
    add("Library reading hall", "box", [0, .37, -.08], [.78, .54, .62], stone);
    add("Library roof", "box", [0, .66, -.08], [.88, .08, .72], blue);
    add("Library glass reading facade", "box", [0, .39, .25], [.64, .34, .035], glass);
    add("Library entrance", "box", [0, .24, .29], [.17, .3, .035], wood);
    for (const x of [-.25, -.1, .1, .25]) {
      add("Library interior bookshelf", "box", [x, .37, .22], [.035, .25, .025], accent);
      for (let shelf = 0; shelf < 3; shelf++) {
        add("Library book row", "box", [x, .29 + shelf * .07, .24],
          [.055, .025, .02], shelf % 2 ? red : gold);
      }
    }
    add("Library reading-room roof skylight", "box", [0, .715, -.08], [.48, .025, .32], glass);
    add("Library steps", "box", [0, .11, .43], [.42, .06, .16], white);
    add("Library book sign", "box", [0, .76, .3], [.24, .14, .035], gold);
  }

  vocationalSchool(ctx) {
    const { type, x, y } = ctx;
    const { stone, dark, wood, glass, white, red, gold, blue, leaf, accent } = ctx.materials;
    const add = ctx.add;
    add("Vocational school foundation", "box", [0, .05, 0], [.98, .1, .94], dark);
    add("Vocational workshop", "box", [0, .32, -.1], [.76, .48, .62], stone);
    add("Vocational workshop roof", "box", [0, .59, -.1], [.86, .08, .72], accent);
    add("Vocational workshop garage", "box", [0, .26, .23], [.4, .34, .035], dark);
    add("Vocational workshop garage frame", "box", [0, .45, .255], [.48, .045, .035], gold);
    for (const x of [-.28, -.1, .1, .28]) {
      add("Vocational workshop skylight", "box", [x, .68, -.1], [.12, .035, .5], glass, [0, 0, 12]);
    }
    add("Vocational welding screen", "box", [-.27, .22, .34], [.12, .18, .1], blue);
    add("Vocational lathe", "cylinder", [.24, .22, .34], [.12, .18, .12], dark);
    add("Vocational training block", "box", [.24, .36, .34], [.24, .045, .16], wood);
    add("Vocational classroom wing", "box", [.3, .28, -.32], [.22, .38, .3], white);
    add("Vocational classroom window", "box", [.3, .34, -.155], [.12, .15, .025], glass);
    add("Vocational school sign", "box", [0, .77, .31], [.34, .1, .035], gold);
  }

  adultLearningCenter(ctx) {
    const { type, x, y } = ctx;
    const { stone, dark, wood, glass, white, red, gold, blue, leaf, accent } = ctx.materials;
    const add = ctx.add;
    add("Adult learning center foundation", "box", [0, .05, 0], [.98, .1, .94], dark);
    add("Adult learning center", "box", [0, .32, -.1], [.74, .48, .62], white);
    add("Adult learning center roof", "box", [0, .58, -.1], [.84, .08, .72], blue);
    add("Adult learning center entrance canopy", "box", [0, .49, .27], [.46, .07, .18], accent);
    add("Adult learning center entrance", "box", [0, .23, .19], [.17, .3, .035], wood);
    add("Adult learning center access ramp", "box", [0, .1, .41], [.42, .045, .26], stone, [0, 0, -8]);
    for (const x of [-.27, -.09, .09, .27]) {
      add("Adult learning center classroom window", "box", [x, .38, .22], [.1, .17, .03], glass);
    }
    add("Adult learning center clock", "cylinder", [0, .69, .31], [.16, .16, .04], gold, [90, 0, 0]);
    add("Adult learning center book sign", "box", [0, .77, .31], [.3, .08, .04], white);
    add("Adult learning center parking", "box", [.34, .08, -.34], [.2, .025, .24], dark);
    for (const x of [.27, .41]) {
      add("Adult learning center parking line", "box", [x, .1, -.34], [.012, .008, .18], white);
    }
  }
}