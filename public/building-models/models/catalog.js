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

/** Public safety facilities with purpose-specific features. */
export class PublicSafetyModel extends CatalogModel {
  static categories = ["public_safety"];
  static variants = {
    police_station: "policeStation",
    security_center: "securityCenter",
    safety_training_center: "safetyTrainingCenter"
  };

  build(ctx) {
    const variant = BuildingModel.pick(PublicSafetyModel.variants, ctx.type);
    if (variant) this[variant](ctx);
    else super.build(ctx);
  }

  addCommon(ctx, shell) {
    const { add, palette: { dark, red, blue } } = ctx;
    const { height } = shell;
    add("Safety shield sign", "box", [0, .1 + height + .14, 0], [.28, .3, .08], red);
    add("Security camera", "box", [.34, .78, .38], [.18, .1, .12], dark);
    add("Security camera lens", "sphere", [.34, .78, .45], [.07, .07, .07], blue);
  }

  policeStation(ctx) {
    const { add, palette: { stone, dark, blue, glass, white, red, gold } } = ctx;
    add("Police station forecourt", "box", [0, .04, 0], [.98, .07, .94], stone);
    add("Police station building", "box", [0, .34, -.19], [.78, .54, .48], white);
    add("Police station roof", "box", [0, .64, -.19], [.88, .08, .58], blue);
    add("Police station entrance", "box", [0, .26, .07], [.18, .32, .03], dark);
    for (const x of [-.26, .26]) {
      add("Police station window", "box", [x, .38, .07], [.16, .17, .03], glass);
    }
    add("Police station sign", "box", [0, .55, .08], [.34, .12, .04], blue);
    add("Police station badge", "sphere", [0, .55, .105], [.09, .09, .03], gold);
    add("Police vehicle body", "box", [0, .16, .35], [.55, .16, .22], white);
    add("Police vehicle cabin", "box", [.06, .27, .35], [.28, .12, .2], glass);
    add("Police vehicle stripe", "box", [0, .18, .47], [.5, .04, .025], blue);
    for (const x of [-.2, .2]) {
      add("Police vehicle wheel", "cylinder", [x, .1, .43], [.1, .07, .1], dark, [0, 0, 90]);
    }
    add("Police vehicle blue light", "box", [0, .35, .35], [.08, .05, .09], blue);
    add("Police vehicle red light", "box", [.08, .35, .35], [.08, .05, .09], red);
  }

  securityCenter(ctx) {
    const { add, palette: { stone, dark, blue, glass, white, red } } = ctx;
    add("Security center foundation", "box", [0, .04, 0], [.96, .07, .9], stone);
    add("Security center operations", "box", [0, .34, -.08], [.8, .54, .68], dark);
    add("Security center glazing", "box", [0, .4, .27], [.62, .24, .035], glass);
    add("Security center door", "box", [0, .24, .29], [.16, .3, .035], white);
    add("Security center roof", "box", [0, .64, -.08], [.9, .08, .78], blue);
    add("Security camera mast", "cylinder", [.28, .87, -.16], [.06, .48, .06], dark);
    add("Security camera", "box", [.28, 1.1, -.06], [.22, .12, .26], white);
    add("Security camera lens", "sphere", [.28, 1.1, .08], [.1, .1, .04], dark);
    add("Security center alert beacon", "sphere", [-.28, .74, -.2], [.12, .12, .12], red);
  }

