import { BuildingModel } from "../BuildingModel.js";

/**
 * Gardens, silos, food markets, playgrounds... Two stages, both looked up by type:
 * a base (silo / market / kitchen / garden plot) and optional extras on top.
 */
export class GreenFoodModel extends BuildingModel {
  static types = ["floodplain_park"];
  static categories = ["green_space", "food_systems"];
  static bases = {
    grain_silo: "grainSilo",
    food_market: "foodMarket",
    community_kitchen: "communityKitchen",
    hydroponic_greenhouse: "hydroponicGreenhouse",
    food_bank: "foodBank"
  };
  static extras = {
    community_garden: "communityGarden", playground: "playground", urban_forest: "urbanForest",
    botanical_garden: "botanicalGarden", floodplain_park: "floodplainPark",
    riverside_greenway: "riversideGreenway"
  };

  build(ctx) {
    this[BuildingModel.pick(GreenFoodModel.bases, ctx.type) ?? "garden"](ctx);
    const extra = BuildingModel.pick(GreenFoodModel.extras, ctx.type);
    if (extra) this[extra](ctx);
  }

  grainSilo(ctx) {
    const { add, accent, palette: { stone } } = ctx;
    for (const x of [-.23, .23]) {
      add("Grain silo", "cylinder", [x, .42, 0], [.3, .78, .3], stone);
      add("Grain silo roof", "cone", [x, .84, 0], [.34, .2, .34], accent);
    }
  }

  foodMarket(ctx) {
    const { add, accent, palette: { wood } } = ctx;
    for (const x of [-.28, 0, .28]) {
      add("Food market stall", "box", [x, .31, 0], [.22, .48, .36], wood);
      add("Food market canopy", "box", [x, .57, 0], [.27, .08, .46], accent);
    }
  }

  communityKitchen(ctx) {
    const { add, accent, palette: { stone, dark, wood } } = ctx;
    add("Community kitchen", "box", [0, .34, 0], [.72, .54, .68], stone);
    add("Community kitchen roof", "box", [0, .63, 0], [.82, .08, .78], accent);
    add("Community kitchen chimney", "cylinder", [.24, .86, -.15], [.12, .38, .12], dark);
    add("Community kitchen door", "box", [0, .23, .35], [.2, .34, .035], wood);
  }

  hydroponicGreenhouse(ctx) {
    const { add, palette: { stone, glass, dark, leaf, blue, white } } = ctx;
    const water = ctx.mat("hydroponic-water", "#38a9c1", { gloss: 84 });
    add("Hydroponic greenhouse foundation", "box", [0, .05, 0], [.96, .1, .9], stone);
    add("Hydroponic greenhouse frame", "box", [0, .39, -.02], [.82, .58, .66], glass);
    add("Hydroponic greenhouse roof", "cone", [0, .74, -.02], [.9, .32, .74], glass, [0, 45, 0]);
    for (const x of [-.26, 0, .26]) {
      add("Hydroponic greenhouse grow channel", "box", [x, .16, .05], [.12, .06, .62], water);
      for (const z of [-.16, .04, .24]) {
        add("Hydroponic lettuce plant", "sphere", [x, .28, z], [.13, .16, .13], leaf);
      }
      add("Hydroponic greenhouse grow light", "box", [x, .62, .04], [.1, .035, .48], white);
    }
    for (const z of [-.31, .31]) {
      add("Hydroponic greenhouse crossbar", "box", [0, .4, z], [.84, .035, .035], dark);
    }
    add("Hydroponic greenhouse control panel", "box", [.4, .22, -.2], [.1, .28, .12], blue);
  }

