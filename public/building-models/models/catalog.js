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
  static variants = {
    warehouse: "warehouse",
    distribution_center: "distributionCenter",
    workshop: "workshop",
    repair_workshop: "repairWorkshop",
    cold_storage: "coldStorage"
  };

  build(ctx) {
    const variant = BuildingModel.pick(IndustryLogisticsModel.variants, ctx.type);
    if (!variant) throw new Error(`Unknown industrial building type: ${ctx.type}`);
    this[variant](ctx);
  }

  coldStorage(ctx) {
    const { add, palette: { dark, white, blue } } = ctx;
    const insulation = ctx.mat("cold-storage-panel", "#c5e7ee", { gloss: 58 });
    add("Cold storage foundation", "box", [0, .055, 0], [.96, .11, .92], dark);
    add("Cold storage facility", "box", [0, .34, -.08], [.76, .5, .62], white);
    add("Cold storage roof", "box", [0, .61, -.08], [.86, .08, .72], blue);
    add("Cold storage insulated wall panel", "box", [0, .37, .255], [.69, .42, .035], insulation);
    for (const x of [-.25, .25]) {
      add("Cold storage roll-up door", "box", [x, .25, .29], [.18, .3, .035], dark);
      add("Cold storage compressor", "box", [x, .7, -.2], [.18, .14, .2], white);
      add("Cold storage cooling fan", "cylinder", [x, .72, -.085], [.09, .08, .025], blue, [90, 0, 0]);
    }
  }

  warehouse(ctx) {
    const { add, accent, palette: { dark, stone, white } } = ctx;
    const metal = ctx.mat("warehouse-metal", "#94a3a8", { metalness: .2, gloss: 55 });
    add("Warehouse concrete yard", "box", [0, .045, 0], [.98, .07, .94], stone);
    add("Warehouse storage hall", "box", [0, .32, -.08], [.78, .48, .68], white);
    add("Warehouse roof", "box", [0, .59, -.08], [.88, .08, .76], accent);
    add("Warehouse roof ridge", "box", [0, .64, -.08], [.1, .06, .72], dark);
    add("Warehouse roll-up door", "box", [0, .3, .27], [.42, .34, .035], metal);
    add("Loading bay", "box", [0, .49, .3], [.48, .045, .05], dark);
    for (const y of [.19, .25, .31, .37, .43]) {
      add("Warehouse door slat", "box", [0, y, .294], [.39, .012, .012], dark);
    }
    add("Warehouse loading dock", "box", [0, .12, .39], [.56, .12, .16], dark);
    for (const x of [-.3, .3]) {
      add("Warehouse pallet", "box", [x, .13, .37], [.2, .06, .15], ctx.palette.wood);
      add("Warehouse pallet cargo", "box", [x, .23, .37], [.17, .14, .13], accent);
      add("Warehouse dock bumper", "box", [x * .72, .19, .31], [.07, .13, .035], dark);
    }
  }

  distributionCenter(ctx) {
    const { add, accent, palette: { dark, glass, stone, white } } = ctx;
    const conveyor = ctx.mat("distribution-conveyor", "#53636a", { metalness: .25, gloss: 60 });
    add("Distribution center apron", "box", [0, .045, 0], [.98, .07, .94], stone);
    add("Distribution sorting hall", "box", [0, .36, -.12], [.9, .56, .62], white);
    add("Distribution center roof", "box", [0, .68, -.12], [.98, .08, .72], accent);
    for (const x of [-.28, 0, .28]) {
      add("Distribution loading shutter", "box", [x, .25, .2], [.19, .29, .035], dark);
      add("Distribution shutter window", "box", [x, .37, .225], [.1, .05, .02], glass);
      add("Distribution dock shelter", "box", [x, .26, .24], [.23, .36, .055], accent);
    }
    add("Distribution parcel conveyor", "box", [0, .16, .43], [.78, .08, .18], conveyor);
    for (const x of [-.29, -.1, .1, .29]) {
      add("Distribution conveyor roller", "cylinder", [x, .205, .43], [.025, .1, .19], dark, [0, 0, 90]);
    }
    for (const x of [-.2, .2]) {
      add("Distribution parcel", "box", [x, .27, .43], [.13, .12, .12], x < 0 ? ctx.palette.gold : accent);
    }
    add("Distribution office tower", "box", [.37, .58, -.32], [.13, .72, .14], stone);
    add("Distribution office glazing", "box", [.37, .72, -.24], [.1, .15, .025], glass);
  }

  workshop(ctx) {
    const { add, accent, palette: { dark, gold, stone, wood } } = ctx;
    const machine = ctx.mat("workshop-machine", "#5b6972", { metalness: .28, gloss: 58 });
    add("Workshop workyard", "box", [0, .045, 0], [.96, .07, .92], stone);
    add("Workshop rear wall", "box", [0, .3, -.29], [.78, .46, .09], dark);
    for (const x of [-.34, .34]) {
      add("Workshop canopy post", "cylinder", [x, .31, .22], [.045, .55, .045], accent);
    }
    add("Workshop canopy", "box", [0, .59, -.01], [.86, .09, .66], accent);
    add("Workshop canopy beam", "box", [0, .52, .26], [.86, .07, .08], dark);
    add("Workshop workbench", "box", [-.19, .18, .22], [.46, .1, .17], wood);
    for (const x of [-.36, -.02]) {
      add("Workshop bench leg", "box", [x, .11, .22], [.045, .14, .14], dark);
    }
    add("Workshop lathe", "cylinder", [.23, .23, -.12], [.12, .3, .12], machine);
    add("Workshop lathe bed", "box", [.23, .16, -.12], [.34, .07, .14], machine);
    add("Workshop lathe chuck", "cylinder", [.23, .25, -.02], [.1, .035, .1], gold, [90, 0, 0]);
    add("Workshop tool cabinet", "box", [-.32, .31, -.12], [.16, .34, .2], accent);
    add("Workshop cabinet handle", "box", [-.32, .32, -.005], [.02, .12, .015], gold);
    add("Workshop extraction vent", "cylinder", [.28, .78, -.18], [.08, .42, .08], dark);
  }

  repairWorkshop(ctx) {
    const { add, accent, palette: { dark, gold, stone, white } } = ctx;
    const vehicle = ctx.mat("repair-workshop-vehicle", "#3d7c8b", { gloss: 55 });
    const warning = ctx.mat("repair-workshop-warning", "#f2b84b");
    add("Repair workshop forecourt", "box", [0, .045, 0], [.98, .07, .94], stone);
    add("Repair workshop garage", "box", [0, .35, -.15], [.84, .54, .58], white);
    add("Repair workshop roof", "box", [0, .65, -.15], [.92, .08, .68], dark);
    add("Repair workshop service bay", "box", [0, .31, .15], [.58, .38, .035], dark);
    for (const x of [-.34, .34]) {
      add("Repair workshop vehicle lift", "box", [x, .39, .19], [.055, .58, .07], accent);
      add("Repair workshop lift arm", "box", [x * .68, .28, .2], [.19, .045, .09], warning);
      add("Repair workshop hazard stripe", "box", [x, .12, .23], [.06, .08, .02], gold);
    }
    add("Repair workshop vehicle chassis", "box", [0, .34, .29], [.4, .12, .22], vehicle);
    add("Repair workshop vehicle cabin", "box", [0, .44, .27], [.22, .1, .16], white);
    for (const x of [-.15, .15]) {
      add("Repair workshop vehicle wheel", "cylinder", [x, .28, .38], [.09, .06, .09], dark, [90, 0, 0]);
    }
    add("Repair workshop service sign", "box", [0, .74, .22], [.42, .13, .05], accent);
    add("Repair workshop service mark", "cylinder", [0, .74, .255], [.07, .025, .07], gold);
  }
}

