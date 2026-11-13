import { BuildingModel } from "../BuildingModel.js";
/** public transit building models. */
export class PublicTransitModel extends BuildingModel {
  static categories = ["public_transit"];
  static variants = {
    "bus_station": "busStation",
    "rail_station": "railStation",
    "bicycle_hub": "bicycleHub",
    "metro_station": "metroStation",
    "tram_stop": "tramStop",
    "park_and_ride": "parkAndRide"
  };
  build(ctx) {
    const variant = BuildingModel.pick(PublicTransitModel.variants, ctx.type);
    if (!variant) throw new Error("Unknown public transit building type: " + ctx.type);
    this[variant](ctx);
  }

  tramStop(ctx) {
    const { add, accent, palette: { stone, dark, wood, glass, white, blue, gold } } = ctx;
    const rail = ctx.mat("tram-stop-rail", "#44535a", { metalness: .3 });
    const tram = ctx.mat("tram-car", "#3f8fbd", { gloss: 65 });
    add("Tram stop platform", "box", [0, .07, -.25], [.96, .12, .3], stone);
    for (const x of [-.2, .2]) add("Tram stop rail", "box", [x, .11, .22], [.035, .035, .94], rail);
    for (const z of [-.22, .02, .26, .5]) add("Tram stop sleeper", "box", [0, .08, z], [.62, .025, .07], wood);
    add("Tram stop canopy", "box", [0, .61, -.28], [.82, .08, .45], accent);
    for (const x of [-.35, .35]) add("Tram stop canopy post", "cylinder", [x, .35, -.28], [.04, .52, .04], dark);
    add("Tram stop shelter glass", "box", [0, .34, -.48], [.64, .34, .025], glass);
    add("Tram stop bench", "box", [0, .22, -.39], [.4, .06, .1], wood);
    add("Tram stop tram car", "box", [0, .34, .27], [.66, .34, .36], tram);
    add("Tram stop tram windshield", "box", [0, .38, .46], [.28, .16, .025], glass);
    for (const x of [-.22, 0, .22]) add("Tram stop tram window", "box", [x, .39, .085], [.13, .14, .025], glass);
    add("Tram stop destination display", "box", [0, .57, .46], [.22, .055, .025], gold);
    add("Tram stop overhead mast", "cylinder", [.42, .49, .08], [.025, .82, .025], dark);
    add("Tram stop overhead wire", "box", [.18, .9, .18], [.54, .02, .025], blue);
  }

  parkAndRide(ctx) {
    const { add, accent, palette: { stone, dark, wood, glass, white, gold } } = ctx;
    const bus = ctx.mat("park-ride-shuttle", "#d9a83f");
    add("Park and ride lot", "box", [0, .045, 0], [.98, .08, .94], stone);
    for (const x of [-.34, -.12, .12, .34]) {
      add("Park and ride parking stripe", "box", [x, .09, -.1], [.012, .015, .35], white);
    }
    add("Park and ride bus shelter roof", "box", [0, .55, -.34], [.78, .07, .3], accent);
    for (const x of [-.32, .32]) add("Park and ride shelter post", "cylinder", [x, .3, -.34], [.035, .48, .035], dark);
    add("Park and ride shelter panel", "box", [0, .31, -.49], [.56, .28, .02], glass);
    add("Park and ride bench", "box", [0, .2, -.41], [.38, .06, .1], wood);
    add("Park and ride shuttle bus", "box", [0, .27, .27], [.68, .3, .34], bus);
    add("Park and ride bus windshield", "box", [0, .36, .445], [.34, .12, .025], glass);
    add("Park and ride route sign", "box", [0, .64, .02], [.3, .12, .035], gold);
  }

