import { BuildingModel } from "../BuildingModel.js";

/**
 * Gardens, silos, food markets, playgrounds... Two stages, both looked up by type:
 * a base (silo / market / kitchen / garden plot) and optional extras on top.
 */
export class GreenFoodModel extends BuildingModel {
  static types = ["floodplain_park"];
  static categories = ["green_space", "food_systems"];
  static bases = { grain_silo: "grainSilo", food_market: "foodMarket", community_kitchen: "communityKitchen" };
  static extras = {
    community_garden: "communityGarden", playground: "playground", urban_forest: "urbanForest",
    botanical_garden: "botanicalGarden", floodplain_park: "floodplainPark"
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
}
