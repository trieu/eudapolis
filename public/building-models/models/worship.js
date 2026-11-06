import { BuildingModel } from "../BuildingModel.js";
/** religion building models. */
export class WorshipModel extends BuildingModel {
  static categories = ["religion"];
  static variants = {
    "church": "churchFamily",
    "cathedral": "churchFamily",
    "basilica": "churchFamily",
    "chapel": "churchFamily",
    "parish_church": "churchFamily",
    "pilgrimage_church": "churchFamily",
    "mosque": "mosque",
    "temple": "temple",
    "hindu_temple": "hinduTemple",
    "buddhist_temple": "buddhistTemple",
    "jain_temple": "jainTemple",
    "synagogue": "synagogue",
    "gurdwara": "gurdwara",
    "bahai_house_of_worship": "bahaiHouseOfWorship"
  };
  static churchVariants = {
    church: "church",
    cathedral: "cathedral",
    basilica: "basilica",
    chapel: "chapel",
    parish_church: "parishChurch",
    pilgrimage_church: "pilgrimageChurch"
  };
  static churchWidths = { chapel: .54, cathedral: .62 };
  static churchLengths = { pilgrimage_church: .84 };
  build(ctx) {
    const variant = BuildingModel.pick(WorshipModel.variants, ctx.type);
    if (!variant) throw new Error("Unknown worship building type: " + ctx.type);
    this[variant](ctx);
  }

  foundation(ctx, name = "Worship foundation", material = ctx.palette.dark) {
    ctx.add(name, "box", [0, .07, 0], [.98, .14, .94], material);
  }

  pitchedRoof(ctx, name, width, length, y, material) {
    const { add } = ctx;
    add(`${name} left slope`, "box", [-width * .22, y, 0], [width * .56, .09, length], material, [0, 0, 34]);
    add(`${name} right slope`, "box", [width * .22, y, 0], [width * .56, .09, length], material, [0, 0, -34]);
    add(`${name} ridge`, "box", [0, y + .17, 0], [.07, .065, length * 1.03], material);
  }

  cross(ctx, x, y, z, size = 1, name = "Church cross") {
    const { add, palette: { gold } } = ctx;
    add(`${name} upright`, "box", [x, y, z], [.045 * size, .28 * size, .045], gold);
    add(`${name} bar`, "box", [x, y + .04 * size, z], [.17 * size, .045 * size, .045], gold);
  }

  churchNave(ctx, width = .66, length = .7, wall = ctx.palette.stone) {
    const { add, palette: { dark, roof, wood, glass } } = ctx;
    this.foundation(ctx, "Church stone plinth", dark);
    add("Church nave", "box", [0, .4, -.04], [width, .58, length], wall);
    this.pitchedRoof(ctx, "Church gabled roof", width + .12, length + .08, .77, roof);
    add("Church apse", "sphere", [0, .39, -.36], [.36, .44, .36], wall);
    add("Church entrance", "box", [0, .26, .34], [.16, .34, .04], wood);
    for (const x of [-.23, .23]) {
      add("Church stained-glass window", "box", [x, .45, .325], [.11, .22, .035], glass);
    }
  }

  churchTower(ctx, x, z, height = .62, name = "Church bell tower") {
    const { add, palette: { stone, dark, roof } } = ctx;
    add(name, "box", [x, .3 + height / 2, z], [.22, height, .22], stone);
    add(`${name} belfry opening`, "box", [x, .3 + height * .78, z + .116], [.09, .12, .025], dark);
    add(`${name} spire`, "cone", [x, .3 + height + .15, z], [.34, .32, .34], roof);
  }

  churchFamily(ctx) {
    const { type } = ctx;
    const variant = BuildingModel.pick(WorshipModel.churchVariants, type);
    if (!variant) throw new Error("Unknown church building type: " + type);
    const width = BuildingModel.pick(WorshipModel.churchWidths, type) ?? .68;
    const length = BuildingModel.pick(WorshipModel.churchLengths, type) ?? .7;
    this.churchNave(ctx, width, length);
    ctx.add("Church front steps", "box", [0, .11, .48], [.45, .08, .22], ctx.palette.stone);
    this[variant](ctx);
  }

