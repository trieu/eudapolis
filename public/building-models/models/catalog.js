import { BuildingModel } from "../BuildingModel.js";

/**
 * Generic catalog building: foundation, body, roof, entrance, windows, then a
 * category-specific decoration. Subclasses override addCommon() (always drawn),
 * addDefault() (drawn when no variant matches) and list type variants.
 */
export class CatalogModel extends BuildingModel {
  static low = false;
  static variants = {};
  static TALL_TYPES = new Set(["hospital", "university", "hotel", "office"]);

  isTall(type) { return CatalogModel.TALL_TYPES.has(type); }

  build(ctx) {
    const { add, accent, type, palette: { dark, stone, wood, glass } } = ctx;
    const tall = this.isTall(type);
    const height = tall ? 1.12 : this.constructor.low ? .48 : .7;
    add("Building foundation", "box", [0, .06, 0], [.96, .1, .9], dark);
    add("Building body", "box", [0, .1 + height / 2, 0], [.82, height, .76], stone);
    add("Building roof", "box", [0, .12 + height, 0], [.9, .1, .84], accent);
    add("Building entrance", "box", [0, .25, .39], [.18, .3, .035], wood);
    const floors = tall ? 3 : 1;
    for (let floor = 0; floor < floors; floor++) {
      for (const wx of [-.27, .27]) {
        add("Building window", "box", [wx, .36 + floor * .27, .39], [.15, .14, .035], glass);
      }
    }
    this.decorate(ctx, { height, tall });
  }

  decorate(ctx, shell) {
    this.addCommon(ctx, shell);
    this[BuildingModel.pick(this.constructor.variants, ctx.type) ?? "addDefault"](ctx, shell);
  }

  addCommon() {}
  addDefault() {}
}

/** Apartments, townhouses, shelters. */
export class HousingModel extends CatalogModel {
  static categories = ["housing"];
  static variants = { shelter: "shelter", townhouse: "townhouse" };

  isTall(type) { return !["townhouse", "shelter"].includes(type) || super.isTall(type); }

  addDefault(ctx, shell) {
    const { add, accent, palette: { white } } = ctx;
    const { tall } = shell;
    for (let floor = 0; floor < (tall ? 3 : 2); floor++) {
      add("Housing balcony", "box", [0, .34 + floor * .27, .42], [.9, .045, .12], accent);
      for (const x of [-.3, .3]) add("Balcony rail", "box", [x, .4 + floor * .27, .48], [.025, .09, .025], white);
    }
  }

  shelter(ctx, shell) {
    const { add, accent, palette: { dark } } = ctx;
    add("Shelter canopy", "box", [0, .62, .02], [.96, .09, .88], accent);
    add("Shelter support", "box", [-.34, .35, .3], [.045, .55, .045], dark);
    add("Shelter support", "box", [.34, .35, .3], [.045, .55, .045], dark);
  }

  townhouse(ctx, shell) {
    const { add, palette: { roof, wood, white } } = ctx;
    const { height } = shell;
    add("Residential pitched roof", "cone", [0, .27 + height, 0], [1, .32, .94], roof, [0, 45, 0]);
    add("Townhouse party wall", "box", [0, .43, -.01], [.035, .6, .7], white);
    add("Townhouse entry step", "box", [0, .08, .4], [.5, .08, .18], wood);
  }
}

/** Warehouses, workshops and other low industrial buildings. */
export class IndustryLogisticsModel extends CatalogModel {
  static categories = ["industry_logistics"];
  static low = true;
  static variants = { warehouse: "storage", distribution_center: "storage", workshop: "workshop", repair_workshop: "workshop" };

  addDefault(ctx, shell) {
    const { add, palette: { dark } } = ctx;
    const { height } = shell;
    add("Industrial stack", "cylinder", [.25, .1 + height + .25, -.18], [.13, .45, .13], dark);
  }

  storage(ctx, shell) {
    const { add, accent, palette: { dark } } = ctx;
    add("Loading bay", "box", [0, .29, .39], [.4, .36, .04], dark);
    for (const x of [-.3, .3]) add("Shipping crate", "box", [x, .17, -.28], [.25, .24, .25], accent);
  }

  workshop(ctx, shell) {
    const { add, accent, palette: { wood } } = ctx;
    this.addDefault(ctx, shell);
    add("Workshop workbench", "box", [0, .18, .39], [.52, .12, .12], wood);
    add("Workshop tool cabinet", "box", [-.28, .34, .2], [.14, .32, .18], accent);
  }
}

/** Shops, restaurants, banks, hotels. */
export class LocalBusinessModel extends CatalogModel {
  static categories = ["local_business"];
  static variants = { restaurant: "restaurant", bank: "bank", hotel: "hotel" };