/** Shops, restaurants, banks, hotels. */
export class LocalBusinessModel extends CatalogModel {
  static categories = ["local_business"];
  static variants = {
    shop: "shop",
    restaurant: "restaurant",
    bank: "bank",
    hotel: "hotel",
    office: "office",
    supermarket: "supermarket"
  };

  build(ctx) {
    const variant = BuildingModel.pick(LocalBusinessModel.variants, ctx.type);
    this[variant ?? "shop"](ctx);
  }

  shop(ctx) {
    const { add, accent, palette: { dark, gold, glass, stone, white, wood } } = ctx;
    add("Shop foundation", "box", [0, .055, 0], [.96, .11, .9], dark);
    add("Shop building", "box", [0, .37, 0], [.82, .54, .76], stone);
    add("Shop flat roof", "box", [0, .67, 0], [.9, .08, .84], accent);
    add("Shop entrance", "box", [0, .26, .4], [.16, .33, .04], wood);
    for (const x of [-.23, .23]) {
      add("Storefront display window", "box", [x, .37, .39], [.24, .26, .035], glass);
      add("Storefront window divider", "box", [x, .37, .418], [.02, .24, .025], dark);
      add("Storefront window sill", "box", [x, .23, .415], [.26, .025, .04], stone);
    }
    add("Storefront entrance step", "box", [0, .085, .46], [.3, .07, .16], stone);
    add("Storefront door handle", "sphere", [.055, .25, .426], [.035, .035, .035], gold);
    add("Storefront awning", "box", [0, .56, .48], [.88, .1, .14], accent);
    for (const x of [-.32, -.16, 0, .16, .32]) {
      add("Storefront awning stripe", "box", [x, .56, .556], [.08, .085, .015], white);
    }
    add("Storefront sign trim", "box", [0, .74, .4], [.58, .17, .06], accent);
    add("Storefront sign", "box", [0, .74, .435], [.48, .11, .02], white);
    add("Storefront sign mark", "box", [-.15, .74, .449], [.055, .055, .012], accent);
    add("Storefront sign lettering", "box", [.055, .74, .449], [.16, .018, .012], dark);
  }

  restaurant(ctx) {
    const { add, palette: { dark, glass, red, stone, white, wood } } = ctx;
    add("Restaurant terrace foundation", "box", [0, .055, 0], [.98, .11, .94], dark);
    add("Restaurant dining room", "box", [0, .36, -.1], [.78, .52, .58], stone);
    add("Restaurant roof", "box", [0, .64, -.1], [.88, .08, .68], red);
    add("Restaurant glazed dining facade", "box", [0, .36, .2], [.62, .34, .035], glass);
    add("Restaurant entrance", "box", [0, .25, .23], [.16, .32, .045], wood);
    add("Restaurant entrance canopy", "box", [0, .55, .31], [.72, .08, .2], red);
    add("Restaurant sign", "box", [0, .74, .2], [.48, .13, .05], white);
    add("Restaurant sign mark", "box", [0, .74, .232], [.09, .07, .02], red);
    for (const x of [-.25, .25]) {
      add("Restaurant patio table", "cylinder", [x, .13, .54], [.19, .035, .19], wood);
      add("Restaurant patio chair", "box", [x, .1, .34], [.14, .07, .12], wood);
      add("Restaurant patio umbrella pole", "cylinder", [x, .3, .54], [.025, .3, .025], dark);
      add("Restaurant patio umbrella", "cone", [x, .47, .54], [.25, .18, .25], red);
    }
  }

  bank(ctx) {
    const { add, palette: { dark, gold, stone, white } } = ctx;
    const facade = ctx.mat("bank-facade", "#c89f8c");
    const marble = ctx.mat("bank-marble", "#f2dfcf");
    const bankGlass = ctx.mat("bank-glass", "#1682b7", { metalness: .2, gloss: 82 });
    const shadow = ctx.mat("bank-shadow", "#785b4b");
    add("Bank foundation", "box", [0, .055, -.02], [.98, .11, .92], dark);
    add("Bank hall", "box", [0, .52, -.04], [.88, .66, .58], facade);
    add("Bank lower plinth", "box", [0, .2, -.025], [.94, .12, .64], marble);
    add("Bank steps", "box", [0, .1, .41], [.92, .09, .16], marble);
    add("Bank upper step", "box", [0, .16, .32], [.74, .07, .16], white);
    add("Bank entrance step", "box", [0, .21, .26], [.48, .045, .12], stone);

    for (const x of [-.41, -.14, .14, .41]) {
      add("Bank column base", "box", [x, .25, .31], [.12, .08, .12], marble);
      add("Bank column", "cylinder", [x, .55, .31], [.075, .58, .075], marble);
      for (const offset of [-.025, .025]) {
        add("Bank column flute", "box", [x + offset, .55, .35], [.012, .49, .012], white);
      }
      add("Bank column capital", "cylinder", [x, .85, .31], [.13, .07, .13], marble);
      add("Bank column abacus", "box", [x, .9, .31], [.16, .045, .14], white);
    }

    for (const x of [-.28, 0, .28]) {
      add("Bank upper window frame", "box", [x, .62, .27], [.17, .27, .04], marble);
      add("Bank upper arched window", "box", [x, .61, .295], [.13, .22, .02], bankGlass);
      add("Bank upper window arch frame", "sphere", [x, .735, .28], [.17, .15, .035], marble);
      add("Bank upper window arch glass", "sphere", [x, .735, .302], [.13, .12, .02], bankGlass);
      add("Bank upper window mullion", "box", [x, .64, .315], [.018, .27, .012], gold);
      add("Bank upper window crossbar", "box", [x, .61, .315], [.13, .018, .012], gold);
    }
    for (const x of [-.28, .28]) {
      add("Bank lower window frame", "box", [x, .34, .27], [.17, .23, .04], marble);
      add("Bank front window", "box", [x, .34, .295], [.13, .18, .02], bankGlass);
      add("Bank lower window mullion", "box", [x, .34, .315], [.018, .18, .012], gold);
      add("Bank lower window crossbar", "box", [x, .34, .315], [.13, .018, .012], gold);
    }

    add("Bank entrance frame", "box", [0, .38, .29], [.21, .37, .045], marble);
    add("Bank entrance", "box", [0, .36, .32], [.15, .32, .025], dark);
    add("Bank entrance glass", "box", [0, .4, .34], [.11, .19, .015], bankGlass);
    add("Bank entrance handle", "sphere", [.045, .35, .35], [.025, .035, .025], gold);
    add("Bank entablature", "box", [0, .94, .29], [.97, .09, .2], marble);
    add("Bank frieze shadow", "box", [0, .895, .32], [.9, .025, .08], shadow);
    for (let i = -4; i <= 4; i++) {
      add("Bank frieze detail", "sphere", [i * .095, .91, .37], [.055, .055, .035], gold);
    }
    add("Bank pediment", "box", [0, 1.02, .29], [.82, .12, .18], marble);
    add("Bank pediment left rake", "box", [-.21, 1.1, .34], [.56, .065, .08], marble, [0, 0, 25]);
    add("Bank pediment right rake", "box", [.21, 1.1, .34], [.56, .065, .08], marble, [0, 0, -25]);
    add("Bank pediment inset", "box", [0, 1.065, .37], [.36, .095, .025], facade);
    add("Bank seal", "cylinder", [0, 1.09, .395], [.1, .025, .1], gold, [90, 0, 0]);
    add("Bank nameplate", "box", [0, 1.0, .4], [.32, .055, .025], shadow);
    for (const x of [-.09, -.03, .03, .09]) {
      add("Bank nameplate lettering", "box", [x, 1.0, .417], [.012, .025, .008], gold);
    }
    add("Bank roof", "box", [0, .98, -.04], [.96, .07, .68], white);

    add("Bank ATM", "box", [.42, .3, .08], [.1, .26, .12], dark);
    add("Bank ATM display", "box", [.42, .35, .15], [.065, .065, .015], bankGlass);
    add("Bank ATM keypad", "box", [.42, .25, .15], [.06, .06, .015], gold);
  }

