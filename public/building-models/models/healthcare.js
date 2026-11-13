import { BuildingModel } from "../BuildingModel.js";

/** Clinic, hospital, pharmacy, nursing home. */
export class HealthcareModel extends BuildingModel {
  static types = ["clinic"];
  static categories = ["healthcare"];
  static variants = {
    clinic: "clinic",
    hospital: "hospital",
    pharmacy: "pharmacy",
    nursing_home: "nursingHome",
    rehab_center: "rehabCenter",
    mental_health_clinic: "mentalHealthClinic"
  };

  build(ctx) {
    const variant = BuildingModel.pick(HealthcareModel.variants, ctx.type);
    if (!variant) throw new Error(`Unknown healthcare building type: ${ctx.type}`);
    this[variant](ctx);
  }

  medicalCross(ctx, x, y, z, size = 1, material = ctx.palette.red, prefix = "Medical cross") {
    const { add } = ctx;
    add(`${prefix} vertical`, "box", [x, y, z], [.075 * size, .24 * size, .045], material);
    add(`${prefix} horizontal`, "box", [x, y, z + .025], [.22 * size, .065 * size, .045], material);
  }

  clinic(ctx) {
    const { add, palette: { stone, dark, wood, glass, white, red, gold, blue } } = ctx;
    add("Clinic campus foundation", "box", [0, .055, 0], [.98, .11, .94], dark);
    add("Clinic outpatient building", "box", [0, .36, -.12], [.76, .52, .58], white);
    add("Clinic flat roof", "box", [0, .64, -.12], [.86, .08, .68], blue);
    add("Clinic entrance canopy", "box", [0, .49, .24], [.44, .07, .19], red);
    add("Clinic entrance", "box", [0, .25, .28], [.18, .32, .035], wood);
    for (const x of [-.29, -.1, .1, .29]) {
      add("Clinic treatment-room window", "box", [x, .4, .18], [.105, .17, .03], glass);
    }
    add("Clinic medical sign", "box", [0, .76, .08], [.25, .18, .06], white);
    this.medicalCross(ctx, 0, .76, .115, .65, red, "Clinic medical cross");
    add("Clinic accessible ramp", "box", [0, .105, .44], [.4, .045, .18], stone);
    add("Clinic ambulance bay marking", "box", [.31, .12, -.3], [.24, .025, .32], gold);
  }

  hospital(ctx) {
    const { add, palette: { stone, dark, glass, white, red, blue } } = ctx;
    add("Hospital campus foundation", "box", [0, .055, 0], [.98, .11, .94], dark);
    add("Hospital main tower", "box", [0, .76, -.1], [.62, 1.28, .58], white);
    add("Hospital tower roof", "box", [0, 1.43, -.1], [.7, .08, .66], blue);
    add("Hospital east wing", "box", [.34, .35, -.14], [.25, .48, .55], stone);
    add("Hospital east wing roof", "box", [.34, .61, -.14], [.29, .06, .61], white);
    for (let floor = 0; floor < 4; floor++) {
      for (const x of [-.19, .19]) {
        add("Hospital patient-room window", "box", [x, .35 + floor * .27, .2], [.12, .13, .03], glass);
      }
      add("Hospital wing window", "box", [.34, .35 + floor * .1, .145], [.11, .08, .025], glass);
    }
    add("Hospital emergency entrance canopy", "box", [0, .39, .38], [.56, .09, .2], red);
    add("Hospital emergency entrance", "box", [0, .24, .33], [.2, .34, .035], blue);
    add("Hospital rooftop helipad", "cylinder", [0, 1.5, -.1], [.32, .025, .32], dark);
    add("Hospital helipad marking", "cylinder", [0, 1.52, -.1], [.22, .012, .22], white);
    this.medicalCross(ctx, .34, .76, .18, .9, red, "Hospital medical cross");
    add("Hospital ambulance", "box", [-.27, .18, .4], [.34, .22, .25], white);
    add("Hospital ambulance cab", "box", [-.29, .29, .4], [.17, .14, .23], white);
    add("Hospital ambulance beacon", "sphere", [-.29, .38, .4], [.1, .06, .09], red);
  }

  pharmacy(ctx) {
    const { add, accent, palette: { dark, wood, glass, leaf, white, blue } } = ctx;
    add("Pharmacy foundation", "box", [0, .055, 0], [.98, .11, .94], dark);
    add("Pharmacy storefront", "box", [0, .31, -.12], [.76, .44, .62], white);
    add("Pharmacy storefront awning", "box", [0, .57, .25], [.86, .1, .18], accent);
    add("Pharmacy shopfront glass", "box", [0, .34, .2], [.62, .28, .035], glass);
    add("Pharmacy entrance", "box", [0, .23, .25], [.16, .29, .035], wood);
    for (const x of [-.27, -.16, .16, .27]) {
      add("Pharmacy medicine shelf", "box", [x, .35, .15], [.045, .23, .025], dark);
      for (let row = 0; row < 3; row++) {
        add("Pharmacy medicine package", "box", [x, .27 + row * .065, .18],
          [.055, .035, .02], row % 2 ? blue : white);
      }
    }
    add("Pharmacy sign", "box", [0, .73, .22], [.38, .13, .045], white);
    this.medicalCross(ctx, .3, .73, .25, .75, leaf, "Pharmacy green cross");
    add("Pharmacy side window", "box", [.4, .39, -.13], [.025, .2, .23], glass);
  }

