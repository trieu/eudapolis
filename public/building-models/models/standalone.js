import { BuildingModel } from "../BuildingModel.js";

/** Family house with pitched roof and porch. */
export class HomeModel extends BuildingModel {
  static types = ["home"];

  build(ctx) {
    const { add, mat, palette: { stone, dark, roof, wood, gold } } = ctx;
    const trim = mat("home-trim", "#f5eee0");
    const windowLight = mat("home-window-light", "#b9edfa", { emissive: "#316a78", gloss: 80 });
    add("House foundation", "box", [0, .08, 0], [.9, .16, .84], dark);
    add("House body", "box", [0, .39, 0], [.68, .56, .62], stone);
    add("House front trim", "box", [0, .12, .325], [.76, .07, .045], trim);
    add("Residential pitched roof front", "box", [0, .78, .17], [.98, .11, .48], roof, [35, 0, 0]);
    add("Residential pitched roof back", "box", [0, .78, -.17], [.98, .11, .48], roof, [-35, 0, 0]);
    add("House roof ridge", "box", [0, .96, 0], [1, .07, .075], roof);
    add("House chimney", "box", [.28, .96, -.16], [.13, .36, .14], wood);
    add("Front door", "box", [.12, .31, .316], [.16, .4, .035], wood);
    add("Front door handle", "sphere", [.2, .31, .34], [.035, .035, .035], gold);
    add("Window A", "box", [-.2, .47, .322], [.17, .18, .035], windowLight);
    add("Window B", "box", [.2, .47, .322], [.15, .18, .035], windowLight);
    add("Window divider A", "box", [-.2, .47, .344], [.025, .18, .018], trim);
    add("Window divider B", "box", [.2, .47, .344], [.025, .18, .018], trim);
    add("House porch", "box", [.12, .1, .4], [.42, .08, .22], wood);
    add("House porch post", "box", [-.08, .28, .46], [.045, .36, .045], trim);
    add("House porch post", "box", [.32, .28, .46], [.045, .36, .045], trim);
  }
}

/** Factory hall with chimney. */
export class FactoryModel extends BuildingModel {
  static types = ["factory"];

  build(ctx) {
    const { add, palette: { stone, dark, roof, glass } } = ctx;
    add("Factory hall", "box", [0, .43, 0], [.9, .78, .82], stone);
    add("Factory roof", "box", [0, .86, 0], [.98, .12, .9], dark);
    add("Chimney", "cylinder", [.28, 1.22, -.2], [.19, .78, .19], roof);
    add("Chimney cap", "cylinder", [.28, 1.63, -.2], [.24, .1, .24], dark);
    for (let i = 0; i < 3; i++) add(`Factory window ${i}`, "box", [-.28 + i * .27, .48, .416], [.13, .16, .025], glass);
  }
}

/** Covered neighborhood market with a glass hall and individual produce stalls. */
export class MarketModel extends BuildingModel {
  static types = ["market"];