  hotel(ctx) {
    const { add, accent, palette: { dark, glass, stone, white, wood } } = ctx;
    add("Hotel foundation", "box", [0, .055, -.02], [.96, .11, .9], dark);
    add("Hotel tower", "box", [0, .72, -.08], [.66, 1.18, .6], stone);
    add("Hotel rooftop", "box", [0, 1.34, -.08], [.74, .08, .68], accent);
    for (let floor = 0; floor < 4; floor++) {
      for (const x of [-.2, .2]) {
        add("Hotel guest-room window", "box", [x, .39 + floor * .25, .23], [.13, .15, .035], glass);
      }
    }
    add("Hotel lobby canopy", "box", [0, .45, .31], [.44, .08, .2], accent);
    add("Hotel entrance", "box", [0, .25, .25], [.18, .32, .04], wood);
    add("Hotel sign", "box", [.41, .83, .08], [.08, .46, .14], accent);
    add("Hotel sign marker", "box", [.41, .83, .155], [.035, .08, .02], white);
  }

  office(ctx) {
    const { add, accent, palette: { dark, glass, stone, white } } = ctx;
    const towerGlass = ctx.mat("office-tower-glass", "#3c91b0", { metalness: .25, gloss: 78 });
    const towerHighlight = ctx.mat("office-tower-highlight", "#a7dce8", { metalness: .16, gloss: 85 });
    const towerFrame = ctx.mat("office-tower-frame", "#334b5b", { metalness: .3, gloss: 65 });
    add("Office foundation", "box", [0, .055, -.02], [.98, .11, .94], dark);
    add("Office podium", "box", [0, .27, -.04], [.86, .36, .78], stone);
    add("Office podium glass lobby", "box", [0, .28, .36], [.7, .23, .035], glass);
    add("Office lobby", "box", [0, .22, .39], [.18, .27, .025], dark);
    add("Office lobby canopy", "box", [0, .43, .39], [.46, .06, .16], accent);
    add("Office plaza steps", "box", [0, .12, .43], [.62, .07, .16], white);
    add("Office tower", "box", [0, .91, -.08], [.48, 1.02, .48], towerGlass);
    add("Office west tower wing", "box", [-.29, .75, -.08], [.19, .68, .43], glass);
    add("Office east tower wing", "box", [.29, .67, -.08], [.17, .52, .39], towerGlass);
    add("Office tower setback", "box", [0, 1.64, -.1], [.4, .48, .41], towerGlass);
    add("Office upper tower setback", "box", [0, 2.09, -.12], [.32, .42, .34], towerGlass);
    add("Office stepped crown", "box", [0, 2.34, -.12], [.27, .12, .29], accent);
    add("Office crown cap", "box", [0, 2.42, -.12], [.21, .05, .23], towerFrame);
    add("Office tower spire", "cylinder", [0, 2.92, -.12], [.035, .96, .035], towerFrame);
    add("Office spire beacon", "sphere", [0, 3.41, -.12], [.065, .065, .065], towerHighlight);

    for (let floor = 0; floor < 7; floor++) {
      const y = .49 + floor * .13;
      add("Office floor band", "box", [0, y, .17], [.46, .018, .018], towerFrame);
      for (const x of [-.15, 0, .15]) {
        add("Office floor window", "box", [x, y + .045, .184], [.075, .065, .018],
          floor % 2 ? towerHighlight : white);
      }
    }
    for (const [bottom, floors, width, depth, front] of [
      [1.43, 3, .38, .41, .11],
      [1.91, 3, .3, .34, .05]
    ]) {
      for (let floor = 0; floor < floors; floor++) {
        const y = bottom + .07 + floor * .13;
        add("Office floor band", "box", [0, y, front], [width * .94, .016, .018], towerFrame);
        for (const x of [-width * .28, 0, width * .28]) {
          add("Office floor window", "box", [x, y + .04, front + .014],
            [width * .24, .06, .016], floor % 2 ? towerHighlight : white);
        }
      }
      for (const x of [-width * .34, width * .34]) {
        add("Office facade mullion", "box", [x, bottom + floors * .065, front + .012],
          [.014, floors * .13, .018], towerFrame);
      }
    }
    for (const x of [-.34, .34]) {
      add("Office lower wing window", "box", [x, .71, .15], [.095, .1, .018], towerHighlight);
      add("Office lower wing window", "box", [x, .91, .15], [.095, .1, .018], white);
    }
    add("Office tower vertical fin", "box", [.22, .9, -.08], [.025, .96, .45], towerFrame);
    add("Office rooftop mechanical penthouse", "box", [.1, 2.36, -.12], [.08, .14, .12], dark);
  }

  supermarket(ctx) {
    const { add, accent, palette: { dark, glass, stone, white, wood } } = ctx;
    add("Supermarket foundation", "box", [0, .055, 0], [.98, .11, .94], dark);
    add("Supermarket store", "box", [0, .33, -.08], [.88, .5, .7], stone);
    add("Supermarket roof band", "box", [0, .6, -.08], [.96, .08, .78], accent);
    add("Supermarket front glazing", "box", [0, .31, .29], [.6, .32, .035], glass);
    add("Supermarket entrance", "box", [0, .24, .32], [.17, .3, .045], wood);
    add("Supermarket sign", "box", [0, .69, .25], [.58, .13, .05], white);
    add("Supermarket entrance canopy", "box", [0, .51, .37], [.48, .07, .16], accent);
    add("Supermarket cart basket", "box", [-.36, .25, .52], [.17, .12, .12], glass);
    add("Supermarket cart frame", "box", [-.36, .17, .52], [.025, .2, .025], dark);
    add("Supermarket cart handle", "box", [-.36, .34, .58], [.13, .025, .025], dark);
    for (const x of [-.42, -.3]) {
      add("Supermarket cart wheel", "sphere", [x, .13, .53], [.045, .045, .045], dark);
    }
  }
}

/** Community arch plus youth-center / worship extras. */
export class CommunityServicesModel extends CatalogModel {
  static categories = ["community_services"];
  static variants = {
    youth_center: "youthCenter",
    place_of_worship: "placeOfWorship",
    social_welfare_office: "socialWelfareOffice",
    senior_center: "seniorCenter",
    volunteer_hub: "volunteerHub"
  };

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

  socialWelfareOffice(ctx) {
    const { add, palette: { stone, wood, gold, white } } = ctx;
    add("Social welfare office accessible ramp", "box", [0, .1, .42], [.46, .045, .2], stone, [0, 0, -6]);
    add("Social welfare office service counter", "box", [0, .22, .37], [.46, .16, .08], wood);
    add("Social welfare office notice board", "box", [0, .73, .22], [.42, .2, .035], gold);
    for (const x of [-.13, 0, .13]) {
      add("Social welfare office notice", "box", [x, .73, .245], [.07, .12, .012], white);
    }
  }