  addCommon(ctx, shell) {
    const { add, accent, palette: { white } } = ctx;
    add("Storefront awning", "box", [0, .58, .48], [.88, .1, .14], accent);
    add("Storefront sign", "box", [0, .72, .4], [.48, .13, .05], white);
  }

  restaurant(ctx, shell) {
    const { add, palette: { wood } } = ctx;
    for (const x of [-.25, .25]) add("Restaurant patio table", "cylinder", [x, .12, .5], [.19, .035, .19], wood);
  }

  bank(ctx, shell) {
    const { add, palette: { gold } } = ctx;
    for (const x of [-.25, .25]) add("Bank column", "cylinder", [x, .37, .42], [.075, .58, .075], gold);
  }

  hotel(ctx, shell) {
    const { add, accent } = ctx;
    add("Hotel sign", "box", [.43, .82, .1], [.08, .48, .14], accent);
  }
}

/** Community arch plus youth-center / worship extras. */
export class CommunityServicesModel extends CatalogModel {
  static categories = ["community_services"];
  static variants = { youth_center: "youthCenter", place_of_worship: "placeOfWorship" };

  addCommon(ctx, shell) {
    const { add, palette: { white, gold } } = ctx;
    add("Community arch", "box", [0, .77, .39], [.68, .08, .08], gold);
    for (const x of [-.3, .3]) add("Community arch column", "box", [x, .45, .39], [.08, .56, .08], white);
  }

  youthCenter(ctx, shell) {
    const { add, palette: { dark, white, blue } } = ctx;
    add("Youth center court", "box", [0, .08, -.3], [.78, .025, .3], blue);
    add("Youth center hoop", "box", [.28, .37, -.3], [.06, .52, .06], dark);
    add("Youth center backboard", "box", [.28, .63, -.3], [.22, .16, .035], white);
  }

  placeOfWorship(ctx, shell) {
    const { add, palette: { gold } } = ctx;
    add("Community worship dome", "sphere", [0, .93, -.04], [.4, .3, .4], gold);
  }
}

/** Shield sign and security camera. */
export class PublicSafetyModel extends CatalogModel {
  static categories = ["public_safety"];

  addCommon(ctx, shell) {
    const { add, palette: { dark, red, blue } } = ctx;
    const { height } = shell;
    add("Safety shield sign", "box", [0, .1 + height + .14, 0], [.28, .3, .08], red);
    add("Security camera", "box", [.34, .78, .38], [.18, .1, .12], dark);
    add("Security camera lens", "sphere", [.34, .78, .45], [.07, .07, .07], blue);
  }
}

/** Treatment tanks and pipe. */
export class WaterSupplyModel extends CatalogModel {
  static categories = ["water_supply"];
  static low = true;

  addCommon(ctx, shell) {
    const { add, accent, palette: { white, blue } } = ctx;
    add("Water treatment tank", "cylinder", [-.24, .32, -.12], [.34, .5, .34], blue);
    add("Water treatment tank", "cylinder", [.22, .32, -.12], [.34, .5, .34], accent);
    add("Water supply pipe", "cylinder", [0, .58, .28], [.08, .42, .08], white, [90, 0, 0]);
  }
}

/** Basin, recycling bins, wastewater pipe. */
export class SanitationWasteModel extends CatalogModel {
  static categories = ["sanitation_waste"];
  static low = true;
  static variants = { wastewater_plant: "wastewaterPlant" };

  addCommon(ctx, shell) {
    const { add, palette: { leaf, blue } } = ctx;
    add("Wastewater basin", "box", [0, .12, -.28], [.74, .16, .35], blue);
    for (const x of [-.3, 0, .3]) add("Recycling bins", "box", [x, .21, .35], [.2, .28, .2], leaf);
  }

  wastewaterPlant(ctx, shell) {
    const { add, palette: { dark } } = ctx;
    add("Wastewater pipe", "cylinder", [.3, .5, -.12], [.1, .58, .1], dark);
  }
}

/** Cooling tower, exhaust and stack. */
export class EnergyUtilitiesModel extends CatalogModel {
  static categories = ["energy_utilities"];
  static low = true;

  addCommon(ctx, shell) {
    const { add, palette: { stone, dark, white } } = ctx;
    add("Power station cooling tower", "cylinder", [.25, .43, -.18], [.38, .78, .38], stone);
    add("Power station exhaust", "cylinder", [.25, .87, -.18], [.42, .12, .42], white);
    add("Power station stack", "cylinder", [-.24, .92, .1], [.16, 1.1, .16], dark);
  }
}

/** Columns plus city hall / post office / courthouse extras. */
export class CivicGovernanceModel extends CatalogModel {
  static categories = ["civic_governance"];
  static variants = { city_hall: "cityHall", post_office: "postOffice", courthouse: "courthouse" };

  addCommon(ctx, shell) {
    const { add, palette: { white } } = ctx;
    for (const x of [-.28, 0, .28]) add("Civic column", "cylinder", [x, .42, .42], [.07, .68, .07], white);
  }