  foodBank(ctx) {
    const { add, palette: { stone, dark, wood, gold, white } } = ctx;
    add("Food bank foundation", "box", [0, .055, 0], [.96, .11, .92], dark);
    add("Food bank warehouse", "box", [0, .34, -.08], [.76, .5, .62], stone);
    add("Food bank roof", "box", [0, .61, -.08], [.86, .08, .72], gold);
    add("Food bank donation door", "box", [0, .25, .3], [.35, .3, .04], dark);
    for (const x of [-.32, 0, .32]) {
      add("Food bank food crate", "box", [x, .16, .43], [.18, .19, .16], wood);
      add("Food bank crate label", "box", [x, .18, .515], [.08, .06, .012], white);
    }
    add("Food bank delivery van", "box", [.12, .17, -.32], [.48, .22, .26], white);
    add("Food bank van cab", "box", [.25, .29, -.32], [.2, .15, .25], white);
    add("Food bank delivery van stripe", "box", [.22, .22, -.18], [.25, .04, .02], gold);
    for (const x of [-.03, .28]) {
      add("Food bank delivery van wheel", "cylinder", [x, .1, -.24], [.11, .08, .11], dark, [0, 0, 90]);
    }
    add("Food bank loading shelf", "box", [-.3, .35, -.35], [.18, .06, .2], dark);
  }

  garden(ctx) {
    const { add, addTree, category, palette: { stone, wood, leaf, trunk } } = ctx;
    add("Garden plot", "box", [0, .04, 0], [.96, .06, .92], leaf);
    if (category === "food_systems") {
      for (const z of [-.28, 0, .28]) add("Garden row", "box", [0, .09, z], [.78, .07, .1], wood);
      for (const x of [-.28, .28]) add("Crop trellis", "box", [x, .28, 0], [.035, .42, .035], trunk);
    } else {
      add("Garden path", "box", [0, .08, 0], [.18, .02, .88], stone);
      addTree(-.28, -.2); addTree(.28, .2);
    }
  }

  communityGarden(ctx) {
    const { add, palette: { wood } } = ctx;
    for (const z of [-.26, 0, .26]) add("Raised garden bed", "box", [0, .12, z], [.68, .08, .14], wood);
  }

  playground(ctx) {
    const { add, palette: { dark, roof, gold, blue } } = ctx;
    add("Playground slide platform", "box", [-.18, .35, 0], [.3, .08, .28], gold);
    add("Playground slide", "box", [-.12, .2, .16], [.12, .34, .48], blue, [28, 0, 0]);
    add("Playground swing bar", "box", [.2, .62, -.08], [.42, .045, .045], dark);
    for (const x of [.04, .36]) add("Playground swing support", "box", [x, .35, -.08], [.04, .58, .04], roof);
  }

  urbanForest(ctx) {
    const { addTree } = ctx;
    for (const [x, z] of [[-.3, -.25], [.3, -.18], [-.08, .25]]) addTree(x, z);
  }

  botanicalGarden(ctx) {
    const { add, palette: { glass, leaf } } = ctx;
    add("Botanical greenhouse", "box", [0, .35, 0], [.7, .52, .68], glass);
    add("Botanical greenhouse roof", "cone", [0, .66, 0], [.82, .22, .8], leaf, [0, 45, 0]);
  }

  floodplainPark(ctx) {
    const { add, accent, palette: { blue } } = ctx;
    add("Floodplain berm", "box", [0, .11, -.38], [.94, .16, .13], accent);
    add("Floodplain water channel", "box", [0, .08, .36], [.9, .025, .16], blue);
  }

  riversideGreenway(ctx) {
    const { add, addTree, palette: { blue, stone, wood, leaf, dark, white } } = ctx;
    add("Riverside greenway grass", "box", [0, .035, 0], [.98, .06, .94], leaf);
    add("Riverside greenway water edge", "box", [0, .065, -.4], [.96, .025, .12], blue);
    add("Riverside greenway walking path", "box", [0, .08, -.12], [.96, .035, .26], stone);
    add("Riverside greenway path edging", "box", [0, .105, .02], [.92, .018, .025], white);
    for (const x of [-.34, .34]) addTree(x, .29);
    add("Riverside greenway bench seat", "box", [0, .2, .32], [.34, .045, .1], wood);
    for (const x of [-.13, .13]) {
      add("Riverside greenway bench leg", "box", [x, .13, .32], [.025, .12, .07], dark);
    }
    add("Riverside greenway lamp post", "cylinder", [.4, .36, -.1], [.025, .65, .025], dark);
    add("Riverside greenway lamp", "sphere", [.4, .7, -.1], [.09, .08, .09], white);
  }
}
