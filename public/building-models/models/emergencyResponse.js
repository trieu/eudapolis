import { BuildingModel } from "../BuildingModel.js";
/** emergency response building models. */
export class EmergencyResponseModel extends BuildingModel {
  static categories = ["emergency_response"];
  static variants = {
    "fire_station": "fireStation",
    "emergency_center": "emergencyCenter",
    "ambulance_depot": "ambulanceDepot",
    "rescue_station": "rescueStation",
    "emergency_supply_depot": "emergencySupplyDepot",
    "hazmat_response_unit": "hazmatResponseUnit"
  };
  build(ctx) {
    const variant = BuildingModel.pick(EmergencyResponseModel.variants, ctx.type);
    if (!variant) throw new Error("Unknown emergency response building type: " + ctx.type);
    this[variant](ctx);
  }

  foundation(ctx, name) {
    ctx.add(name, "box", [0, .055, 0], [.98, .11, .94], ctx.palette.dark);
  }

  fireStation(ctx) {
    const { type, x, y } = ctx;
    const { stone, dark, wood, glass, white, red, gold, blue, accent } = ctx.materials;
    const add = ctx.add;
    this.foundation(ctx, "Fire station apron");
    add("Fire station building", "box", [0, .35, -.15], [.82, .54, .52], red);
    add("Fire station roof", "box", [0, .64, -.15], [.92, .08, .62], dark);
    add("Fire station engine bay", "box", [0, .3, .13], [.43, .39, .035], dark);
    add("Fire station bay lintel", "box", [0, .51, .15], [.5, .055, .045], gold);
    add("Fire station bay divider", "box", [0, .3, .17], [.035, .34, .025], gold);
    add("Fire station watch tower", "box", [.33, .71, -.28], [.2, .86, .2], stone);
    add("Fire station tower window", "box", [.33, .9, -.165], [.12, .14, .025], glass);
    add("Fire station tower roof", "cone", [.33, 1.19, -.28], [.3, .24, .3], red);
    add("Fire station hose tower", "cylinder", [-.34, .64, -.25], [.12, .82, .12], white);
    add("Fire station hose reel", "torus", [-.34, .4, -.17], [.14, .14, .04], red, [90, 0, 0]);
    add("Fire station alarm bell", "sphere", [0, .77, -.15], [.12, .12, .12], gold);
    add("Fire station fire engine", "box", [0, .18, .4], [.5, .23, .22], red);
    add("Fire engine cab", "box", [.16, .29, .4], [.18, .13, .2], white);
    for (const x of [-.16, .2]) {
      add("Fire engine wheel", "cylinder", [x, .1, .47], [.11, .08, .11], dark, [0, 0, 90]);
    }
    add("Fire engine ladder", "box", [-.06, .34, .39], [.36, .035, .08], white);
  }

  emergencyCenter(ctx) {
    const { type, x, y } = ctx;
    const { stone, dark, wood, glass, white, red, gold, blue, accent } = ctx.materials;
    const add = ctx.add;
    this.foundation(ctx, "Emergency response center foundation");
    add("Emergency response center", "box", [0, .36, -.08], [.84, .56, .64], white);
    add("Emergency response center roof", "box", [0, .66, -.08], [.92, .08, .72], accent);
    add("Emergency command window", "box", [0, .43, .25], [.61, .28, .035], glass);
    add("Emergency response center entrance", "box", [0, .25, .29], [.16, .31, .035], dark);
    add("Emergency operations antenna mast", "cylinder", [.34, .83, -.28], [.035, .86, .035], dark);
    add("Emergency operations antenna crossbar", "box", [.34, 1.08, -.28], [.27, .035, .035], red);
    add("Emergency operations satellite dish", "sphere", [-.31, .82, -.28], [.24, .16, .12], blue);
    add("Emergency center alert beacon", "sphere", [0, .82, -.08], [.13, .13, .13], red);
    add("Emergency generator enclosure", "box", [-.32, .19, .32], [.23, .26, .2], dark);
    add("Emergency center generator vent", "box", [-.32, .2, .43], [.15, .12, .025], gold);
  }

  ambulanceDepot(ctx) {
    const { type, x, y } = ctx;
    const { stone, dark, wood, glass, white, red, gold, blue, accent } = ctx.materials;
    const add = ctx.add;
    this.foundation(ctx, "Ambulance depot apron");
    add("Ambulance depot", "box", [0, .34, -.19], [.78, .5, .48], white);
    add("Ambulance depot roof", "box", [0, .61, -.19], [.88, .08, .58], blue);
    add("Ambulance garage bay", "box", [0, .29, .07], [.5, .35, .035], dark);
    add("Ambulance depot lintel", "box", [0, .48, .09], [.56, .045, .035], red);
    add("Ambulance vehicle chassis", "box", [0, .17, .36], [.58, .22, .25], white);
    add("Ambulance vehicle cab", "box", [.18, .3, .36], [.2, .18, .24], white);
    add("Ambulance windshield", "box", [.18, .31, .49], [.14, .12, .025], glass);
    add("Ambulance side window", "box", [-.04, .3, .49], [.16, .11, .025], glass);
    add("Ambulance red stripe", "box", [-.06, .22, .492], [.3, .045, .025], red);
    add("Ambulance medical cross vertical", "box", [-.13, .33, .51], [.045, .14, .025], red);
    add("Ambulance medical cross horizontal", "box", [-.13, .33, .512], [.12, .04, .025], red);
    for (const x of [-.2, .2]) {
      add("Ambulance wheel", "cylinder", [x, .1, .43], [.12, .09, .12], dark, [0, 0, 90]);
    }
    add("Ambulance roof beacon", "sphere", [.16, .41, .36], [.12, .07, .1], red);
    add("Ambulance depot medical cross", "box", [0, .66, .32], [.12, .3, .06], red);
    add("Ambulance depot medical crossbar", "box", [0, .66, .35], [.3, .09, .06], red);
  }