  cityHall(ctx, shell) {
    const { add, accent, palette: { gold } } = ctx;
    add("City hall clock tower", "box", [0, .92, -.2], [.2, .66, .2], accent);
    add("City hall clock", "cylinder", [0, 1.28, -.08], [.18, .18, .18], gold);
  }

  postOffice(ctx, shell) {
    const { add, palette: { white, red } } = ctx;
    add("Post office box", "box", [.32, .28, .42], [.14, .28, .12], red);
    add("Post office flag", "box", [.39, .42, .42], [.08, .08, .025], white);
  }

  courthouse(ctx, shell) {
    const { add, palette: { white } } = ctx;
    add("Courthouse pediment", "cone", [0, .95, .4], [.62, .24, .25], white);
  }
}

/** Antenna, dish and fiber-hub windows. */
export class DigitalConnectivityModel extends CatalogModel {
  static categories = ["digital_connectivity"];

  isTall() { return true; }

  addCommon(ctx, shell) {
    const { add, palette: { dark, glass, blue } } = ctx;
    const { height } = shell;
    add("Network antenna", "cylinder", [.25, .1 + height + .28, -.2], [.045, .58, .045], dark);
    add("Network antenna dish", "sphere", [.25, .1 + height + .5, -.2], [.2, .1, .2], blue);
    for (const z of [-.22, 0, .22]) add("Fiber hub window", "box", [z, .48, .4], [.12, .12, .035], glass);
  }
}

/** Ponds, channels, pumping stations, levees. */
export class FloodProtectionModel extends CatalogModel {
  static categories = ["flood_protection"];
  static low = true;
  static variants = { retention_pond: "retentionPond", drainage_channel: "drainageChannel", flood_pumping_station: "pumpingStation" };

  addDefault(ctx, shell) {
    const { add, accent, palette: { dark } } = ctx;
    add("Flood defense levee", "box", [0, .22, -.3], [.96, .28, .2], accent);
    add("Flood barrier", "box", [0, .34, -.3], [.92, .08, .12], dark);
  }

  retentionPond(ctx, shell) {
    const { add, accent, palette: { blue } } = ctx;
    add("Flood retention basin", "box", [0, .1, 0], [.92, .1, .8], blue);
    add("Retention pond bank", "box", [0, .16, .43], [.96, .12, .08], accent);
  }

  drainageChannel(ctx, shell) {
    const { add, palette: { stone, blue } } = ctx;
    add("Drainage channel", "box", [0, .08, 0], [.94, .08, .25], blue);
    for (const z of [-.34, .34]) add("Drainage bank", "box", [0, .12, z], [.96, .12, .12], stone);
  }

  pumpingStation(ctx, shell) {
    const { add, palette: { white, blue } } = ctx;
    add("Flood pump", "cylinder", [0, .42, .34], [.28, .55, .28], blue);
    add("Flood pump pipe", "cylinder", [.25, .45, 0], [.08, .5, .08], white, [0, 0, 90]);
  }
}

/** Green roof plus cooling center / shelter / warning station. */
export class ClimateAdaptationModel extends CatalogModel {
  static categories = ["climate_adaptation"];
  static variants = { cooling_center: "coolingCenter", climate_shelter: "climateShelter", early_warning_station: "earlyWarningStation" };

  addCommon(ctx, shell) {
    const { add, palette: { leaf } } = ctx;
    const { height } = shell;
    add("Climate green roof", "box", [0, .2 + height, 0], [.72, .08, .68], leaf);
  }

  coolingCenter(ctx, shell) {
    const { add, palette: { blue } } = ctx;
    const { height } = shell;
    for (const x of [-.22, .22]) add("Cooling center fan", "cylinder", [x, .1 + height + .16, 0], [.2, .06, .2], blue);
  }

  climateShelter(ctx, shell) {
    const { add, palette: { leaf } } = ctx;
    add("Climate shelter canopy", "box", [0, .6, .02], [.96, .08, .78], leaf);
  }

  earlyWarningStation(ctx, shell) {
    const { add, palette: { dark, red } } = ctx;
    const { height } = shell;
    add("Climate warning mast", "cylinder", [.28, .1 + height + .38, -.2], [.045, .72, .045], dark);
    add("Climate warning beacon", "sphere", [.28, .1 + height + .76, -.2], [.16, .16, .16], red);
  }
}

export const CATALOG_CATEGORY_MODELS = [
  HousingModel, IndustryLogisticsModel, LocalBusinessModel, CommunityServicesModel,
  PublicSafetyModel, WaterSupplyModel, SanitationWasteModel, EnergyUtilitiesModel,
  CivicGovernanceModel, DigitalConnectivityModel, FloodProtectionModel, ClimateAdaptationModel
];