  busStation(ctx) {
    const { type, x, y } = ctx;
    const { stone, dark, wood, glass, white, red, gold, blue, accent } = ctx.materials;
    const add = ctx.add;
    const bus = ctx.mat("bus-station-vehicle", "#3c87bf");
    add("Bus station platform", "box", [0, .08, .05], [.96, .12, .86], stone);
    add("Bus station shelter", "box", [0, .52, -.19], [.82, .08, .5], accent);
    for (const x of [-.36, .36]) {
      add("Bus station shelter support", "box", [x, .32, -.19], [.045, .42, .045], dark);
    }
    add("Bus station glass panel", "box", [0, .34, -.4], [.68, .34, .025], glass);
    add("Bus station bench", "box", [0, .22, -.31], [.42, .07, .12], wood);
    add("Bus station sign", "box", [0, .73, .13], [.34, .14, .045], white);
    add("Bus station route display", "box", [0, .74, .158], [.19, .075, .018], blue);
    add("Bus station stop pole", "cylinder", [.4, .36, .12], [.035, .56, .035], dark);
    add("Bus station stop flag", "box", [.4, .65, .12], [.13, .14, .035], gold);
    add("Bus station bus body", "box", [0, .26, .32], [.72, .34, .36], bus);
    add("Bus station bus windshield", "box", [0, .35, .51], [.48, .15, .025], glass);
    add("Bus station bus door", "box", [.12, .26, .505], [.12, .22, .025], dark);
    add("Bus station bus destination sign", "box", [0, .44, .515], [.2, .045, .02], gold);
    for (const x of [-.25, .25]) {
      add("Bus station bus headlight", "sphere", [x, .2, .515], [.055, .045, .025], white);
    }
    for (const x of [-.25, .25]) {
      add("Bus station bus window", "box", [x, .35, .13], [.16, .13, .025], glass);
      add("Bus station bus wheel", "cylinder", [x, .11, .38], [.14, .12, .14], dark, [0, 0, 90]);
    }
  }

  railStation(ctx) {
    const { type, x, y } = ctx;
    const { stone, dark, wood, glass, white, red, gold, blue, accent } = ctx.materials;
    const add = ctx.add;
    const rail = ctx.mat("rail-station-track", "#38434a", { metalness: .3, gloss: 76 });
    const train = ctx.mat("rail-station-train", "#dce8ee", { gloss: 64 });
    add("Rail station platform", "box", [0, .08, -.28], [.98, .12, .28], stone);
    add("Rail station tactile platform edge", "box", [0, .15, -.11], [.94, .025, .045], gold);
    add("Rail station canopy", "box", [0, .6, -.28], [.9, .08, .38], accent);
    for (const x of [-.38, .38]) {
      add("Rail station canopy support", "cylinder", [x, .34, -.28], [.045, .5, .045], dark);
    }
    for (const x of [-.26, .26]) {
      add("Rail station track", "box", [x, .1, .27], [.035, .03, .94], rail);
    }
    for (const z of [-.26, -.02, .22, .46]) {
      add("Rail station sleeper", "box", [0, .08, z], [.72, .025, .08], wood);
    }
    add("Rail station train carriage", "box", [0, .33, .28], [.58, .38, .34], train);
    add("Rail station train roof", "box", [0, .54, .28], [.62, .06, .38], blue);
    add("Rail station train windshield", "box", [0, .38, .46], [.28, .16, .025], glass);
    add("Rail station train front", "cone", [0, .29, .48], [.48, .3, .15], train, [90, 0, 0]);
    add("Rail station train headlight", "sphere", [0, .24, .565], [.07, .05, .025], gold);
    add("Rail station platform stairs", "box", [-.34, .17, -.44], [.18, .16, .2], white);
    add("Rail station ticket kiosk", "box", [.34, .25, -.31], [.16, .32, .16], blue);
    add("Rail station kiosk screen", "box", [.34, .34, -.22], [.1, .1, .025], glass);
    add("Rail station clock", "cylinder", [0, .79, -.27], [.16, .16, .035], gold, [90, 0, 0]);
    for (const x of [-.2, 0, .2]) {
      add("Rail station train window", "box", [x, .39, .105], [.12, .14, .025], glass);
    }
    add("Rail station sign", "box", [0, .76, -.28], [.38, .14, .045], white);
  }