  seniorCenter(ctx) {
    const { add, palette: { stone, wood, leaf, gold, dark } } = ctx;
    add("Senior center covered patio", "box", [0, .57, .38], [.78, .07, .2], wood);
    for (const x of [-.32, .32]) {
      add("Senior center patio post", "cylinder", [x, .34, .4], [.035, .46, .035], dark);
    }
    add("Senior center ramp", "box", [0, .1, .46], [.5, .045, .18], stone);
    add("Senior center garden", "box", [.34, .08, -.35], [.22, .025, .22], leaf);
    add("Senior center garden bench", "box", [-.31, .18, -.34], [.25, .045, .1], wood);
    for (const x of [-.4, .4]) {
      add("Senior center handrail", "cylinder", [x, .18, .46], [.022, .22, .022], dark);
    }
    add("Senior center sign", "box", [0, .83, .05], [.3, .12, .035], gold);
  }

  volunteerHub(ctx) {
    const { add, palette: { wood, gold, blue, white, dark } } = ctx;
    for (const x of [-.3, 0, .3]) {
      add("Volunteer aid supply crate", "box", [x, .16, .4], [.2, .2, .18], x === 0 ? gold : wood);
      add("Volunteer aid crate label", "box", [x, .18, .495], [.09, .05, .015], white);
    }
    add("Volunteer aid hub loading shelf", "box", [0, .38, -.34], [.62, .05, .24], dark);
    add("Volunteer aid van", "box", [.04, .17, -.32], [.48, .22, .26], blue);
    add("Volunteer aid van cab", "box", [.17, .29, -.32], [.2, .15, .25], white);
    add("Volunteer aid van stripe", "box", [.04, .2, -.18], [.28, .035, .015], gold);
    for (const x of [-.11, .19]) {
      add("Volunteer aid van wheel", "cylinder", [x, .1, -.24], [.11, .08, .11], dark, [0, 0, 90]);
    }
  }
}

/** Public safety facilities with purpose-specific features. */
export class PublicSafetyModel extends CatalogModel {
  static categories = ["public_safety"];
  static variants = {
    police_station: "policeStation",
    security_center: "securityCenter",
    safety_training_center: "safetyTrainingCenter",
    neighborhood_watch: "neighborhoodWatch",
    traffic_control_center: "trafficControlCenter"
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

  neighborhoodWatch(ctx) {
      const { add, palette: { wood, white, dark, blue, gold } } = ctx;
      add("Neighborhood watch post platform", "box", [0, .05, 0], [.78, .1, .72], wood);
      add("Neighborhood watch shelter", "box", [0, .34, -.1], [.56, .48, .48], white);
      add("Neighborhood watch shelter roof", "box", [0, .6, -.1], [.68, .08, .58], blue);
      add("Neighborhood watch counter", "box", [0, .23, .18], [.4, .14, .08], wood);
      add("Neighborhood watch notice board", "box", [0, .45, .16], [.38, .2, .04], white);
      add("Neighborhood watch camera pole", "cylinder", [.32, .55, -.25], [.03, .8, .03], dark);
      add("Neighborhood watch camera", "box", [.32, .96, -.15], [.16, .1, .18], dark);
      add("Neighborhood watch camera lens", "sphere", [.32, .96, -.05], [.06, .06, .04], gold);
      add("Neighborhood watch entry light", "sphere", [-.3, .58, .16], [.09, .09, .09], gold);
    }

    trafficControlCenter(ctx) {
      const { add, palette: { dark, stone, glass, blue, red, gold, leaf, white } } = ctx;
      add("Traffic control center foundation", "box", [0, .055, 0], [.96, .11, .92], dark);
      add("Traffic control center building", "box", [0, .34, -.08], [.76, .5, .62], stone);
      add("Traffic control center roof", "box", [0, .61, -.08], [.86, .08, .72], blue);
      add("Traffic control center entrance", "box", [0, .23, .25], [.16, .28, .035], dark);
      add("Traffic control center operations screen", "box", [0, .48, .255], [.42, .23, .025], dark);
      for (const x of [-.12, 0, .12]) {
        add("Traffic control center display", "box", [x, .49, .275], [.06, .14, .012], glass);
      }
      add("Traffic signal mast", "cylinder", [.38, .48, -.28], [.035, .82, .035], dark);
      add("Traffic signal housing", "box", [.38, .76, -.22], [.14, .34, .1], dark);
      for (const [y, color] of [[.85, red], [.76, gold], [.67, leaf]]) {
        add("Traffic signal lamp", "sphere", [.38, y, -.16], [.055, .055, .035], color);
      }
      add("Traffic control center antenna", "cylinder", [-.3, .93, -.28], [.025, .5, .025], white);
  }
}

/** Treatment tanks and pipe. */
export class WaterSupplyModel extends CatalogModel {
  static categories = ["water_supply"];
  static low = true;
  static variants = {
    water_plant: "waterPlant",
    rainwater_harvesting: "rainwaterHarvesting",
    desalination_plant: "desalinationPlant",
    water_reservoir: "waterReservoir",
    water_pumping_station: "waterPumpingStation"
  };

  build(ctx) {
    const variant = BuildingModel.pick(WaterSupplyModel.variants, ctx.type);
    if (variant) {
      this[variant](ctx);
      return;
    }
    super.build(ctx);
  }

  addCommon(ctx, shell) {
    const { add, accent, palette: { white, blue } } = ctx;
    add("Water treatment tank", "cylinder", [-.24, .29, -.12], [.3, .44, .3], blue);
    add("Water treatment tank", "cylinder", [.22, .29, -.12], [.3, .44, .3], accent);
    add("Water treatment tank lid", "cylinder", [-.24, .52, -.12], [.31, .035, .31], white);
    add("Water treatment tank lid", "cylinder", [.22, .52, -.12], [.31, .035, .31], white);
    add("Water supply pipe", "cylinder", [0, .56, .28], [.055, .38, .055], white, [90, 0, 0]);
  }

  waterPlant(ctx) {
    const { add, palette: { dark, stone, wood, glass, white, blue, gold } } = ctx;
    const water = ctx.mat("water-plant-clean-water", "#38a9c1", { gloss: 86, metalness: .12 });
    const pipe = ctx.mat("water-plant-pipe", "#dce9e6", { metalness: .16, gloss: 70 });
    add("Water treatment plant foundation", "box", [0, .05, 0], [.98, .1, .94], stone);
    add("Water treatment plant intake channel", "box", [0, .11, .38], [.9, .06, .16], water);
    add("Water treatment plant process hall", "box", [0, .34, -.29], [.52, .48, .4], white);
    add("Water treatment plant roof", "box", [0, .6, -.29], [.6, .08, .48], blue);
    add("Water treatment plant clerestory", "box", [0, .49, -.075], [.4, .14, .025], glass);
    add("Water treatment plant entrance", "box", [0, .23, -.075], [.14, .3, .035], wood);

    for (const x of [-.3, .3]) {
      add("Water treatment clarifier tank", "cylinder", [x, .19, .12], [.27, .23, .27], dark);
      add("Water treatment clarifier water", "cylinder", [x, .315, .12], [.235, .025, .235], water);
      add("Water treatment clarifier rail", "torus", [x, .33, .12], [.26, .018, .26], white);
      add("Water treatment clarifier bridge", "box", [x, .35, .12], [.035, .025, .42], gold);
      add("Water treatment clarifier mixer", "cylinder", [x, .39, .12], [.035, .09, .035], pipe);
    }
    add("Water treatment manifold", "cylinder", [0, .3, -.08], [.045, .72, .045], pipe, [0, 0, 90]);
    add("Water treatment outlet pipe", "cylinder", [0, .24, .34], [.045, .38, .045], pipe, [90, 0, 0]);
    add("Water treatment control valve", "torus", [0, .24, .47], [.09, .09, .022], gold, [90, 0, 0]);
    add("Water treatment water drop sign", "sphere", [0, .73, -.13], [.08, .11, .04], water);
  }