  build(ctx) {
    const { add, accent, palette: { dark, glass, leaf, roof, wood, white, red, gold } } = ctx;
    const marketGlass = ctx.mat("market-glass", "#8dd3e8", { metalness: .12, gloss: 72 });
    add("Market base", "box", [0, .07, 0], [.98, .1, .94], gold);
    add("Market hall", "box", [0, .3, -.08], [.76, .42, .62], white);
    add("Market hall glass facade", "box", [0, .31, .24], [.62, .28, .035], marketGlass);
    add("Market hall entrance", "box", [0, .25, .27], [.15, .3, .04], dark);
    add("Market side window", "box", [.39, .32, -.08], [.025, .24, .38], marketGlass);
    add("Market canopy", "box", [0, .58, -.02], [1, .14, .9], roof);
    for (let i = -2; i <= 2; i++) {
      add(`Canopy stripe ${i}`, "box", [i * .17, .59, -.02], [.065, .145, .88], i % 2 ? white : red);
    }
    for (const x of [-.43, .43]) {
      for (const z of [-.34, .3]) {
        add("Market canopy post", "cylinder", [x, .31, z], [.045, .54, .045], accent);
      }
    }
    add("Market signboard", "box", [0, .76, -.1], [.42, .13, .045], white);
    add("Market sign stripe", "box", [0, .76, -.072], [.24, .025, .015], accent);
    add("Market counter", "box", [0, .17, .39], [.78, .16, .12], wood);
    for (const [x, color] of [[-.27, red], [0, leaf], [.27, gold]]) {
      add("Market produce stall", "box", [x, .27, .12], [.22, .19, .2], color);
      add("Market produce display", "box", [x, .39, .13], [.18, .06, .16], leaf);
      for (const dx of [-.05, .05]) {
        add("Market produce", "sphere", [x + dx, .44, .14], [.055, .055, .055],
          color === leaf ? gold : color);
      }
      add("Market stall sign", "box", [x, .5, .18], [.18, .06, .025], white);
    }
    for (const x of [-.37, .37]) {
      add("Market lantern", "sphere", [x, .49, .31], [.07, .07, .07], gold);
    }
  }
}

/** Wooden river bridge. */
export class BridgeModel extends BuildingModel {
  static types = ["bridge"];

  build(ctx) {
    const { add, mat, palette: { dark, wood, gold } } = ctx;
    const bridgeDeck = mat("bridge-deck", "#6f5842");
    add("Bridge deck", "box", [0, .14, 0], [1.38, .15, .55], wood);
    add("Bridge structural girder", "box", [0, .055, 0], [1.3, .09, .64], bridgeDeck);
    add("Bridge center lane marking", "box", [0, .225, 0], [1.12, .012, .028], gold);
    for (let i = -2; i <= 2; i++) add(`Bridge plank ${i}`, "box", [i * .25, .225, 0], [.035, .025, .57], gold);
    for (const z of [-.25, .25]) {
      add("Bridge rail", "box", [0, .37, z], [1.36, .07, .055], dark);
      for (let i = -2; i <= 2; i++) add("Bridge post", "box", [i * .31, .29, z], [.055, .26, .07], wood);
    }
  }
}

/** Lawn with trees and a path. */
export class ParkModel extends BuildingModel {
  static types = ["park"];

  build(ctx) {
    const { add, mat, palette: { leaf, trunk } } = ctx;
    add("Park lawn", "box", [0, .035, 0], [.98, .055, .98], mat("park-grass", "#54a66f"));
    for (const [tx, tz] of [[-.25, -.18], [.25, .16], [-.12, .3]]) {
      add("Tree trunk", "cylinder", [tx, .31, tz], [.09, .55, .09], trunk);
      add("Tree crown", "sphere", [tx, .7, tz], [.48, .54, .48], leaf);
    }
    add("Park path", "box", [.27, .075, -.2], [.16, .035, .8], mat("path", "#d7c9a6"), [0, 0, 22]);
  }
}

/** Town hall with dome. */
export class HallModel extends BuildingModel {
  static types = ["hall"];

  build(ctx) {
    const { add, palette: { stone, roof, wood, glass, gold } } = ctx;
    add("Hall base", "box", [0, .37, 0], [.95, .68, .82], stone);
    add("Hall roof", "box", [0, .75, 0], [1.02, .13, .9], roof);
    add("Hall dome", "sphere", [0, .91, -.04], [.44, .36, .44], gold);
    add("Hall entry", "box", [0, .25, .42], [.25, .45, .045], wood);
    add("Hall window left", "box", [-.29, .48, .42], [.15, .2, .035], glass);
    add("Hall window right", "box", [.29, .48, .42], [.15, .2, .035], glass);
  }
}

/** Street lights positioned around the existing road or intersection. */
export class StreetLightingModel extends BuildingModel {
  static types = ["street_lighting"];