  church(ctx) {
    this.churchTower(ctx, 0, .24, .64, "Church bell tower");
    this.cross(ctx, 0, 1.4, .24, .8, "Church cross");
  }

  cathedral(ctx) {
    const { add, palette: { stone, roof, gold, blue } } = ctx;
    add("Cathedral transept", "box", [0, .42, -.08], [.88, .48, .3], stone);
    for (const x of [-.34, .34]) {
      add("Cathedral buttress", "box", [x, .39, -.08], [.11, .54, .38], stone);
      add("Cathedral tower", "box", [x, .69, .29], [.2, .78, .2], stone);
      add("Cathedral tower cornice", "box", [x, 1.1, .29], [.27, .08, .27], roof);
      add("Cathedral tower spire", "cone", [x, 1.3, .29], [.29, .38, .29], roof);
    }
    add("Cathedral rose window", "sphere", [0, .58, .343], [.22, .22, .045], gold);
    add("Cathedral rose-window glass", "sphere", [0, .58, .37], [.14, .14, .025], blue);
    this.cross(ctx, 0, 1.55, .29, .8, "Cathedral cross");
  }

  basilica(ctx) {
    const { add, palette: { white, gold } } = ctx;
    for (const x of [-.39, .39]) {
      add("Basilica nave colonnade", "cylinder", [x, .37, -.02], [.075, .58, .075], white);
      add("Basilica nave capital", "box", [x, .68, -.02], [.12, .06, .12], gold);
    }
    add("Basilica dome drum", "cylinder", [0, .91, -.02], [.43, .35, .43], white);
    add("Basilica dome", "sphere", [0, 1.12, -.02], [.56, .46, .56], gold);
    add("Basilica dome lantern", "cylinder", [0, 1.38, -.02], [.12, .12, .12], white);
    this.cross(ctx, 0, 1.5, -.02, .75, "Basilica cross");
  }

  chapel(ctx) {
    this.churchTower(ctx, 0, .23, .48, "Chapel bell tower");
    this.cross(ctx, 0, 1.25, .23, .72, "Chapel cross");
  }

  parishChurch(ctx) {
    const { add, palette: { wood } } = ctx;
    this.churchTower(ctx, .24, -.18, .6, "Parish church bell tower");
    this.cross(ctx, .24, 1.37, -.18, .75, "Parish church cross");
    add("Parish church porch", "box", [0, .52, .43], [.48, .08, .16], wood);
  }

  pilgrimageChurch(ctx) {
    const { add, palette: { stone, gold } } = ctx;
    add("Pilgrimage church transept", "box", [0, .42, -.06], [.88, .46, .26], stone);
    add("Pilgrimage church crossing dome", "sphere", [0, .91, -.06], [.4, .34, .4], gold);
    this.churchTower(ctx, 0, .3, .55, "Pilgrimage church bell tower");
    this.cross(ctx, 0, 1.33, .3, .72, "Pilgrimage church cross");
  }

  mosque(ctx) {
    const { type, x, y } = ctx;
    const { stone, dark, roof, wood, glass, white, red, gold, blue } = ctx.materials;
    const add = ctx.add;
    this.foundation(ctx, "Mosque courtyard plinth");
    add("Mosque prayer hall", "box", [0, .36, -.04], [.68, .5, .62], white);
    add("Mosque prayer hall roof", "box", [0, .63, -.04], [.77, .08, .72], blue);
    add("Mosque dome drum", "cylinder", [0, .8, -.04], [.36, .28, .36], white);
    add("Mosque dome", "sphere", [0, .99, -.04], [.5, .4, .5], gold);
    add("Mosque dome finial", "sphere", [0, 1.23, -.04], [.09, .12, .09], gold);
    add("Mosque entrance portico", "box", [0, .31, .38], [.42, .08, .16], blue);
    for (const x of [-.18, .18]) {
      add("Mosque portico column", "cylinder", [x, .32, .43], [.055, .38, .055], white);
    }
    for (const x of [-.4, .4]) {
      add("Mosque minaret", "cylinder", [x, .63, -.22], [.09, 1.12, .09], white);
      add("Mosque minaret balcony", "cylinder", [x, .92, -.22], [.16, .07, .16], gold);
      add("Mosque minaret crown", "cone", [x, 1.24, -.22], [.17, .24, .17], blue);
      add("Mosque minaret finial", "sphere", [x, 1.39, -.22], [.06, .09, .06], gold);
    }
    for (const x of [-.22, .22]) {
      add("Mosque arched window", "sphere", [x, .4, .335], [.11, .18, .035], glass);
    }
  }