  bicycleHub(ctx) {
    const { type, x, y } = ctx;
    const { stone, dark, wood, glass, white, red, gold, blue, accent } = ctx.materials;
    const add = ctx.add;
    const bike = ctx.mat("bicycle-hub-frame", "#2976b7", { metalness: .2, gloss: 68 });
    add("Bicycle hub plaza", "box", [0, .055, 0], [.98, .11, .94], stone);
    add("Bicycle hub shelter roof", "box", [0, .62, -.16], [.86, .08, .58], accent);
    for (const x of [-.37, .37]) {
      add("Bicycle hub shelter post", "cylinder", [x, .34, -.16], [.045, .55, .045], dark);
    }
    const addBicycle = (x, z) => {
      add("Bicycle wheel", "torus", [x - .13, .2, z], [.13, .13, .035], dark, [90, 0, 0]);
      add("Bicycle wheel", "torus", [x + .13, .2, z], [.13, .13, .035], dark, [90, 0, 0]);
      add("Bicycle frame lower tube", "cylinder", [x, .25, z], [.22, .025, .025], bike, [0, 0, 90]);
      add("Bicycle frame upper tube", "cylinder", [x, .31, z], [.2, .025, .025], bike, [0, 0, -35]);
      add("Bicycle seat post", "cylinder", [x - .03, .33, z], [.09, .02, .02], dark, [0, 0, 25]);
      add("Bicycle handlebar", "box", [x + .15, .36, z], [.12, .025, .025], dark);
    };
    addBicycle(-.2, .27);
    addBicycle(.24, .27);
    add("Bicycle hub repair stand", "box", [0, .31, -.32], [.2, .42, .16], blue);
    add("Bicycle hub sign", "box", [0, .58, -.32], [.24, .11, .035], white);
    add("Bicycle hub repair sign", "box", [0, .58, -.29], [.15, .06, .02], gold);
    for (const x of [-.32, .32]) {
      add("Bicycle hub locking rack", "torus", [x, .19, .08], [.12, .18, .035], dark, [90, 0, 0]);
      add("Bicycle hub charging post", "cylinder", [x, .22, -.35], [.065, .32, .065], blue);
    }
    add("Bicycle hub access ramp", "box", [0, .1, .43], [.58, .035, .18], white);
  }

  metroStation(ctx) {
    const { type, x, y } = ctx;
    const { stone, dark, wood, glass, white, red, gold, blue, accent } = ctx.materials;
    const add = ctx.add;
    add("Metro station plaza", "box", [0, .06, 0], [.98, .12, .94], stone);
    add("Metro entrance stairwell", "box", [0, .14, .12], [.62, .16, .5], dark);
    add("Metro entrance canopy", "box", [0, .52, .12], [.72, .07, .58], accent);
    for (let step = 0; step < 4; step++) {
      add("Metro entrance stair", "box", [0, .19 + step * .035, .28 - step * .12],
        [.46, .035, .12], stone);
    }
    for (const x of [-.34, .34]) {
      add("Metro entrance wall", "box", [x, .28, .12], [.07, .42, .5], white);
      add("Metro handrail", "cylinder", [x * .72, .42, .12], [.035, .48, .035], blue, [90, 0, 0]);
    }
    add("Metro station sign post", "cylinder", [.34, .48, -.28], [.045, .76, .045], dark);
    add("Metro station roundel", "cylinder", [.34, .82, -.28], [.27, .08, .27], red, [90, 0, 0]);
    add("Metro station roundel bar", "box", [.34, .82, -.23], [.32, .06, .035], white);
    add("Metro station ventilation", "box", [-.34, .17, -.34], [.22, .12, .18], dark);
    add("Metro station vent slat", "box", [-.34, .22, -.235], [.17, .025, .025], gold);
    add("Metro train platform", "box", [0, .12, -.34], [.9, .08, .2], stone);
    add("Metro train carriage", "box", [0, .3, -.43], [.72, .3, .32], blue);
    add("Metro train windshield", "box", [0, .33, -.255], [.28, .16, .025], glass);
    add("Metro train headlight", "sphere", [0, .24, -.25], [.07, .055, .025], gold);
    for (const x of [-.24, 0, .24]) {
      add("Metro train window", "box", [x, .34, -.595], [.13, .12, .025], glass);
    }
    add("Metro station platform edge", "box", [0, .17, -.22], [.86, .025, .045], gold);
  }
}