  rainwaterHarvesting(ctx) {
    const { add, palette: { dark, stone, wood, glass, white, blue, leaf, gold } } = ctx;
    const water = ctx.mat("rainwater-harvesting-water", "#38a9c1", { gloss: 86 });
    add("Rainwater harvesting foundation", "box", [0, .05, 0], [.96, .1, .9], stone);
    add("Rainwater harvesting house", "box", [0, .33, -.19], [.58, .46, .42], white);
    add("Rainwater harvesting roof", "cone", [0, .62, -.19], [.72, .24, .58], dark, [0, 45, 0]);
    add("Rainwater harvesting roof panel", "box", [0, .67, .1], [.64, .035, .16], blue, [0, 0, -25]);
    add("Rainwater harvesting gutter", "cylinder", [0, .54, .08], [.035, .7, .035], gold, [0, 0, 90]);
    for (const x of [-.31, .31]) {
      add("Rainwater harvesting downspout", "cylinder", [x, .3, .08], [.035, .48, .035], gold);
      add("Rainwater harvesting cistern", "cylinder", [x, .22, .34], [.19, .34, .19], blue);
      add("Rainwater harvesting cistern lid", "cylinder", [x, .4, .34], [.2, .035, .2], white);
      add("Rainwater harvesting water level", "box", [x, .19, .438], [.12, .12, .018], water);
      add("Rainwater harvesting tap", "cylinder", [x, .17, .46], [.025, .1, .025], gold, [90, 0, 0]);
    }
    add("Rainwater harvesting filter", "box", [0, .2, .25], [.16, .2, .14], stone);
    add("Rainwater harvesting filter screen", "box", [0, .22, .325], [.09, .08, .018], dark);
    add("Rainwater harvesting garden", "box", [0, .09, -.43], [.58, .04, .16], leaf);
  }

  desalinationPlant(ctx) {
    const { add, palette: { dark, stone, wood, glass, white, blue, gold } } = ctx;
    const seawater = ctx.mat("desalination-seawater", "#2489aa", { gloss: 88, metalness: .1 });
    const cleanWater = ctx.mat("desalination-clean-water", "#56c3d0", { gloss: 88 });
    const membrane = ctx.mat("desalination-membrane", "#d5e0dc", { metalness: .18 });
    add("Desalination plant foundation", "box", [0, .05, 0], [.98, .1, .94], stone);
    add("Desalination plant seawater intake", "box", [0, .1, .38], [.96, .04, .18], seawater);
    add("Desalination plant process hall", "box", [0, .34, -.25], [.55, .48, .46], white);
    add("Desalination plant roof", "box", [0, .6, -.25], [.63, .08, .54], blue);
    add("Desalination plant glazed control room", "box", [0, .45, -.005], [.37, .18, .025], glass);
    add("Desalination plant service door", "box", [0, .23, .0], [.14, .3, .035], wood);
    for (const x of [-.28, 0, .28]) {
      add("Desalination reverse osmosis vessel", "cylinder", [x, .27, .23], [.12, .38, .12], membrane, [90, 0, 0]);
      add("Desalination vessel end cap", "cylinder", [x, .27, .43], [.13, .045, .13], gold, [90, 0, 0]);
      add("Desalination pressure gauge", "cylinder", [x, .49, .15], [.055, .055, .025], white, [90, 0, 0]);
    }
    add("Desalination seawater manifold", "cylinder", [0, .2, .02], [.045, .72, .045], blue, [0, 0, 90]);
    add("Desalination clean water outlet", "cylinder", [0, .2, .44], [.04, .62, .04], cleanWater, [90, 0, 0]);
    add("Desalination product water tank", "cylinder", [0, .19, -.44], [.25, .28, .25], cleanWater);
    add("Desalination product tank lid", "cylinder", [0, .34, -.44], [.26, .035, .26], white);
    add("Desalination solar panel", "box", [.3, .18, -.4], [.28, .045, .2], blue, [18, 0, 0]);
  }

  waterReservoir(ctx) {
    const { add, accent, palette: { stone, dark, blue, white, gold, leaf, red } } = ctx;
    const water = ctx.mat("reservoir-water", "#2f9fbd", { gloss: 85, metalness: .1 });
    add("Water reservoir foundation", "box", [0, .045, 0], [.98, .09, .94], dark);
    add("Water reservoir basin", "box", [0, .105, -.04], [.72, .035, .62], water);
    for (const z of [-.39, .31]) {
      add("Water reservoir embankment", "box", [0, .16, z], [.94, .17, .12], stone);
    }
    for (const x of [-.41, .41]) {
      add("Water reservoir embankment", "box", [x, .16, -.04], [.12, .17, .62], stone);
    }
    add("Water reservoir dam wall", "box", [0, .3, .31], [.86, .38, .1], dark);
    for (const x of [-.31, -.1, .1, .31]) {
      add("Water reservoir dam buttress", "box", [x, .27, .24], [.075, .32, .16], stone);
    }
    add("Water reservoir spillway", "box", [0, .17, .39], [.27, .07, .16], white, [0, 0, 15]);
    add("Water reservoir spillway water", "box", [0, .12, .46], [.18, .025, .16], water);
    add("Water reservoir level tower", "cylinder", [-.3, .38, -.12], [.08, .55, .08], accent);
    add("Water reservoir gauge", "box", [-.3, .51, -.065], [.12, .14, .025], white);
    add("Water reservoir gauge needle", "box", [-.3, .51, -.045], [.065, .012, .012], red);
    add("Water reservoir service hut", "box", [.3, .2, -.28], [.2, .3, .22], white);
    add("Water reservoir service hut roof", "cone", [.3, .37, -.28], [.26, .1, .26], dark);
    add("Water reservoir tree", "sphere", [-.34, .29, -.3], [.2, .28, .2], leaf);
  }

  waterPumpingStation(ctx) {
    const { add, accent, palette: { dark, stone, blue, white, gold, glass } } = ctx;
    add("Water pumping station foundation", "box", [0, .055, 0], [.96, .11, .92], dark);
    add("Water pumping station pump hall", "box", [0, .34, -.22], [.54, .5, .48], stone);
    add("Water pumping station roof", "box", [0, .61, -.22], [.62, .08, .56], accent);
    add("Water pumping station front window", "box", [0, .39, .025], [.36, .2, .025], glass);
    add("Water pumping station entrance", "box", [0, .23, .05], [.14, .29, .035], dark);
    for (const x of [-.29, 0, .29]) {
      add("Water pumping station pump", "cylinder", [x, .23, .31], [.13, .2, .13], blue);
      add("Water pumping station motor", "box", [x, .23, .2], [.14, .15, .12], gold);
      add("Water pumping station riser pipe", "cylinder", [x, .41, .16], [.04, .36, .04], white, [90, 0, 0]);
      add("Water pumping station valve", "torus", [x, .43, .34], [.075, .075, .02], gold, [90, 0, 0]);
      add("Water pumping station pressure gauge", "cylinder", [x, .51, .12], [.055, .055, .025], white, [90, 0, 0]);
    }
    add("Water pumping station header pipe", "cylinder", [0, .53, .2], [.05, .68, .05], blue, [0, 0, 90]);
    add("Water pumping station outlet pipe", "cylinder", [0, .2, .41], [.05, .68, .05], blue, [90, 0, 0]);
    add("Water pumping station control panel", "box", [.34, .26, -.05], [.12, .28, .17], dark);
    add("Water pumping station control screen", "box", [.34, .32, .04], [.08, .1, .02], glass);
  }
}

/** Basin, recycling bins, wastewater pipe. */
export class SanitationWasteModel extends CatalogModel {
  static categories = ["sanitation_waste"];
  static low = true;
  static variants = {
    wastewater_plant: "wastewaterPlant",
    composting_facility: "compostingFacility",
    hazardous_waste_facility: "hazardousWasteFacility",
    waste_transfer_station: "wasteTransferStation"
  };