  build(ctx) {
    const { add, mat, palette: { dark } } = ctx;
    const orientation = ctx.view.getRoadOrientation(ctx.x, ctx.y);
    const lamp = mat("street-light-glow", "#fff1bd", { emissive: "#c8a651" });
    const positions = orientation === "intersection"
      ? [[-.28, -.28, "z"], [.28, -.28, "x"], [-.28, .28, "x"], [.28, .28, "z"]]
      : orientation === "vertical"
        ? [[-.25, -.28, "x"], [.25, .28, "x"]]
        : [[-.28, -.25, "z"], [.28, .25, "z"]];
    for (const [x, z, axis] of positions) {
      const direction = axis === "x" ? -Math.sign(x) : -Math.sign(z);
      const armX = axis === "x" ? direction * .09 : 0;
      const armZ = axis === "z" ? direction * .09 : 0;
      add("Street light base", "cylinder", [x, .04, z], [.09, .08, .09], dark);
      add("Street light pole", "cylinder", [x, .39, z], [.04, .7, .04], dark);
      add("Street light arm", "box", [x + armX, .74, z + armZ],
        axis === "x" ? [.2, .035, .035] : [.035, .035, .2], dark);
      add("Street light lantern", "box", [x + armX * 2, .72, z + armZ * 2],
        [.1, .05, .1], lamp);
    }
  }
}

/** Three-blade wind turbine. */
export class WindTurbineModel extends BuildingModel {
  static types = ["wind_turbine"];

  build(ctx) {
    const { add, accent, palette: { stone, white } } = ctx;
    add("Turbine base", "cylinder", [0, .08, 0], [.38, .12, .38], stone);
    add("Turbine tower", "cylinder", [0, .65, 0], [.09, 1.2, .09], white);
    add("Turbine hub", "sphere", [0, 1.27, .04], [.14, .14, .14], accent);
    for (const angle of [0, 120, 240]) {
      const radians = angle * Math.PI / 180;
      add("Turbine blade", "box", [Math.sin(radians) * .19, 1.27 + Math.cos(radians) * .19, .04],
        [.07, .4, .035], white, [0, 0, -angle]);
    }
  }
}

/** Solar field. */
export class SolarPlantModel extends BuildingModel {
  static types = ["solar_plant"];

  build(ctx) {
    const { add, palette: { stone, dark, blue } } = ctx;
    add("Solar field", "box", [0, .06, 0], [.95, .08, .9], stone);
    for (const z of [-.22, .22]) {
      add("Solar panel", "box", [0, .22, z], [.78, .05, .3], blue, [18, 0, 0]);
      add("Panel support", "box", [0, .12, z], [.08, .15, .08], dark);
    }
  }
}

/** Building with rooftop panels. */
export class SolarRooftopModel extends BuildingModel {
  static types = ["solar_rooftop"];

  build(ctx) {
    const { add, palette: { stone, dark, wood, blue } } = ctx;
    add("Solar building", "box", [0, .35, 0], [.82, .6, .76], stone);
    add("Solar building roof", "box", [0, .68, 0], [.92, .08, .86], dark);
    for (const z of [-.2, .2]) {
      add("Rooftop solar panel", "box", [0, .76, z], [.76, .05, .28], blue, [12, 0, 0]);
    }
    add("Solar building entrance", "box", [0, .24, .39], [.18, .3, .035], wood);
  }
}

/** Glass-fronted server building. */
export class DataCenterModel extends BuildingModel {
  static types = ["data_center"];