  safetyTrainingCenter(ctx) {
    const { add, palette: { stone, dark, blue, white, gold, red } } = ctx;
    add("Safety training ground", "box", [0, .04, 0], [.98, .07, .94], stone);
    add("Safety training classroom", "box", [0, .3, -.25], [.78, .46, .38], white);
    add("Safety training roof", "box", [0, .56, -.25], [.86, .08, .46], dark);
    add("Safety training entrance", "box", [0, .23, -.05], [.17, .28, .035], blue);
    add("Safety training sign", "box", [0, .47, -.04], [.4, .1, .035], gold);
    for (const x of [-.3, .3]) {
      add("Safety training cone", "cone", [x, .17, .29], [.14, .22, .14], red);
      add("Safety training cone base", "box", [x, .08, .29], [.18, .04, .18], dark);
    }
    for (const z of [.12, .25, .38]) {
      add("Safety training crossing", "box", [0, .085, z], [.33, .015, .06], white);
    }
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
  static variants = {
    flood_barrier: "floodBarrier",
    retention_pond: "retentionPond",
    drainage_channel: "drainageChannel",
    flood_pumping_station: "pumpingStation"
  };

  build(ctx) {
    const variant = BuildingModel.pick(FloodProtectionModel.variants, ctx.type);
    if (variant) this[variant](ctx);
    else super.build(ctx);
  }

  addDefault(ctx, shell) {
    const { add, accent, palette: { dark } } = ctx;
    add("Flood defense levee", "box", [0, .22, -.3], [.96, .28, .2], accent);
    add("Flood barrier", "box", [0, .34, -.3], [.92, .08, .12], dark);
  }

  floodBarrier(ctx) {
    const { add, palette: { stone, dark, gold } } = ctx;
    const direction = ctx.riverDirection() || { dx: 1, dy: 0 };
    const alongZ = Boolean(direction.dx);
    const x = direction.dx * .3, z = direction.dy * .3;
    add("Flood barrier base", "box", [x, .08, z],
      alongZ ? [.25, .14, .96] : [.96, .14, .25], stone);
    add("Flood barrier wall", "box", [x, .31, z],
      alongZ ? [.12, .44, .9] : [.9, .44, .12], dark);
    for (const offset of [-.35, 0, .35]) {
      add("Flood barrier support", "box",
        [x + (alongZ ? 0 : offset), .31, z + (alongZ ? offset : 0)],
        [.18, .48, .18], stone);
    }
    add("Flood barrier warning stripe", "box", [x, .55, z],
      alongZ ? [.14, .035, .9] : [.9, .035, .14], gold);
  }

  retentionPond(ctx) {
    const { add, palette: { blue, stone, leaf } } = ctx;
    add("Retention pond ground", "box", [0, .035, 0], [.98, .06, .94], leaf);
    add("Flood retention basin", "box", [0, .08, 0], [.8, .055, .72], blue);
    for (const z of [-.41, .41]) {
      add("Retention pond bank", "box", [0, .11, z], [.94, .12, .1], stone);
    }
    for (const x of [-.44, .44]) {
      add("Retention pond bank", "box", [x, .11, 0], [.1, .12, .72], stone);
    }
    add("Retention pond outlet", "box", [.4, .11, 0], [.18, .1, .14], stone);
  }

  drainageChannel(ctx) {
    const { add, palette: { stone, blue, dark } } = ctx;
    add("Drainage channel bed", "box", [0, .04, 0], [.96, .07, .65], stone);
    add("Drainage channel", "box", [0, .085, 0], [.96, .04, .4], blue);
    for (const z of [-.29, .29]) {
      add("Drainage bank", "box", [0, .14, z], [.96, .18, .1], stone);
    }
    for (const x of [-.35, 0, .35]) {
      add("Drainage grate", "box", [x, .14, 0], [.035, .04, .4], dark);
    }
  }

  pumpingStation(ctx) {
    const { add, accent, palette: { stone, dark, blue } } = ctx;
    const direction = ctx.riverDirection() || { dx: 1, dy: 0 };
    const x = direction.dx, z = direction.dy;
    add("Pump station foundation", "box", [0, .05, 0], [.96, .08, .9], stone);
    add("Pump station machinery", "box", [-x * .2, .28, -z * .2],
      [.52, .43, .52], accent);
    add("Flood pump", "cylinder", [0, .28, 0], [.25, .38, .25], blue);
    add("Flood pump pipe", "box", [x * .31, .19, z * .31],
      x ? [.55, .12, .12] : [.12, .12, .55], dark);
    add("Flood pump outlet", "box", [x * .52, .13, z * .52],
      x ? [.12, .16, .2] : [.2, .16, .12], blue);
  }
}

/** Distinct climate-adaptation facilities and rooftop vegetation. */
export class ClimateAdaptationModel extends CatalogModel {
  static categories = ["climate_adaptation"];
  static variants = {
    cooling_center: "coolingCenter",
    green_roof: "greenRoof",
    climate_shelter: "climateShelter",
    early_warning_station: "earlyWarningStation"
  };

  build(ctx) {
    const variant = BuildingModel.pick(ClimateAdaptationModel.variants, ctx.type);
    if (variant) this[variant](ctx);
    else super.build(ctx);
  }

  addCommon(ctx, shell) {
    ctx.add("Climate green roof", "box", [0, .2 + shell.height, 0],
      [.72, .08, .68], ctx.palette.leaf);
  }