  addCommon(ctx, shell) {
    const { add, palette: { leaf, blue } } = ctx;
    add("Wastewater basin", "box", [0, .12, -.28], [.74, .16, .35], blue);
    for (const x of [-.3, 0, .3]) add("Recycling bins", "box", [x, .21, .35], [.2, .28, .2], leaf);
  }

  wastewaterPlant(ctx, shell) {
    const { add, palette: { dark } } = ctx;
    add("Wastewater pipe", "cylinder", [.3, .5, -.12], [.1, .58, .1], dark);
  }

  compostingFacility(ctx) {
    const { add, palette: { leaf, wood, stone, dark, gold } } = ctx;
    add("Composting facility work yard", "box", [0, .045, 0], [.98, .08, .94], stone);
    for (const x of [-.3, 0, .3]) {
      add("Composting facility bay wall", "box", [x, .22, -.18], [.035, .3, .55], wood);
      add("Composting facility compost pile", "cone", [x, .2, -.1], [.22, .25, .28], leaf);
      add("Composting facility bay label", "box", [x, .43, .14], [.16, .07, .025], gold);
    }
    add("Composting facility sorting shed", "box", [0, .31, -.4], [.74, .44, .28], wood);
    add("Composting facility roof", "box", [0, .55, -.4], [.82, .07, .34], dark);
    add("Composting facility aeration pipe", "cylinder", [.35, .55, -.35], [.055, .48, .055], dark);
  }

  hazardousWasteFacility(ctx) {
    const { add, palette: { dark, stone, white, red, gold } } = ctx;
    const safeWall = ctx.mat("hazardous-waste-wall", "#bdc8c9");
    add("Hazardous waste facility foundation", "box", [0, .055, 0], [.96, .11, .92], dark);
    add("Hazardous waste facility building", "box", [0, .34, -.08], [.76, .5, .62], safeWall);
    add("Hazardous waste facility roof", "box", [0, .61, -.08], [.86, .08, .72], dark);
    add("Hazardous waste sealed loading door", "box", [0, .28, .3], [.38, .34, .035], dark);
    for (const x of [-.28, .28]) {
      add("Hazardous waste sealed drum", "cylinder", [x, .18, .43], [.16, .2, .16], gold);
      add("Hazardous waste drum lid", "cylinder", [x, .29, .43], [.17, .025, .17], dark);
      add("Hazardous waste warning marker", "box", [x, .19, .52], [.08, .06, .015], red);
    }
    add("Hazardous waste spill containment", "box", [0, .07, .42], [.78, .04, .2], stone);
    add("Hazardous waste warning post", "cylinder", [.4, .3, -.32], [.025, .5, .025], red);
    add("Hazardous waste warning beacon", "sphere", [.4, .58, -.32], [.08, .08, .08], gold);
    add("Hazardous waste air scrubber", "cylinder", [-.3, .75, -.25], [.1, .32, .1], white);
  }

  wasteTransferStation(ctx) {
    const { add, palette: { stone, dark, white, gold, leaf } } = ctx;
    const conveyor = ctx.mat("waste-transfer-conveyor", "#53636a", { metalness: .2 });
    add("Waste transfer station foundation", "box", [0, .055, 0], [.96, .11, .92], dark);
    add("Waste transfer station building", "box", [0, .34, -.08], [.76, .5, .62], stone);
    add("Waste transfer station roof", "box", [0, .61, -.08], [.86, .08, .72], dark);
    add("Waste transfer station loading bay", "box", [0, .26, .3], [.52, .32, .035], dark);
    add("Waste transfer station conveyor", "box", [0, .22, .42], [.66, .08, .18], conveyor, [0, 0, -12]);
    add("Waste transfer station conveyor support", "box", [0, .13, .42], [.07, .18, .08], dark);
    for (const x of [-.25, .25]) add("Waste transfer station sorting bin", "box", [x, .16, -.35], [.22, .2, .2], leaf);
    add("Waste transfer collection truck", "box", [0, .17, -.05], [.48, .22, .26], white);
    add("Waste transfer truck cab", "box", [.13, .29, -.05], [.2, .15, .25], white);
    add("Waste transfer truck stripe", "box", [.13, .24, .1], [.25, .035, .015], gold);
    for (const x of [-.15, .16]) add("Waste transfer truck wheel", "cylinder", [x, .1, .03], [.11, .08, .11], dark, [0, 0, 90]);
  }
}

/** Cooling tower, exhaust and stack. */
export class EnergyUtilitiesModel extends CatalogModel {
  static categories = ["energy_utilities"];
  static low = true;
  static variants = { battery_storage: "batteryStorage" };

  addCommon(ctx, shell) {
    const { add, palette: { stone, dark, white } } = ctx;
    add("Power station cooling tower", "cylinder", [.25, .43, -.18], [.38, .78, .38], stone);
    add("Power station exhaust", "cylinder", [.25, .87, -.18], [.42, .12, .42], white);
    add("Power station stack", "cylinder", [-.24, .92, .1], [.16, 1.1, .16], dark);
  }

  batteryStorage(ctx) {
    const { add, palette: { dark, stone, white, blue, gold } } = ctx;
    const cell = ctx.mat("grid-battery-cell", "#6eb6c4", { metalness: .18 });
    add("Battery storage foundation", "box", [0, .05, 0], [.96, .1, .9], stone);
    for (const x of [-.31, 0, .31]) {
      add("Battery storage cabinet", "box", [x, .32, -.1], [.22, .48, .48], cell);
      add("Battery storage cabinet door", "box", [x, .32, .15], [.18, .4, .025], white);
      add("Battery storage status light", "sphere", [x, .55, .17], [.04, .04, .025], blue);
      add("Battery storage terminal", "cylinder", [x, .59, -.1], [.055, .1, .055], gold);
    }
    add("Battery storage inverter", "box", [0, .19, .35], [.56, .23, .16], dark);
    add("Battery storage cable tray", "box", [0, .62, -.1], [.82, .045, .12], blue);
  }
}

/** Distinct civic landmarks and public-service buildings. */
export class CivicGovernanceModel extends CatalogModel {
  static categories = ["civic_governance"];
  static variants = {
    city_hall: "cityHall",
    post_office: "postOffice",
    courthouse: "courthouse",
    municipal_service_center: "municipalServiceCenter",
    civil_registry_office: "civilRegistryOffice",
    tax_office: "taxOffice"
  };

  build(ctx) {
    const variant = BuildingModel.pick(CivicGovernanceModel.variants, ctx.type);
    if (!variant) throw new Error(`Unknown civic building type: ${ctx.type}`);
    this[variant](ctx);
  }