  temple(ctx) {
    const { type, x, y } = ctx;
    const { stone, dark, roof, wood, glass, white, red, gold, blue } = ctx.materials;
    const add = ctx.add;
    this.foundation(ctx, "Classical temple foundation", stone);
    for (let step = 0; step < 3; step++) {
      add("Classical temple stair", "box", [0, .12 + step * .055, .39 - step * .1],
        [.78 - step * .12, .055, .18], white);
    }
    add("Classical temple cella", "box", [0, .43, -.02], [.56, .48, .58], stone);
    for (const x of [-.32, -.11, .11, .32]) {
      add("Classical temple column", "cylinder", [x, .48, .34], [.065, .62, .065], white);
      add("Classical temple capital", "cylinder", [x, .8, .34], [.1, .06, .1], gold);
    }
    add("Classical temple entablature", "box", [0, .84, .34], [.86, .1, .1], white);
    add("Classical temple pediment", "cone", [0, .99, .36], [.88, .25, .14], stone, [90, 0, 0]);
    add("Classical temple roof", "box", [0, .97, -.04], [.78, .08, .7], roof);
  }

  hinduTemple(ctx) {
    const { type, x, y } = ctx;
    const { stone, dark, roof, wood, glass, white, red, gold, blue } = ctx.materials;
    const add = ctx.add;
    this.foundation(ctx, "Hindu temple plinth", gold);
    add("Hindu temple mandapa", "box", [0, .31, .08], [.68, .43, .58], stone);
    for (const x of [-.25, .25]) {
      add("Hindu temple mandapa column", "cylinder", [x, .34, .39], [.055, .44, .055], gold);
    }
    add("Hindu temple sanctum", "box", [0, .36, -.25], [.42, .52, .34], white);
    for (let tier = 0; tier < 4; tier++) {
      const width = .55 - tier * .105;
      add("Temple sanctuary tower", "cone", [0, .72 + tier * .16, -.25],
        [width, .34, width], tier % 2 ? gold : roof);
    }
    add("Hindu temple kalasha finial", "sphere", [0, 1.42, -.25], [.11, .14, .11], gold);
    add("Hindu temple entry steps", "box", [0, .13, .47], [.42, .08, .18], stone);
  }

  buddhistTemple(ctx) {
    const { type, x, y } = ctx;
    const { stone, dark, roof, wood, glass, white, red, gold, blue } = ctx.materials;
    const add = ctx.add;
    this.foundation(ctx, "Buddhist temple plinth", dark);
    add("Buddhist temple hall", "box", [0, .34, 0], [.58, .48, .58], red);
    for (let tier = 0; tier < 4; tier++) {
      const y = .62 + tier * .18;
      const width = .96 - tier * .16;
      add("Temple roof tier", "box", [0, y, 0], [width, .075, width], roof);
      add("Pagoda eaves", "box", [0, y + .045, 0], [width + .08, .035, width + .08], gold);
      add("Pagoda roof tip", "cone", [0, y + .1, 0], [width * .72, .2, width * .72], roof);
    }
    add("Temple finial", "cylinder", [0, 1.42, 0], [.07, .28, .07], gold);
    add("Buddhist temple entrance", "box", [0, .27, .31], [.18, .29, .04], wood);
  }

  jainTemple(ctx) {
    const { type, x, y } = ctx;
    const { stone, dark, roof, wood, glass, white, red, gold, blue } = ctx.materials;
    const add = ctx.add;
    this.foundation(ctx, "Jain marble temple plinth", white);
    add("Jain temple sanctum", "box", [0, .37, -.08], [.5, .5, .5], white);
    for (const x of [-.33, -.11, .11, .33]) {
      add("Jain temple carved pillar", "cylinder", [x, .39, .3], [.055, .64, .055], gold);
      add("Jain temple pillar capital", "sphere", [x, .73, .3], [.09, .08, .09], white);
    }
    add("Jain temple mandapa roof", "box", [0, .76, .18], [.88, .08, .48], white);
    add("Jain temple dome", "sphere", [0, .98, -.08], [.46, .4, .46], white);
    add("Jain temple shikhara", "cone", [0, 1.08, -.08], [.28, .48, .28], gold);
    add("Jain temple entrance steps", "box", [0, .12, .43], [.44, .08, .18], stone);
  }