  rescueStation(ctx) {
    const { type, x, y } = ctx;
    const { stone, dark, wood, glass, white, red, gold, blue, accent } = ctx.materials;
    const add = ctx.add;
    this.foundation(ctx, "Rescue station hardstand");
    add("Rescue station", "box", [0, .34, -.2], [.76, .5, .48], stone);
    add("Rescue station roof", "box", [0, .61, -.2], [.86, .08, .58], accent);
    add("Rescue station vehicle bay", "box", [0, .28, .055], [.48, .34, .035], dark);
    add("Rescue station bay frame", "box", [0, .47, .08], [.55, .045, .035], gold);
    add("Rescue lookout tower", "box", [.34, .72, -.28], [.18, .88, .18], white);
    add("Rescue lookout cabin", "box", [.34, 1.13, -.28], [.25, .18, .25], glass);
    add("Rescue lookout roof", "cone", [.34, 1.29, -.28], [.32, .18, .32], red);
    add("Rescue truck", "box", [-.02, .18, .34], [.55, .22, .24], red);
    add("Rescue truck cab", "box", [.17, .29, .34], [.19, .15, .23], white);
    add("Rescue truck windshield", "box", [.17, .3, .465], [.13, .11, .025], glass);
    for (const x of [-.2, .2]) {
      add("Rescue truck wheel", "cylinder", [x, .1, .4], [.12, .09, .12], dark, [0, 0, 90]);
    }
    add("Rescue truck beacon", "sphere", [.17, .39, .34], [.1, .06, .09], gold);
    add("Rescue equipment rack", "box", [-.34, .22, .34], [.14, .28, .2], blue);
  }

  emergencySupplyDepot(ctx) {
    const { type, x, y } = ctx;
    const { stone, dark, wood, glass, white, red, gold, blue, accent } = ctx.materials;
    const add = ctx.add;
    const supplyRed = ctx.mat("emergency-supply-red", "#dc5141");
    this.foundation(ctx, "Emergency supply depot loading apron");
    add("Emergency supply warehouse", "box", [0, .35, -.16], [.82, .54, .52], stone);
    add("Emergency supply warehouse roof", "box", [0, .65, -.16], [.92, .08, .62], accent);
    add("Emergency supply loading bay", "box", [0, .29, .12], [.43, .34, .035], dark);
    add("Emergency supply loading door", "box", [0, .3, .145], [.32, .25, .025], blue);
    for (const x of [-.31, -.12, .12, .31]) {
      add("Emergency supply warehouse window", "box", [x, .43, .105], [.09, .12, .025], glass);
    }
    for (const [x, z, material] of [
      [-.31, .34, gold], [-.08, .34, supplyRed], [.17, .34, blue], [.35, .34, white]
    ]) {
      add("Emergency supply crate", "box", [x, .18, z], [.17, .2, .17], material);
      add("Emergency supply crate strap", "box", [x, .18, z + .088], [.025, .17, .012], dark);
    }
    add("Emergency supply pallet", "box", [0, .08, .35], [.82, .06, .23], wood);
    add("Emergency supply forklift", "box", [.33, .19, -.32], [.2, .2, .18], gold);
    add("Emergency supply forklift mast", "box", [.25, .32, -.2], [.035, .4, .035], dark);
    add("Emergency supply alert beacon", "sphere", [0, .78, -.16], [.1, .1, .1], red);
  }

  hazmatResponseUnit(ctx) {
    const { add, accent, palette: { dark, white, gold, red } } = ctx;
    this.foundation(ctx, "Hazmat response station apron");
    add("Hazmat response station building", "box", [0, .35, -.16], [.82, .54, .52], white);
    add("Hazmat response station roof", "box", [0, .65, -.16], [.92, .08, .62], accent);
    add("Hazmat response vehicle", "box", [0, .19, .4], [.58, .24, .27], gold);
    add("Hazmat response vehicle cab", "box", [.19, .32, .4], [.2, .16, .25], white);
    add("Hazmat response vehicle windshield", "box", [.19, .33, .53], [.14, .11, .025], dark);
    add("Hazmat response vehicle stripe", "box", [-.04, .21, .54], [.28, .045, .02], red);
    for (const x of [-.2, .2]) {
      add("Hazmat response vehicle wheel", "cylinder", [x, .11, .46], [.12, .09, .12], dark, [0, 0, 90]);
    }
    add("Hazmat response equipment locker", "box", [-.3, .22, -.3], [.18, .3, .18], gold);
    add("Hazmat response equipment locker latch", "box", [-.3, .23, -.2], [.04, .1, .02], dark);
    add("Hazmat response station alert beacon", "sphere", [0, .78, -.16], [.1, .1, .1], red);
  }
}