  build(ctx) {
    const { add, mat, accent, palette: { dark, white, blue } } = ctx;
    const serverGlass = mat("data-center-glass", "#83d9ec", {
      metalness: .24, gloss: 90, emissive: "#145b76"
    });
    const serverDark = mat("data-center-server", "#16344c", { gloss: 70 });
    add("Data center foundation", "box", [0, .07, 0], [1, .14, .92], dark);
    add("Data center body", "box", [0, .75, 0], [.78, 1.28, .72], serverDark);
    add("Data center roof", "box", [0, 1.42, 0], [.9, .12, .84], accent);
    add("Data center front glass", "box", [0, .77, .37], [.64, 1.14, .035], serverGlass);
    for (let floor = 0; floor < 3; floor++) {
      for (const x of [-.2, 0, .2]) {
        const y = .4 + floor * .34;
        add("Data center server rack", "box", [x, y, .395], [.13, .24, .025], serverDark);
        add("Data center status light", "box", [x, y + .02, .414], [.035, .045, .012], accent);
      }
    }
    add("Data center entrance", "box", [0, .25, .405], [.2, .34, .045], blue);
    add("Data center cooling unit", "box", [-.24, 1.54, 0], [.23, .12, .25], dark);
    add("Data center cooling unit", "box", [.2, 1.54, 0], [.23, .12, .25], dark);
    add("Data center antenna", "cylinder", [.34, 1.62, -.22], [.035, .32, .035], white);
  }
}

/** Two transformers on a pad. */
export class ElectricalSubstationModel extends BuildingModel {
  static types = ["electrical_substation"];

  build(ctx) {
    const { add, palette: { stone, dark, gold } } = ctx;
    add("Substation foundation", "box", [0, .06, 0], [.96, .1, .9], stone);
    for (const x of [-.25, .25]) {
      add("Transformer", "box", [x, .35, 0], [.3, .5, .45], dark);
      add("Transformer terminal", "cylinder", [x, .68, 0], [.08, .18, .08], gold);
    }
  }
}

/** Water tower. */
export class WaterTowerModel extends BuildingModel {
  static types = ["water_tower"];

  build(ctx) {
    const { add, accent, palette: { dark, white, blue, stone, gold } } = ctx;
    const water = ctx.mat("water-tower-reservoir", "#3aa8c2", { gloss: 82, metalness: .12 });
    add("Water tower foundation", "cylinder", [0, .065, 0], [.48, .1, .48], stone);
    for (const x of [-.22, .22]) {
      for (const z of [-.22, .22]) {
        add("Water tower leg", "cylinder", [x, .48, z], [.055, .92, .055], dark);
      }
    }
    for (const y of [.27, .61]) {
      add("Water tower cross brace", "box", [0, y, 0], [.58, .035, .035], dark);
      add("Water tower cross brace", "box", [0, y, 0], [.035, .035, .58], dark);
      add("Water tower diagonal brace", "box", [0, y, 0], [.62, .025, .025], dark, [0, 0, 45]);
      add("Water tower diagonal brace", "box", [0, y, 0], [.62, .025, .025], dark, [0, 0, -45]);
    }
    add("Water tower riser pipe", "cylinder", [0, .68, 0], [.055, 1.18, .055], blue);
    add("Water tank", "cylinder", [0, 1.05, 0], [.68, .42, .68], water);
    add("Water tower tank lower ring", "torus", [0, .86, 0], [.68, .04, .68], dark);
    add("Water tower tank band", "torus", [0, 1.02, 0], [.69, .035, .69], accent);
    add("Water tower tank roof", "cone", [0, 1.31, 0], [.72, .18, .72], white);
    add("Water tower hatch", "cylinder", [0, 1.4, 0], [.12, .035, .12], gold);
    add("Water tower level gauge", "box", [.0, 1.05, .35], [.2, .16, .025], white);
    add("Water tower level marker", "box", [.0, 1.04, .37], [.1, .035, .012], blue);
    add("Water tower access ladder", "box", [.25, .65, .015], [.025, 1.0, .025], dark);
    for (const y of [.25, .38, .51, .64, .77, .9]) {
      add("Water tower ladder rung", "box", [.25, y, .045], [.13, .018, .025], gold);
    }
    for (const x of [-.34, .34]) {
      add("Water tower support foot", "box", [x, .1, 0], [.12, .07, .12], stone);
    }
  }
}

export const STANDALONE_MODELS = [
  HomeModel, FactoryModel, MarketModel, BridgeModel, ParkModel, HallModel, StreetLightingModel,
  WindTurbineModel, SolarPlantModel, SolarRooftopModel, DataCenterModel,
  ElectricalSubstationModel, WaterTowerModel
];