  synagogue(ctx) {
    const { type, x, y } = ctx;
    const { stone, dark, roof, wood, glass, white, red, gold, blue } = ctx.materials;
    const add = ctx.add;
    this.foundation(ctx, "Synagogue stone foundation");
    add("Synagogue sanctuary", "box", [0, .39, -.02], [.7, .56, .64], stone);
    this.pitchedRoof(ctx, "Synagogue gabled roof", .82, .74, .72, blue);
    for (const x of [-.29, .29]) {
      add("Synagogue entrance column", "cylinder", [x, .4, .35], [.06, .5, .06], white);
      add("Synagogue arched window", "sphere", [x, .5, .34], [.13, .2, .035], glass);
    }
    add("Synagogue tablets", "box", [0, .68, .386], [.28, .24, .045], white);
    add("Synagogue tablet divider", "box", [0, .68, .413], [.025, .2, .02], blue);
    add("Synagogue Star of David upper", "cone", [0, 1.03, -.02], [.22, .22, .08], gold);
    add("Synagogue Star of David lower", "cone", [0, 1.03, -.02], [.22, .22, .08], gold, [0, 0, 180]);
  }

  gurdwara(ctx) {
    const { type, x, y } = ctx;
    const { stone, dark, roof, wood, glass, white, red, gold, blue } = ctx.materials;
    const add = ctx.add;
    this.foundation(ctx, "Gurdwara marble plinth", white);
    add("Gurdwara darbar hall", "box", [0, .37, 0], [.7, .56, .7], white);
    add("Gurdwara entrance canopy", "box", [0, .68, .39], [.5, .08, .17], gold);
    for (const x of [-.22, .22]) {
      add("Gurdwara entrance column", "cylinder", [x, .38, .41], [.055, .56, .055], white);
      add("Gurdwara arched window", "sphere", [x, .44, .36], [.12, .18, .035], blue);
    }
    add("Gurdwara dome drum", "cylinder", [0, .79, 0], [.34, .25, .34], white);
    add("Gurdwara dome", "sphere", [0, .98, 0], [.5, .42, .5], gold);
    add("Gurdwara dome finial", "cone", [0, 1.25, 0], [.14, .18, .14], gold);
    for (const x of [-.36, .36]) {
      add("Gurdwara corner chhatri", "sphere", [x, .84, -.27], [.2, .2, .2], white);
      add("Gurdwara corner dome", "sphere", [x, .96, -.27], [.16, .14, .16], gold);
    }
    add("Gurdwara Nishan Sahib pole", "cylinder", [.38, .7, .32], [.035, 1.2, .035], gold);
    add("Gurdwara Nishan Sahib flag", "box", [.46, 1.13, .32], [.17, .13, .025], gold);
  }

  bahaiHouseOfWorship(ctx) {
    const { type, x, y } = ctx;
    const { stone, dark, roof, wood, glass, white, red, gold, blue } = ctx.materials;
    const add = ctx.add;
    this.foundation(ctx, "Bahai House of Worship circular foundation", dark);
    add("Bahai House of Worship drum", "cylinder", [0, .39, 0], [.66, .62, .66], white);
    for (let i = 0; i < 9; i++) {
      const angle = i * 2 * Math.PI / 9;
      const x = Math.sin(angle) * .39, z = Math.cos(angle) * .39;
      add("Bahai House of Worship column", "cylinder", [x, .43, z], [.07, .74, .07], white);
      add("Bahai House of Worship window", "box", [x * .82, .42, z * .82], [.09, .3, .035], glass);
    }
    add("Bahai House of Worship dome", "sphere", [0, .91, 0], [.74, .46, .74], white);
    add("Bahai House of Worship lantern", "cylinder", [0, 1.19, 0], [.14, .12, .14], gold);
    add("Bahai House of Worship finial", "cone", [0, 1.31, 0], [.13, .2, .13], gold);
  }
}