  cityHall(ctx) {
    const { add, accent, palette: { dark, gold, stone, white } } = ctx;
    const civicCream = ctx.mat("city-hall-cream", "#eadfc8");
    const civicBlue = ctx.mat("city-hall-blue", "#466a80");
    add("City hall forecourt", "box", [0, .045, 0], [.98, .07, .94], stone);
    add("City hall grand steps", "box", [0, .12, .36], [.76, .09, .24], white);
    add("City hall upper steps", "box", [0, .19, .29], [.62, .07, .16], stone);
    add("City hall main facade", "box", [0, .42, -.08], [.78, .48, .58], civicCream);
    add("City hall roof", "box", [0, .69, -.08], [.88, .08, .68], civicBlue);
    for (const x of [-.3, -.1, .1, .3]) {
      add("City hall portico column", "cylinder", [x, .4, .26], [.055, .47, .055], white);
    }
    add("City hall clock tower", "box", [0, .94, -.18], [.24, .52, .24], civicBlue);
    add("City hall clock", "cylinder", [0, 1.2, -.045], [.17, .17, .17], gold);
    add("City hall cupola", "cone", [0, 1.32, -.18], [.31, .2, .31], dark);
    add("City hall flagpole", "cylinder", [0, 1.52, -.18], [.025, .24, .025], gold);
    add("City hall flag", "box", [.08, 1.59, -.18], [.16, .08, .025], accent);
  }

  postOffice(ctx) {
    const { add, accent, palette: { dark, red, stone, white } } = ctx;
    const postalBlue = ctx.mat("post-office-blue", "#3478b9");
    const postalCream = ctx.mat("post-office-cream", "#f0d7b4");
    const postalRoof = ctx.mat("post-office-red", "#b94c43");
    add("Post office pavement", "box", [0, .045, 0], [.98, .07, .94], stone);
    add("Post office sorting hall", "box", [0, .3, -.1], [.78, .42, .62], postalCream);
    add("Post office gabled roof front", "box", [0, .61, .12], [.94, .09, .48], postalRoof, [34, 0, 0]);
    add("Post office gabled roof back", "box", [0, .61, -.32], [.94, .09, .48], postalRoof, [-34, 0, 0]);
    add("Post office roof ridge", "box", [0, .78, -.1], [.96, .06, .08], postalRoof);
    add("Post office postal band", "box", [0, .43, .22], [.8, .07, .035], red);
    add("Post office front window", "box", [-.21, .3, .22], [.2, .2, .035], postalBlue);
    add("Post office entrance", "box", [.06, .25, .23], [.15, .31, .04], dark);
    add("Post office parcel hatch", "box", [.29, .3, .22], [.16, .22, .04], postalBlue);
    add("Post office box", "box", [.39, .25, .4], [.15, .28, .13], red);
    add("Post office letter slot", "box", [.39, .31, .47], [.08, .025, .015], dark);
    add("Post office collection box flag", "box", [.39, .43, .4], [.08, .035, .025], white);
    add("Post office parcel cart", "box", [-.28, .13, .43], [.22, .1, .13], accent);
    for (const x of [-.36, -.2]) {
      add("Post office cart wheel", "cylinder", [x, .09, .47], [.055, .035, .055], dark, [90, 0, 0]);
    }
  }

  courthouse(ctx) {
    const { add, palette: { dark, gold, stone, white } } = ctx;
    const courthouseStone = ctx.mat("courthouse-stone", "#d4c5a6");
    const courthouseRoof = ctx.mat("courthouse-roof", "#657b88");
    add("Courthouse stone plaza", "box", [0, .045, 0], [.98, .07, .94], stone);
    add("Courthouse broad stair", "box", [0, .12, .35], [.82, .09, .22], white);
    add("Courthouse upper stair", "box", [0, .19, .29], [.68, .07, .14], stone);
    add("Courthouse hearing wing", "box", [0, .4, -.1], [.88, .48, .62], courthouseStone);
    add("Courthouse roof", "box", [0, .67, -.1], [.98, .08, .72], courthouseRoof);
    for (const x of [-.28, .28]) {
      add("Courthouse portico column", "cylinder", [x, .42, .27], [.075, .52, .075], stone);
      add("Courthouse column capital", "box", [x, .69, .27], [.15, .055, .12], gold);
    }
    add("Courthouse pediment", "cone", [0, .79, .29], [.78, .24, .22], white);
    add("Courthouse justice scale upright", "cylinder", [0, .93, .3], [.025, .22, .025], gold);
    add("Courthouse justice scale beam", "box", [0, 1.01, .3], [.31, .025, .025], gold);
    for (const x of [-.13, .13]) {
      add("Courthouse justice scale chain", "cylinder", [x, .94, .3], [.012, .12, .012], dark);
      add("Courthouse justice scale pan", "cylinder", [x, .87, .3], [.1, .025, .1], gold);
    }
  }

  municipalServiceCenter(ctx) {
    const { add, accent, palette: { dark, stone, white } } = ctx;
    const serviceBlue = ctx.mat("municipal-service-blue", "#3478b9");
    const serviceGlass = ctx.mat("municipal-service-glass", "#83c9d6", { metalness: .12, gloss: 80 });
    add("Municipal service plaza", "box", [0, .045, 0], [.98, .07, .94], stone);
    add("Municipal service center", "box", [0, .4, -.1], [.82, .62, .62], serviceGlass);
    add("Municipal service roof", "box", [0, .74, -.1], [.92, .08, .72], accent);
    add("Municipal service canopy", "box", [0, .47, .31], [.76, .08, .22], serviceBlue);
    add("Municipal service entrance", "box", [0, .28, .23], [.18, .34, .04], dark);
    for (const x of [-.3, -.1, .1, .3]) {
      add("Municipal service counter", "box", [x, .34, .24], [.12, .18, .025], white);
      add("Municipal service window", "box", [x, .51, .22], [.14, .1, .025], serviceBlue);
    }
    add("Municipal service information sign", "box", [0, .86, -.05], [.42, .16, .06], white);
    add("Municipal service sign stripe", "box", [0, .86, -.015], [.27, .025, .015], serviceBlue);
    add("Municipal service access ramp", "box", [.34, .11, .38], [.16, .07, .24], stone, [0, 0, -8]);
    add("Municipal service ramp rail", "box", [.34, .2, .38], [.025, .18, .24], dark, [0, 0, -8]);
  }

  civilRegistryOffice(ctx) {
    const { add, accent, palette: { dark, gold, stone, white } } = ctx;
    const archive = ctx.mat("civil-registry-archive", "#9a6b43");
    const registryWall = ctx.mat("civil-registry-wall", "#d2b88e");
    const registryRoof = ctx.mat("civil-registry-roof", "#52786e");
    add("Civil registry foundation", "box", [0, .045, 0], [.94, .07, .9], dark);
    add("Civil registry office", "box", [0, .32, -.06], [.72, .46, .64], registryWall);
    add("Civil registry roof", "box", [0, .59, -.06], [.82, .08, .72], registryRoof);
    add("Civil registry entrance", "box", [0, .24, .28], [.16, .3, .04], dark);
    for (const x of [-.25, .25]) {
      add("Civil registry window", "box", [x, .34, .27], [.18, .2, .035], white);
      add("Civil registry window divider", "box", [x, .34, .295], [.02, .2, .02], dark);
    }
    add("Civil registry archive shelf", "box", [-.28, .28, -.16], [.18, .34, .22], archive);
    for (const y of [.2, .29, .38]) {
      add("Civil registry file drawer", "box", [-.28, y, -.035], [.15, .06, .025], gold);
    }
    add("Civil registry document emblem", "box", [0, .75, .16], [.3, .2, .045], white);
    add("Civil registry document fold", "box", [.08, .79, .19], [.08, .04, .015], accent);
    for (const y of [.72, .76]) {
      add("Civil registry document lines", "box", [-.025, y, .19], [.12, .012, .015], archive);
    }
  }