  nursingHome(ctx) {
    const { add, accent, palette: { stone, dark, wood, glass, leaf, white, red, gold } } = ctx;
    add("Nursing home campus foundation", "box", [0, .055, 0], [.98, .11, .94], dark);
    add("Nursing home residence wing", "box", [0, .31, -.13], [.76, .44, .54], white);
    add("Nursing home roof", "box", [0, .55, -.13], [.86, .08, .64], accent);
    add("Nursing home sunroom", "box", [0, .28, .28], [.46, .32, .21], glass);
    add("Nursing home sunroom roof", "box", [0, .46, .28], [.54, .06, .26], gold);
    for (const x of [-.28, -.1, .1, .28]) {
      add("Nursing home bedroom window", "box", [x, .36, .15], [.1, .14, .03], glass);
    }
    add("Nursing home entrance", "box", [0, .22, .4], [.16, .26, .035], wood);
    add("Nursing home accessible ramp", "box", [0, .095, .47], [.42, .035, .18], stone, [0, 0, -6]);
    for (const x of [-.32, .32]) {
      add("Nursing home handrail post", "cylinder", [x, .19, .47], [.025, .18, .025], dark);
    }
    add("Nursing home garden", "box", [.3, .08, -.34], [.25, .025, .24], leaf);
    add("Nursing home garden tree trunk", "cylinder", [.3, .22, -.34], [.045, .28, .045], wood);
    add("Nursing home garden tree crown", "sphere", [.3, .4, -.34], [.2, .22, .2], leaf);
    add("Nursing home bench seat", "box", [-.3, .17, -.34], [.24, .045, .1], wood);
    this.medicalCross(ctx, .3, .67, .2, .65, red, "Nursing home care sign");
  }

  rehabCenter(ctx) {
    const { add, palette: { dark, stone, wood, glass, white, red, gold, blue } } = ctx;
    add("Rehabilitation center foundation", "box", [0, .055, 0], [.98, .11, .94], dark);
    add("Rehabilitation center", "box", [0, .36, -.12], [.76, .52, .58], white);
    add("Rehabilitation center roof", "box", [0, .64, -.12], [.86, .08, .68], blue);
    add("Rehabilitation center access ramp", "box", [0, .1, .44], [.48, .05, .2], stone, [0, 0, -8]);
    for (const x of [-.26, .26]) {
      add("Rehabilitation ramp handrail", "cylinder", [x, .2, .44], [.025, .25, .025], dark);
    }
    add("Rehabilitation therapy parallel bar", "cylinder", [-.28, .32, -.3], [.025, .45, .025], gold);
    add("Rehabilitation therapy parallel bar", "cylinder", [.28, .32, -.3], [.025, .45, .025], gold);
    for (const z of [-.45, -.15]) {
      add("Rehabilitation therapy bar support", "cylinder", [0, .18, z], [.035, .32, .035], dark);
    }
    add("Rehabilitation center therapy pool", "box", [.28, .12, .27], [.28, .06, .2], blue);
    add("Rehabilitation center therapy pool rail", "cylinder", [.42, .24, .27], [.025, .24, .025], gold);
    add("Rehabilitation center window", "box", [0, .42, .18], [.48, .16, .025], glass);
    add("Rehabilitation center entrance", "box", [0, .25, .28], [.18, .32, .035], wood);
    this.medicalCross(ctx, 0, .76, .08, .65, red, "Rehabilitation center medical cross");
  }

  mentalHealthClinic(ctx) {
    const { add, addTree, palette: { white, blue, wood, stone, leaf, dark } } = ctx;
    add("Mental health clinic foundation", "box", [0, .055, 0], [.98, .11, .94], dark);
    add("Mental health clinic", "box", [0, .36, -.12], [.76, .52, .58], white);
    add("Mental health clinic roof", "box", [0, .64, -.12], [.86, .08, .68], blue);
    add("Mental health clinic courtyard", "box", [0, .065, -.4], [.78, .04, .2], leaf);
    add("Mental health clinic courtyard path", "box", [0, .09, -.28], [.62, .025, .08], stone);
    for (const x of [-.34, .34]) {
      addTree(x, -.34);
      add("Mental health clinic garden bench", "box", [x * .55, .18, -.35], [.24, .045, .08], wood);
      add("Mental health clinic bench support", "box", [x * .55, .13, -.35], [.025, .1, .06], dark);
    }
    add("Mental health clinic quiet room window", "box", [0, .44, .25], [.26, .18, .025], white);
    add("Mental health clinic wayfinding sign", "box", [.37, .7, .05], [.12, .25, .04], blue);
    add("Mental health clinic entrance", "box", [0, .25, .28], [.18, .32, .035], wood);
  }
}