  coolingCenter(ctx) {
    const { add, palette: { stone, blue, glass, white, dark } } = ctx;
    add("Cooling center plaza", "box", [0, .04, 0], [.96, .07, .94], stone);
    add("Cooling center pavilion", "box", [0, .32, -.08], [.78, .5, .62], white);
    add("Cooling center glazing", "box", [0, .37, .24], [.62, .25, .035], glass);
    add("Cooling center entrance", "box", [0, .25, .27], [.16, .3, .035], dark);
    add("Cooling center roof", "box", [0, .61, -.08], [.9, .08, .74], blue);
    add("Cooling center sign", "box", [0, .69, .25], [.4, .14, .04], white);
    add("Cooling center sign horizontal", "box", [0, .69, .28], [.25, .025, .02], blue);
    add("Cooling center sign vertical", "box", [0, .69, .28], [.025, .11, .02], blue);
    for (const x of [-.22, .22]) {
      add("Cooling center fan", "cylinder", [x, .69, -.13], [.22, .08, .22], dark);
      add("Cooling center fan grille", "box", [x, .735, -.13], [.16, .015, .025], white);
      add("Cooling center fan grille", "box", [x, .735, -.13], [.025, .015, .16], white);
    }
  }

  greenRoof(ctx) {
    const { add, palette: { stone, dark, glass, leaf, trunk } } = ctx;
    add("Green roof foundation", "box", [0, .04, 0], [.96, .07, .94], stone);
    add("Green roof structure", "box", [0, .24, 0], [.82, .36, .76], stone);
    add("Green roof windows", "box", [0, .29, .39], [.6, .15, .035], glass);
    add("Green roof edging", "box", [0, .46, 0], [.9, .08, .84], dark);
    add("Climate green roof", "box", [0, .51, 0], [.8, .06, .74], leaf);
    for (const [x, z] of [[-.25, -.2], [.22, -.2], [-.2, .2], [.24, .18]]) {
      add("Green roof planter", "box", [x, .56, z], [.2, .08, .18], trunk);
      add("Green roof plants", "sphere", [x, .64, z], [.16, .16, .14], leaf);
    }
  }

  climateShelter(ctx) {
    const { add, palette: { stone, dark, white, blue, gold } } = ctx;
    add("Climate shelter platform", "box", [0, .055, 0], [.96, .1, .9], stone);
    add("Climate shelter back wall", "box", [0, .35, -.34], [.8, .5, .08], white);
    for (const x of [-.36, .36]) {
      add("Climate shelter support", "box", [x, .35, .29], [.07, .55, .07], dark);
    }
    add("Climate shelter canopy", "box", [0, .65, 0], [.94, .1, .82], blue);
    add("Climate shelter sign", "box", [0, .71, .42], [.36, .14, .04], white);
    add("Climate shelter sign stripe", "box", [0, .71, .445], [.22, .035, .02], blue);
    for (const x of [-.21, .21]) {
      add("Climate shelter bench", "box", [x, .19, .05], [.3, .1, .24], gold);
      add("Climate shelter bench support", "box", [x, .12, .05], [.08, .12, .18], dark);
    }
  }

  earlyWarningStation(ctx) {
    const { add, palette: { stone, dark, white, red, gold } } = ctx;
    add("Warning station foundation", "box", [0, .04, 0], [.96, .07, .9], stone);
    add("Warning station equipment", "box", [-.2, .24, 0], [.34, .4, .38], white);
    add("Warning station control panel", "box", [-.2, .27, .2], [.22, .18, .025], dark);
    add("Climate warning mast", "cylinder", [.2, .64, -.05], [.07, 1.16, .07], dark);
    add("Warning station crossbar", "box", [.2, 1.05, -.05], [.52, .055, .055], white);
    for (const x of [-.05, .45]) {
      add("Warning station siren", "cone", [x, 1.1, -.05], [.2, .22, .2], gold);
    }
    add("Climate warning beacon", "sphere", [.2, 1.3, -.05], [.18, .18, .18], red);
  }
}

export const CATALOG_CATEGORY_MODELS = [
  HousingModel, IndustryLogisticsModel, LocalBusinessModel, CommunityServicesModel,
  PublicSafetyModel, WaterSupplyModel, SanitationWasteModel, EnergyUtilitiesModel,
  CivicGovernanceModel, DigitalConnectivityModel, FloodProtectionModel, ClimateAdaptationModel
];