  taxOffice(ctx) {
    const { add, palette: { stone, white, gold, dark, blue } } = ctx;
    const taxFacade = ctx.mat("tax-office-facade", "#b4cbd0");
    const taxGlass = ctx.mat("tax-office-glass", "#39758a", { metalness: .12, gloss: 76 });
    const taxRoof = ctx.mat("tax-office-roof", "#394f5b");
    add("Tax office foundation", "box", [0, .07, 0], [.96, .14, .88], stone);
    add("Tax office facade", "box", [0, .43, -.08], [.78, .56, .62], taxFacade);
    add("Tax office roof", "box", [0, .74, -.08], [.88, .08, .72], taxRoof);
    for (const x of [-.27, .27]) {
      for (const y of [.36, .55]) {
        add("Tax office glazed bay", "box", [x, y, .24], [.18, .14, .035], taxGlass);
      }
    }
    add("Tax office entrance", "box", [0, .25, .27], [.2, .34, .04], dark);
    add("Tax office public counter", "box", [0, .2, .4], [.48, .16, .08], blue);
    add("Tax office service window", "box", [0, .37, .4], [.44, .18, .025], taxGlass);
    add("Tax office roof ledger", "box", [0, .86, -.08], [.32, .22, .045], white);
    add("Tax office ledger line", "box", [0, .87, -.05], [.2, .025, .015], gold);
    add("Tax office coin emblem", "cylinder", [0, 1.04, -.04], [.12, .045, .12], gold, [90, 0, 0]);
    for (const x of [-.24, .24]) add("Tax office queue rail", "cylinder", [x, .19, .49], [.025, .27, .025], dark);
    add("Tax office queue barrier", "box", [0, .32, .49], [.48, .025, .025], gold);
  }
}

/** Antenna, dish and fiber-hub windows. */
export class DigitalConnectivityModel extends CatalogModel {
  static categories = ["digital_connectivity"];
  static variants = { telecom_tower: "telecomTower" };

  isTall() { return true; }

  addCommon(ctx, shell) {
    const { add, palette: { dark, glass, blue } } = ctx;
    const { height } = shell;
    add("Network antenna", "cylinder", [.25, .1 + height + .28, -.2], [.045, .58, .045], dark);
    add("Network antenna dish", "sphere", [.25, .1 + height + .5, -.2], [.2, .1, .2], blue);
    for (const z of [-.22, 0, .22]) add("Fiber hub window", "box", [z, .48, .4], [.12, .12, .035], glass);
  }

  telecomTower(ctx) {
    const { add, accent, palette: { dark, stone, blue, white } } = ctx;
    add("Telecom tower foundation", "box", [0, .05, 0], [.54, .1, .54], stone);
    for (const y of [.25, .62, .99]) {
      add("Telecom tower mast section", "box", [0, y, 0], [.13, .34, .13], dark);
      for (const x of [-.12, .12]) {
        add("Telecom tower cross brace", "box", [x, y, 0], [.025, .27, .025], white, [0, 0, x < 0 ? 35 : -35]);
      }
    }
    for (const y of [.45, .82, 1.18]) {
      add("Telecom tower antenna panel", "box", [0, y, .12], [.3, .16, .035], accent);
      add("Telecom tower antenna panel", "box", [0, y, -.12], [.3, .16, .035], accent);
    }
    add("Telecom tower microwave dish", "sphere", [.22, .84, -.12], [.22, .16, .1], blue);
    add("Telecom tower beacon", "sphere", [0, 1.28, 0], [.1, .1, .1], white);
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
    flood_pumping_station: "pumpingStation",
    seawall: "seawall"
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

  seawall(ctx) {
    const { add, palette: { stone, dark, gold, blue } } = ctx;
    add("Seawall coastal foundation", "box", [0, .045, 0], [.98, .09, .94], stone);
    add("Seawall retaining wall", "box", [0, .31, -.34], [.94, .48, .16], dark);
    add("Seawall coping", "box", [0, .57, -.34], [.98, .06, .2], stone);
    for (const x of [-.34, -.12, .12, .34]) {
      add("Seawall buttress", "box", [x, .24, -.25], [.12, .34, .18], stone);
      add("Seawall warning stripe", "box", [x, .59, -.23], [.08, .02, .035], gold);
    }
    add("Seawall wave breakwater", "box", [0, .12, .36], [.84, .12, .18], blue, [0, 0, 8]);
    for (const x of [-.32, 0, .32]) add("Seawall wave breaker block", "cone", [x, .17, .38], [.14, .18, .14], stone);
  }
}

/** Distinct climate-adaptation facilities and rooftop vegetation. */
export class ClimateAdaptationModel extends CatalogModel {
  static categories = ["climate_adaptation"];
  static variants = {
    cooling_center: "coolingCenter",
    green_roof: "greenRoof",
    climate_shelter: "climateShelter",
    early_warning_station: "earlyWarningStation",
    mangrove_buffer: "mangroveBuffer",
    air_monitoring_station: "airMonitoringStation"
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

  mangroveBuffer(ctx) {
    const { add, palette: { blue, stone, leaf, trunk, dark } } = ctx;
    const water = ctx.mat("mangrove-tidal-water", "#328fa8", { gloss: 80 });
    add("Mangrove buffer tidal water", "box", [0, .045, -.32], [.98, .04, .28], water);
    add("Mangrove buffer mud bank", "box", [0, .07, .12], [.96, .08, .54], stone);
    for (const [x, z] of [[-.32, -.02], [0, .2], [.32, -.02]]) {
      add("Mangrove trunk", "cylinder", [x, .32, z], [.07, .56, .07], trunk);
      for (const dx of [-.1, 0, .1]) {
        add("Mangrove prop root", "cylinder", [x + dx, .16, z + .08], [.025, .3, .025], trunk, [0, 0, dx * 35]);
      }
      add("Mangrove canopy", "sphere", [x, .67, z], [.34, .32, .32], leaf);
    }
    add("Mangrove buffer marsh grass", "box", [0, .16, .4], [.78, .08, .08], leaf);
    add("Mangrove buffer shoreline stone", "box", [0, .1, -.13], [.96, .08, .08], dark);
    add("Mangrove buffer water marker", "box", [0, .13, -.31], [.04, .08, .04], blue);
  }

  airMonitoringStation(ctx) {
    const { add, palette: { stone, dark, white, blue, gold } } = ctx;
    add("Air monitoring station foundation", "box", [0, .055, 0], [.96, .11, .92], stone);
    add("Air monitoring station building", "box", [0, .34, -.08], [.76, .5, .62], white);
    add("Air monitoring station roof", "box", [0, .61, -.08], [.86, .08, .72], blue);
    add("Air monitoring station mast", "cylinder", [.32, .62, -.2], [.035, 1.1, .035], dark);
    add("Air monitoring station sensor housing", "box", [.32, 1.16, -.2], [.22, .18, .2], white);
    add("Air monitoring station inlet", "cylinder", [.32, 1.28, -.08], [.06, .1, .06], gold);
    add("Air monitoring station wind vane", "box", [.32, 1.34, -.2], [.32, .025, .025], dark);
    add("Air monitoring station solar panel", "box", [-.24, .72, -.18], [.36, .05, .28], blue, [18, 0, 0]);
    add("Air monitoring station display", "box", [0, .36, .27], [.22, .16, .025], dark);
    add("Air monitoring station warning light", "sphere", [-.32, .75, -.25], [.08, .08, .08], gold);
  }
}

export const CATALOG_CATEGORY_MODELS = [
  HousingModel, IndustryLogisticsModel, LocalBusinessModel, CommunityServicesModel,
  PublicSafetyModel, WaterSupplyModel, SanitationWasteModel, EnergyUtilitiesModel,
  CivicGovernanceModel, DigitalConnectivityModel, FloodProtectionModel, ClimateAdaptationModel
];
