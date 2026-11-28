const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const path = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

const root = path.join(__dirname, "..");
const catalog = JSON.parse(readFileSync(path.join(root, "data/seed/catalog.json"), "utf8"));

class Entity {
  constructor(name) { this.name = name; this.children = []; this.enabled = true; this.localPosition = [0, 0, 0]; this.localEulerAngles = [0, 0, 0]; }
  addChild(child) { this.children.push(child); child.parent = this; }
  setPosition(...position) { this.position = position; }
  setLocalPosition(...position) { this.localPosition = position; }
  getLocalPosition() { return { x: this.localPosition[0], y: this.localPosition[1], z: this.localPosition[2] }; }
  setLocalScale(...scale) { this.scale = scale; }
  setLocalEulerAngles(...angles) { this.localEulerAngles = angles; }
  addComponent(type, component) { this[type] = component; }
  findComponents(type) {
    return [...(this[type] ? [this[type]] : []), ...this.children.flatMap(child => child.findComponents(type))];
  }
  destroy() {
    if (this.parent) this.parent.children.splice(this.parent.children.indexOf(this), 1);
  }
}

class Vec3 {
  set(x, y, z) { this.x = x; this.y = y; this.z = z; return this; }
}

class Color {
  fromString() { return this; }
}
class StandardMaterial {
  update() {}
}
class Mesh {
  setPositions() {}
  setNormals() {}
  setUvs() {}
  setIndices() {}
  update() {}
}
class MeshInstance {
  constructor(mesh, material) {
    this.mesh = mesh;
    this.material = material;
  }
}

const pc = {
  Entity, Vec3, Color, StandardMaterial, Mesh, MeshInstance,
  PRIMITIVE_TRIANGLES: 4, BLEND_NORMAL: 1
};
let mobileViewport = false;
const document = { createElement: () => ({
  dataset: {}, classList: { toggle() {}, add() {}, remove() {} },
  setAttribute() {}, append() {}, remove() {}, style: {}, hidden: false
}) };

function loadModule(relativePath, imports = {}) {
  const filename = path.join(root, "public", relativePath);
  const moduleSource = readFileSync(filename, "utf8");
  const exportedNames = [...moduleSource.matchAll(/^export\s+(?:class|function|const|let|var)\s+([A-Za-z_$][\w$]*)/gm)]
    .map(match => match[1]);
  let source = moduleSource
    .replace(/^import \* as ([A-Za-z_$][\w$]*) from "([^"]+)";$/gm,
      (_, name, specifier) => `const ${name} = __imports[${JSON.stringify(specifier)}];`)
    .replace(/^import \{([^}]+)\} from "([^"]+)";$/gm, (_, bindings, specifier) =>
      bindings.split(",").map(binding => {
        const [imported, local = imported] = binding.trim().split(/\s+as\s+/);
        return `const ${local} = __imports[${JSON.stringify(specifier)}].${imported};`;
      }).join("\n"))
    .replace(/^export\s+(?=(?:class|function|const|let|var)\b)/gm, "")
    .replace(/^export\s+default\s+[^;]+;?\s*$/gm, "");
  source += `\nglobalThis.__moduleExports = { ${exportedNames.join(", ")} };`;
  const moduleContext = vm.createContext({
    __imports: imports, pc, document, matchMedia: () => ({ matches: mobileViewport }), setTimeout, clearTimeout
  });
  vm.runInContext(source, moduleContext, { filename });
  return moduleContext.__moduleExports;
}

const palette = loadModule("building-models/palette.js");
const footprints = loadModule("building-models/footprints.js");
const buildingModel = loadModule("building-models/BuildingModel.js", { "./palette.js": palette });
const standaloneModels = loadModule("building-models/models/standalone.js", {
  "../BuildingModel.js": buildingModel,
  "../palette.js": palette
});
const greenFoodModels = loadModule("building-models/models/greenFood.js", { "../BuildingModel.js": buildingModel });
const healthcareModels = loadModule("building-models/models/healthcare.js", { "../BuildingModel.js": buildingModel });
const catalogModels = loadModule("building-models/models/catalog.js", { "../BuildingModel.js": buildingModel });
const worshipModels = loadModule("building-models/models/worship.js", { "../BuildingModel.js": buildingModel });
const emergencyModels = loadModule("building-models/models/emergencyResponse.js", { "../BuildingModel.js": buildingModel });
const educationModels = loadModule("building-models/models/education.js", { "../BuildingModel.js": buildingModel });
const cultureModels = loadModule("building-models/models/cultureRecreation.js", { "../BuildingModel.js": buildingModel });
const transitModels = loadModule("building-models/models/publicTransit.js", { "../BuildingModel.js": buildingModel });
const transportModels = loadModule("building-models/models/transportNetwork.js", { "../BuildingModel.js": buildingModel });
const registry = loadModule("building-models/registry.js", {
  "./models/standalone.js": standaloneModels,
  "./models/greenFood.js": greenFoodModels,
  "./models/healthcare.js": healthcareModels,
  "./models/catalog.js": catalogModels,
  "./models/worship.js": worshipModels,
  "./models/emergencyResponse.js": emergencyModels,
  "./models/education.js": educationModels,
  "./models/cultureRecreation.js": cultureModels,
  "./models/publicTransit.js": transitModels,
  "./models/transportNetwork.js": transportModels
});
const markerLayer = loadModule("building-models/BuildingMarkerLayer.js", { playcanvas: pc });
const renderer = loadModule("building-models/BuildingRenderer.js", {
  playcanvas: pc,
  "./BuildingModel.js": buildingModel,
  "./BuildingMarkerLayer.js": markerLayer,
  "./footprints.js": footprints,
  "./registry.js": registry
});
const walkingPedestrian = loadModule("building-models/walking-pedestrian.js", {
  playcanvas: pc
});
const mapViewModule = loadModule("mapview.js", {
  playcanvas: pc,
  "./building-models/BuildingRenderer.js": renderer,
  "./building-models/walking-pedestrian.js": walkingPedestrian
});

function harness(isMobile = false) {
  mobileViewport = isMobile;
  const map = {};
  const definitions = Object.fromEntries(catalog.buildings.map(building => [building.id, building]));
  const selected = [], inspected = [];
  let running = false;
  const view = new mapViewModule.CityMapView({
    canvas: { setPointerCapture() {} }, buildingMarkersRoot: { replaceChildren() {}, append() {} }, query() {}, translate() {},
    getSelectedBuilding: () => "home", getMap: () => map,
    getBuildingAt: (x, y) => footprints.findBuildingAnchorAt(x, y, map, view.RX),
    getBuildingDefinitions: () => definitions, getRunState: () => running,
    onTileSelected: (x, y) => selected.push([x, y]),
    onBuildingSelected: (x, y, type) => inspected.push([x, y, type])
  });
  mobileViewport = false;
  view.buildingRenderer.batching = false;
  view.setGrid({ width: 15, height: 12, cell_size: 1.18, river: Array(12).fill(7) });
  view.buildingsRoot = new Entity("buildings");
  view.effectsRoot = new Entity("effects");
  view.createMaterial = key => key;
  view.primitives = [];
  view.addScenePrimitive = (parent, name, shape, position, size, material, rotation) => {
    view.primitives.push({ parent, name, shape, position, size, material, rotation });
    const entity = new Entity(name);
    entity.render = {};
    parent.addChild(entity);
    return entity;
  };
  return {
    view, map, selected, inspected,
    context: { BUILDING_CATEGORY_COLORS: palette.BUILDING_CATEGORY_COLORS },
    setRunning: value => { running = value; }
  };
}

test("every catalog building renders and category models have distinct features", () => {
  const { view, context } = harness();
  const categoryIds = catalog.categories.map(category => category.id).sort();
  assert.deepEqual([...new Set(Object.keys(view.getBuildingDefinitions()).map(type =>
    view.getBuildingDefinitions()[type].category).filter((value, index, all) =>
    all.indexOf(value) === index))].sort(), categoryIds);
  assert.deepEqual(Object.keys(context.BUILDING_CATEGORY_COLORS).sort(), categoryIds);
  for (const building of catalog.buildings) {
    view.primitives = [];
    view.buildingRenderer.buildModel(0, 0, building.id);
    assert.ok(view.primitives.length, `${building.id} has no model`);
    for (const primitive of view.primitives) {
      assert.ok(primitive.position.every(Number.isFinite), `${building.id}: invalid position`);
      assert.ok(primitive.size.every(value => Number.isFinite(value) && value > 0), `${building.id}: invalid size`);
    }
  }
  for (const [type, feature] of [
    ["wind_turbine", "Turbine blade"], ["solar_plant", "Solar panel"],
    ["water_tower", "Water tank"], ["community_garden", "Garden path"],
    ["urban_farm", "Garden row"], ["bus_station", "Bus station shelter"],
    ["fire_station", "Fire station engine bay"], ["warehouse", "Loading bay"],
    ["museum", "Museum pediment"], ["solar_rooftop", "Rooftop solar panel"],
    ["electrical_substation", "Transformer"], ["floodplain_park", "Garden path"],
    ["townhouse", "Residential pitched roof"], ["vocational_school", "Vocational workshop garage"],
    ["home", "House roof ridge"], ["data_center", "Data center server rack"]
  ]) {
    view.primitives = [];
    view.buildingRenderer.buildModel(0, 0, type);
    assert.ok(view.primitives.some(item => item.name === feature), `${type}: missing ${feature}`);
  }
});

test("expanded catalog buildings have dedicated geometry", () => {
  const { view } = harness();
  const features = {
    cold_storage: "Cold storage insulated wall panel",
    parking_garage: "Parking garage ramp",
    tram_stop: "Tram stop tram car",
    park_and_ride: "Park and ride shuttle bus",
    riverside_greenway: "Riverside greenway walking path",
    rehab_center: "Rehabilitation therapy parallel bar",
    mental_health_clinic: "Mental health clinic courtyard",
    social_welfare_office: "Social welfare office service counter",
    senior_center: "Senior center covered patio",
    volunteer_hub: "Volunteer aid supply crate",
    stadium: "Stadium football pitch",
    water_reservoir: "Water reservoir basin",
    water_pumping_station: "Water pumping station pump",
    composting_facility: "Composting facility compost pile",
    hazardous_waste_facility: "Hazardous waste sealed loading door",
    waste_transfer_station: "Waste transfer station conveyor",
    battery_storage: "Battery storage cabinet",
    hazmat_response_unit: "Hazmat response vehicle",
    neighborhood_watch: "Neighborhood watch camera",
    traffic_control_center: "Traffic signal housing",
    hydroponic_greenhouse: "Hydroponic greenhouse grow channel",
    food_bank: "Food bank food crate",
    seawall: "Seawall retaining wall",
    mangrove_buffer: "Mangrove prop root",
    air_monitoring_station: "Air monitoring station sensor housing",
    telecom_tower: "Telecom tower antenna panel",
    tax_office: "Tax office entrance column"
  };
  for (const [type, feature] of Object.entries(features)) {
    view.primitives = [];
    view.buildingRenderer.buildModel(0, 0, type);
    assert.ok(view.primitives.some(item => item.name === feature), `${type}: missing ${feature}`);
    for (const primitive of view.primitives) {
      assert.ok(primitive.position.every(Number.isFinite), `${type}: invalid position`);
      assert.ok(primitive.size.every(value => Number.isFinite(value) && value > 0), `${type}: invalid size`);
    }
  }
});

test("multi-level parking garage shows three occupied decks and open sides", () => {
  const { view } = harness();
  view.buildingRenderer.buildModel(0, 0, "parking_garage");
  assert.equal(view.primitives.filter(item => item.name === "Parking garage deck").length, 3);
  assert.equal(view.primitives.filter(item => item.name.endsWith(" body") &&
    item.name.startsWith("Parking garage car ")).length, 6);
  assert.equal(view.primitives.filter(item => item.name.endsWith(" wheel") &&
    item.name.startsWith("Parking garage car ")).length, 24);
  assert.equal(view.primitives.filter(item => item.name === "Parking garage ramp").length, 2);
  assert.ok(view.primitives.some(item => item.name === "Parking garage P sign stem"));
  assert.ok(!view.primitives.some(item => item.name === "Parking garage side wall"));
});

test("stadium renders an oval arcade, continuous seating bowl, marked pitch, goals and lights", () => {
  const { view } = harness();
  view.buildingRenderer.buildModel(0, 0, "stadium");
  for (const feature of [
    "Stadium lower facade segment",
    "Stadium arcade shadow",
    "Stadium arcade arch",
    "Stadium grandstand tread",
    "Stadium seating row",
    "Stadium running track",
    "Stadium pitch mowing stripe",
    "Stadium pitch boundary",
    "Stadium pitch center circle",
    "Stadium goal net",
    "Stadium floodlight bank"
  ]) {
    assert.ok(view.primitives.some(item => item.name === feature), `stadium: missing ${feature}`);
  }
  assert.equal(view.primitives.filter(item => item.name === "Stadium arcade shadow").length, 24);
  assert.equal(view.primitives.filter(item => item.name === "Stadium lower facade segment").length, 24);
  assert.equal(view.primitives.filter(item => item.name === "Stadium seating row").length, 72);
  assert.equal(view.primitives.filter(item => item.name === "Stadium goal net").length, 2);
  assert.equal(view.primitives.filter(item => item.name === "Stadium floodlight mast").length, 4);
  const pitch = view.primitives.find(item => item.name === "Stadium football pitch");
  assert.equal(pitch.material, "stadium-turf");
  assert.equal(view.primitives.filter(item => item.name === "Stadium pitch boundary").length, 4);
  assert.ok(view.primitives.filter(item => item.name === "Stadium pitch boundary")
    .every(item => item.size[1] < .01));
  assert.ok(!view.primitives.some(item => item.name === "Building body"));
  for (const primitive of view.primitives) {
    assert.ok(primitive.position.every(Number.isFinite), `${primitive.name}: invalid position`);
    assert.ok(primitive.size.every(value => Number.isFinite(value) && value > 0),
      `${primitive.name}: invalid size`);
  }
});

test("stadium uses a centered 2x2 world footprint and its label stays centered", () => {
  const { view } = harness();
  const group = view.buildingRenderer.buildModel(3, 4, "stadium");
  assert.deepEqual(group.position, [
    view.gridXToWorld(3) + view.CELL / 2,
    .09,
    view.gridYToWorld(4) + view.CELL / 2
  ]);
  assert.deepEqual(group.scale, [view.CELL * 2, 1, view.CELL * 2]);

  const footprint = footprints.getBuildingFootprint("stadium");
  assert.deepEqual(JSON.parse(JSON.stringify(footprint)), { width: 2, height: 2 });
  assert.deepEqual(JSON.parse(JSON.stringify(footprints.getBuildingFootprintTiles(3, 4, "stadium"))), [
    { x: 3, y: 4 }, { x: 4, y: 4 }, { x: 3, y: 5 }, { x: 4, y: 5 }
  ]);
  assert.deepEqual(JSON.parse(JSON.stringify(footprints.findBuildingAnchorAt(4, 5, { "3,4": "stadium" }))),
    { x: 3, y: 4, type: "stadium" });
  assert.deepEqual(JSON.parse(JSON.stringify(footprints.getBuildingFootprintTiles(4, 3, "port", [5, 5, 5, 5, 5, 5]))), [
    { x: 4, y: 3 }, { x: 4, y: 4 }, { x: 5, y: 3 }, { x: 5, y: 4 }
  ]);
  assert.deepEqual(JSON.parse(JSON.stringify(
    footprints.findBuildingAnchorAt(5, 4, { "4,3": "port" }, [5, 5, 5, 5, 5, 5])
  )), { x: 4, y: 3, type: "port" });
});

test("clean water buildings have purpose-specific treatment and supply features", () => {
  const { view } = harness();
  const features = {
    water_plant: ["Water treatment plant process hall", "Water treatment clarifier tank", "Water treatment outlet pipe"],
    water_tower: ["Water tower leg", "Water tower cross brace", "Water tower access ladder"],
    rainwater_harvesting: ["Rainwater harvesting gutter", "Rainwater harvesting cistern", "Rainwater harvesting filter"],
    desalination_plant: ["Desalination plant seawater intake", "Desalination reverse osmosis vessel", "Desalination product water tank"],
    water_reservoir: ["Water reservoir basin", "Water reservoir dam wall", "Water reservoir spillway water"],
    water_pumping_station: ["Water pumping station pump hall", "Water pumping station pump", "Water pumping station pressure gauge"]
  };
  for (const [type, expectedFeatures] of Object.entries(features)) {
    view.primitives = [];
    view.buildingRenderer.buildModel(0, 0, type);
    for (const feature of expectedFeatures) {
      assert.ok(view.primitives.some(item => item.name === feature), `${type}: missing ${feature}`);
    }
    assert.ok(!view.primitives.some(item => item.name === "Building body"), `${type}: generic body rendered`);
    for (const primitive of view.primitives) {
      assert.ok(primitive.position.every(Number.isFinite), `${type}: invalid position`);
      assert.ok(primitive.size.every(value => Number.isFinite(value) && value > 0),
        `${type}: invalid size`);
    }
  }
});

test("each catalog category has a registered color and a dedicated model feature", () => {
  const { view, context } = harness();
  const categoryFeatures = {
    housing: ["apartment", "Housing balcony"],
    industry_logistics: ["workshop", "Workshop workbench"],
    local_business: ["shop", "Storefront awning"],
    transport_networks: ["airport", "Airport control tower"],
    green_space: ["botanical_garden", "Botanical greenhouse"],
    healthcare: ["hospital", "Hospital main tower"],
    community_services: ["youth_center", "Youth center court"],
    education: ["university", "University bell tower"],
    public_transit: ["rail_station", "Rail station track"],
    emergency_response: ["ambulance_depot", "Ambulance vehicle chassis"],
    public_safety: ["security_center", "Security camera"],
    water_supply: ["water_plant", "Water treatment clarifier tank"],
    sanitation_waste: ["recycling_center", "Recycling bins"],
    energy_utilities: ["power_station", "Power station cooling tower"],
    culture_recreation: ["theater", "Theater marquee"],
    civic_governance: ["city_hall", "City hall clock tower"],
    digital_connectivity: ["broadband_hub", "Network antenna"],
    food_systems: ["grain_silo", "Grain silo"],
    flood_protection: ["retention_pond", "Flood retention basin"],
    climate_adaptation: ["early_warning_station", "Climate warning mast"],
    religion: ["church", "Church cross upright"]
  };
  assert.deepEqual(Object.keys(categoryFeatures).sort(), catalog.categories.map(category => category.id).sort());

  for (const [category, [type, feature]] of Object.entries(categoryFeatures)) {
    assert.ok(context.BUILDING_CATEGORY_COLORS?.[category]);
    view.primitives = [];
    view.buildingRenderer.buildModel(0, 0, type);
    assert.ok(view.primitives.some(item => item.name === feature), `${category}: ${type} missing ${feature}`);
  }
});

test("industry and logistics buildings each render a distinct purpose-built design", () => {
  const { view } = harness();
  const distinctiveFeatures = {
    factory: ["Factory hall", "Chimney"],
    warehouse: ["Warehouse roll-up door", "Warehouse pallet cargo"],
    distribution_center: ["Distribution parcel conveyor", "Distribution loading shutter"],
    workshop: ["Workshop lathe", "Workshop canopy"],
    repair_workshop: ["Repair workshop vehicle lift", "Repair workshop vehicle chassis"],
    cold_storage: ["Cold storage insulated wall panel", "Cold storage cooling fan"]
  };
  const buildings = catalog.buildings.filter(building => building.category === "industry_logistics");
  assert.deepEqual(buildings.map(building => building.id).sort(), Object.keys(distinctiveFeatures).sort());

  for (const building of buildings) {
    view.primitives = [];
    view.buildingRenderer.buildModel(0, 0, building.id);
    for (const feature of distinctiveFeatures[building.id]) {
      assert.ok(view.primitives.some(item => item.name === feature), `${building.id}: missing ${feature}`);
    }
    assert.ok(!view.primitives.some(item => item.name === "Building body"), building.id);
    for (const primitive of view.primitives) {
      assert.ok(primitive.position.every(Number.isFinite), `${building.id}: invalid position`);
      assert.ok(primitive.size.every(value => Number.isFinite(value) && value > 0),
        `${building.id}: invalid size`);
    }
  }
});

test("civic governance buildings each render a distinct public-service design", () => {
  const { view } = harness();
  const distinctiveFeatures = {
    city_hall: ["City hall clock tower", "City hall portico column", "City hall flag"],
    post_office: ["Post office letter slot", "Post office parcel cart", "Post office postal band"],
    courthouse: ["Courthouse justice scale beam", "Courthouse pediment", "Courthouse hearing wing"],
    municipal_service_center: ["Municipal service counter", "Municipal service access ramp"],
    civil_registry_office: ["Civil registry archive shelf", "Civil registry document emblem"],
    tax_office: ["Tax office entrance column", "Tax office public counter", "Tax office document sign"]
  };
  const buildings = catalog.buildings.filter(building => building.category === "civic_governance");
  assert.deepEqual(buildings.map(building => building.id).sort(), Object.keys(distinctiveFeatures).sort());

  for (const building of buildings) {
    view.primitives = [];
    view.buildingRenderer.buildModel(0, 0, building.id);
    for (const feature of distinctiveFeatures[building.id]) {
      assert.ok(view.primitives.some(item => item.name === feature), `${building.id}: missing ${feature}`);
    }
    assert.ok(!view.primitives.some(item => item.name === "Building body"), building.id);
    for (const primitive of view.primitives) {
      assert.ok(primitive.position.every(Number.isFinite), `${building.id}: invalid position`);
      assert.ok(primitive.size.every(value => Number.isFinite(value) && value > 0),
        `${building.id}: invalid size`);
    }
  }
});

test("local business types have distinct storefront, restaurant, and bank architecture", () => {
  const { view } = harness();
  const render = type => {
    view.primitives = [];
    view.buildingRenderer.buildModel(0, 0, type);
    return [...view.primitives];
  };
  const hasFeature = (primitives, feature) => primitives.some(item => item.name === feature);
  const shop = render("shop");
  for (const feature of [
    "Storefront display window",
    "Storefront window divider",
    "Storefront entrance step",
    "Storefront sign mark"
  ]) {
    assert.ok(hasFeature(shop, feature), `shop: missing ${feature}`);
  }
  assert.equal(shop.filter(item => item.name === "Storefront awning stripe").length, 5);

  const restaurant = render("restaurant");
  for (const feature of [
    "Restaurant glazed dining facade",
    "Restaurant entrance canopy",
    "Restaurant patio table",
    "Restaurant patio umbrella"
  ]) {
    assert.ok(hasFeature(restaurant, feature), `restaurant: missing ${feature}`);
  }
  assert.ok(!restaurant.some(item => item.name.startsWith("Bank ")));
  assert.ok(!hasFeature(restaurant, "Storefront awning"));

  const bank = render("bank");
  for (const feature of [
    "Bank pediment",
    "Bank column",
    "Bank seal",
    "Bank ATM display",
    "Bank entablature",
    "Bank nameplate"
  ]) {
    assert.ok(hasFeature(bank, feature), `bank: missing ${feature}`);
  }
  assert.equal(bank.filter(item => item.name === "Bank column").length, 4);
  assert.equal(bank.filter(item => item.name === "Bank upper arched window").length, 3);
  assert.equal(bank.filter(item => item.name === "Bank front window").length, 2);
  assert.equal(bank.filter(item => item.name === "Bank frieze detail").length, 9);
  assert.ok(!bank.some(item => item.name.startsWith("Restaurant ")));
  assert.ok(!hasFeature(bank, "Storefront awning"));

  for (const [type, features] of [
    ["hotel", ["Hotel guest-room window", "Hotel sign marker"]],
    ["supermarket", ["Supermarket front glazing", "Supermarket cart basket", "Supermarket cart wheel"]]
  ]) {
    const primitives = render(type);
    for (const feature of features) {
      assert.ok(hasFeature(primitives, feature), `${type}: missing ${feature}`);
    }
  }

  const office = render("office");
  assert.ok(hasFeature(office, "Office tower spire"));
  assert.ok(hasFeature(office, "Office west tower wing"));
  assert.ok(hasFeature(office, "Office stepped crown"));
  assert.ok(office.filter(item => item.name === "Office floor window").length >= 30);
  assert.ok(Math.max(...office.map(item => item.position[1] + item.size[1] / 2)) > 3.3);

  const market = render("market");
  assert.ok(hasFeature(market, "Market hall glass facade"));
  assert.ok(hasFeature(market, "Market canopy post"));
  assert.ok(hasFeature(market, "Market stall sign"));
  assert.equal(market.filter(item => item.name === "Market produce stall").length, 3);
  assert.equal(market.filter(item => item.name.startsWith("Canopy stripe")).length, 5);
  assert.ok(Math.max(...market.map(item => item.position[1] + item.size[1] / 2)) < 1);
});

test("culture, recreation, and transit catalog items use recognizable dedicated models", () => {
  const { view } = harness();
  const featuredBuildings = {
    culture_recreation: {
      sports_center: "Sports center tower",
      museum: "Museum pediment",
      theater: "Theater marquee",
      art_gallery: "Art gallery skylight",
      swimming_pool: "Swimming pool water",
      stadium: "Stadium football pitch"
    },
    public_transit: {
      bus_station: "Bus station bus body",
      rail_station: "Rail station train carriage",
      bicycle_hub: "Bicycle wheel",
      metro_station: "Metro entrance stair",
      tram_stop: "Tram stop tram car",
      park_and_ride: "Park and ride shuttle bus"
    }
  };
  for (const [category, expectedFeatures] of Object.entries(featuredBuildings)) {
    const buildings = catalog.buildings.filter(building => building.category === category);
    assert.deepEqual(buildings.map(building => building.id).sort(), Object.keys(expectedFeatures).sort());
    for (const building of buildings) {
      view.primitives = [];
      view.buildingRenderer.buildModel(0, 0, building.id);
      assert.ok(view.primitives.some(item => item.name === expectedFeatures[building.id]),
        `${building.id}: missing ${expectedFeatures[building.id]}`);
      assert.ok(!view.primitives.some(item => item.name === "Building body"), building.id);
    }
  }

  view.primitives = [];
  view.buildingRenderer.buildModel(0, 0, "bus_station");
  assert.ok(view.primitives.some(item => item.name === "Bus station route display"));
  assert.ok(view.primitives.some(item => item.name === "Bus station bus headlight"));
  view.primitives = [];
  view.buildingRenderer.buildModel(0, 0, "rail_station");
  assert.ok(view.primitives.some(item => item.name === "Rail station train front"));
  assert.ok(view.primitives.some(item => item.name === "Rail station tactile platform edge"));
  view.primitives = [];
  view.buildingRenderer.buildModel(0, 0, "bicycle_hub");
  assert.ok(view.primitives.some(item => item.name === "Bicycle hub locking rack"));
  assert.ok(view.primitives.some(item => item.name === "Bicycle hub charging post"));
  view.primitives = [];
  view.buildingRenderer.buildModel(0, 0, "metro_station");
  assert.ok(view.primitives.some(item => item.name === "Metro train carriage"));
  assert.ok(view.primitives.some(item => item.name === "Metro station roundel"));

  view.primitives = [];
  view.buildingRenderer.buildModel(0, 0, "sports_center");
  for (const feature of [
    "Sports center tower", "Sports center floor glass facade", "Sports center rooftop ventilation unit",
    "Sports center entrance canopy", "Sports center basketball court",
    "Sports center basketball center circle", "Sports center basketball backboard",
    "Sports center palm trunk", "Sports center palm frond"
  ]) {
    assert.ok(view.primitives.some(item => item.name === feature), `sports_center: missing ${feature}`);
  }
  assert.equal(view.primitives.filter(item => item.name === "Sports center floor glass facade").length, 5);
  assert.equal(view.primitives.filter(item => item.name === "Sports center palm trunk").length, 3);
  for (const primitive of view.primitives) {
    assert.ok(primitive.position.every(Number.isFinite), `${primitive.name}: invalid position`);
    assert.ok(primitive.size.every(value => Number.isFinite(value) && value > 0),
      `${primitive.name}: invalid size`);
  }
});

test("city screenshot captures a rendered frame as PNG and releases the render listener", async () => {
  const { view } = harness();
  const listeners = new Map();
  const image = { type: "image/png" };
  let encodedType = null;
  view.canvas.toBlob = (callback, type) => {
    encodedType = type;
    callback(image);
  };
  view.app = {
    renderNextFrame: false,
    on(name, callback) { listeners.set(name, callback); },
    off(name, callback) {
      if (listeners.get(name) === callback) listeners.delete(name);
    },
  };

  const screenshot = view.captureScreenshot();
  assert.equal(view.app.renderNextFrame, true);
  listeners.get("postrender")();

  assert.equal(await screenshot, image);
  assert.equal(encodedType, "image/png");
  assert.equal(listeners.has("postrender"), false);
});

test("all healthcare buildings have distinct care, pharmacy, and residential details", () => {
  const { view } = harness();
  const features = {
    clinic: ["Clinic outpatient building", "Clinic medical cross vertical", "Clinic accessible ramp"],
    hospital: ["Hospital main tower", "Hospital emergency entrance canopy", "Hospital rooftop helipad"],
    pharmacy: ["Pharmacy shopfront glass", "Pharmacy medicine package", "Pharmacy green cross vertical"],
    nursing_home: ["Nursing home residence wing", "Nursing home accessible ramp", "Nursing home garden tree crown"],
    rehab_center: ["Rehabilitation therapy parallel bar", "Rehabilitation center access ramp"],
    mental_health_clinic: ["Mental health clinic courtyard", "Mental health clinic garden bench"]
  };
  const buildings = catalog.buildings.filter(building => building.category === "healthcare");
  assert.deepEqual(buildings.map(building => building.id).sort(), Object.keys(features).sort());

  for (const building of buildings) {
    view.primitives = [];
    view.buildingRenderer.buildModel(0, 0, building.id);
    for (const feature of features[building.id]) {
      assert.ok(view.primitives.some(item => item.name === feature),
        `${building.id}: missing ${feature}`);
    }
    assert.ok(!view.primitives.some(item => item.name === "Building body"), building.id);
    for (const primitive of view.primitives) {
      assert.ok(primitive.position.every(Number.isFinite), `${building.id}: invalid position`);
      assert.ok(primitive.size.every(value => Number.isFinite(value) && value > 0),
        `${building.id}: invalid size`);
    }
  }
});

test("all education buildings have distinct campus and facility details", () => {
  const { view } = harness();
  const features = {
    school: ["School playground", "School flag pole"],
    childcare: ["Childcare play yard", "Childcare playhouse"],
    university: ["University bell tower", "University entrance column"],
    library: ["Library interior bookshelf", "Library reading-room roof skylight"],
    vocational_school: ["Vocational workshop garage", "Vocational lathe"],
    adult_learning_center: ["Adult learning center access ramp", "Adult learning center clock"]
  };
  const buildings = catalog.buildings.filter(building => building.category === "education");
  assert.deepEqual(buildings.map(building => building.id).sort(), Object.keys(features).sort());

  for (const building of buildings) {
    view.primitives = [];
    view.buildingRenderer.buildModel(0, 0, building.id);
    for (const feature of features[building.id]) {
      assert.ok(view.primitives.some(item => item.name === feature),
        `${building.id}: missing ${feature}`);
    }
    assert.ok(!view.primitives.some(item => item.name === "Building body"), building.id);
    for (const primitive of view.primitives) {
      assert.ok(primitive.position.every(Number.isFinite), `${building.id}: invalid position`);
      assert.ok(primitive.size.every(value => Number.isFinite(value) && value > 0),
        `${building.id}: invalid size`);
    }
  }
});

test("all emergency response buildings have dedicated service vehicles and facilities", () => {
  const { view } = harness();
  const features = {
    fire_station: ["Fire station fire engine", "Fire station hose tower", "Fire station watch tower"],
    emergency_center: ["Emergency operations antenna mast", "Emergency command window", "Emergency generator enclosure"],
    ambulance_depot: ["Ambulance vehicle chassis", "Ambulance medical cross vertical", "Ambulance depot medical cross"],
    rescue_station: ["Rescue truck", "Rescue lookout tower", "Rescue equipment rack"],
    emergency_supply_depot: ["Emergency supply warehouse", "Emergency supply crate", "Emergency supply forklift"],
    hazmat_response_unit: ["Hazmat response station building", "Hazmat response vehicle", "Hazmat response equipment locker"]
  };
  const buildings = catalog.buildings.filter(building => building.category === "emergency_response");
  assert.deepEqual(buildings.map(building => building.id).sort(), Object.keys(features).sort());

  for (const building of buildings) {
    view.primitives = [];
    view.buildingRenderer.buildModel(0, 0, building.id);
    for (const feature of features[building.id]) {
      assert.ok(view.primitives.some(item => item.name === feature),
        `${building.id}: missing ${feature}`);
    }
    assert.ok(!view.primitives.some(item => item.name === "Building body"), building.id);
    for (const primitive of view.primitives) {
      assert.ok(primitive.position.every(Number.isFinite), `${building.id}: invalid position`);
      assert.ok(primitive.size.every(value => Number.isFinite(value) && value > 0),
        `${building.id}: invalid size`);
    }
  }
});

test("transport buildings have distinct models and ferries render at an adjacent riverbank", () => {
  const { view } = harness();
  view.setGrid({ width: 15, height: 12, cell_size: 1.18, river: Array(12).fill(5) });
  const features = {
    bridge: "Bridge structural girder",
    airport: "Airport aircraft wings",
    port: "Port cargo ship hull",
    freight_terminal: "Freight rail",
    ferry_terminal: "Ferry boat cabin"
  };

  for (const [type, feature] of Object.entries(features)) {
    view.primitives = [];
    const x = type === "bridge" ? 5 : ["port", "ferry_terminal"].includes(type) ? 4 : 1;
    view.buildingRenderer.buildModel(x, 4, type);
    assert.ok(view.primitives.some(item => item.name === feature), `${type}: missing ${feature}`);
    for (const primitive of view.primitives) {
      assert.ok(primitive.position.every(Number.isFinite), `${type}: invalid position`);
      assert.ok(primitive.size.every(value => Number.isFinite(value) && value > 0), `${type}: invalid size`);
    }
    if (type === "port") {
      assert.ok(view.primitives.some(item => item.name === "Port cargo pier"));
      assert.ok(view.primitives.some(item => item.name === "Port crane crossbeam"));
      assert.equal(view.primitives.filter(item => item.name === "Port crane leg").length, 8);
      assert.equal(view.primitives.filter(item => item.name === "Port shore container body").length, 10);
      assert.equal(view.primitives.filter(item =>
        item.name === "Port stacked shore container body").length, 3);
      assert.equal(view.primitives.filter(item =>
        item.name === "Port ship cargo container body" ||
        item.name === "Port stacked ship cargo container body").length, 10);

      const direction = view.getAdjacentRiverDirection(x, 4);
      const riverAxis = direction.dx ? 0 : 2;
      const shoreAxis = direction.dx ? 2 : 0;
      const hull = view.primitives.find(item => item.name === "Port cargo ship hull");
      const landFootprint = view.primitives.find(item => item.name === "Port container yard foundation");
      assert.equal(hull.position[riverAxis] * (direction.dx || direction.dy), view.CELL);
      assert.ok(hull.size[shoreAxis] > view.CELL);
      assert.ok(landFootprint.size[shoreAxis] >= 1.9 * view.CELL);
      assert.equal(Math.abs(hull.position[shoreAxis]), .46 * view.CELL);
      assert.equal(Math.abs(landFootprint.position[shoreAxis]), .5 * view.CELL);
    }
  }

  const ferry = view.primitives.find(item => item.name === "Ferry boat cabin");
  assert.equal(ferry.position[0], 1.28);
  assert.equal(ferry.position[2], 0);
  view.primitives = [];
  view.buildingRenderer.buildModel(1, 4, "ferry_terminal");
  assert.ok(!view.primitives.some(item => item.name === "Ferry boat cabin"));
  assert.ok(view.primitives.some(item => item.name === "Ferry terminal building"));
  view.primitives = [];
  view.buildingRenderer.buildModel(1, 4, "port");
  assert.ok(!view.primitives.some(item => item.name === "Port cargo ship hull"));
  assert.ok(view.primitives.some(item => item.name === "Port cargo terminal"));
});

test("port models fit adjacent shore and river cells without cargo intersecting the terminal or bridge", () => {
  const { view } = harness();
  for (const cellSize of [1, 1.18, 2]) {
    view.setGrid({ width: 15, height: 12, cell_size: cellSize, river: Array(12).fill(5) });
    for (const [x, y] of [[4, 4], [6, 4]]) {
      view.primitives = [];
      const group = view.buildingRenderer.buildModel(x, y, "port");
      const direction = view.getAdjacentRiverDirection(x, y);
      const riverAxis = direction.dx ? 0 : 2;
      const shoreAxis = direction.dx ? 2 : 0;
      const groupScale = group.scale || [1, 1, 1];
      const localAxisScale = groupScale[riverAxis];
      const localShoreScale = groupScale[shoreAxis];
      const shoreDirection = direction.dx || -direction.dy;
      const yard = view.primitives.find(item => item.name === "Port container yard foundation");
      const hull = view.primitives.find(item => item.name === "Port cargo ship hull");
      const terminal = view.primitives.find(item => item.name === "Port cargo terminal");
      const bridge = view.primitives.find(item => item.name === "Port cargo ship bridge");
      const overlap = (a, b) => [0, 1, 2].every(axis =>
        Math.abs(a.position[axis] - b.position[axis]) <
        (a.size[axis] + b.size[axis]) / 2 - 1e-8);

      assert.ok(Math.abs(hull.position[riverAxis] * localAxisScale - direction.dx * cellSize) < 1e-8);
      assert.ok(Math.abs(yard.position[shoreAxis] * localShoreScale - shoreDirection * .5 * cellSize) < 1e-8);
      for (const item of view.primitives) {
        assert.ok(item.material, `${item.name}: missing material`);
        if (item.name === "Port shore container body" || item.name === "Port stacked shore container body") {
          assert.ok(!overlap(item, terminal), `${item.name} intersects the terminal`);
        }
        if (item.name === "Port ship cargo container body" || item.name === "Port stacked ship cargo container body") {
          assert.ok(!overlap(item, bridge), `${item.name} intersects the ship bridge`);
        }
      }
      assert.ok(view.primitives.some(item => item.name === "Port crane diagonal brace"));
      assert.ok(view.primitives.filter(item => item.name === "Port crane crossbeam")
        .every(item => item.size[shoreAxis] < .05 * cellSize));
    }
  }
});

test("port falls back to one cell beside a river bend or map edge", () => {
  const { view } = harness();
  view.setGrid({
    width: 6, height: 3, cell_size: 1.18,
    river: [2, 1, 0]
  });
  view.primitives = [];
  view.buildingRenderer.buildModel(1, 0, "port");
  const yard = view.primitives.find(item => item.name === "Port container yard foundation");
  assert.ok(yard.size[2] <= view.CELL);
  assert.equal(view.primitives.filter(item => item.name === "Port crane leg").length, 4);
});

test("public safety buildings have distinct purpose-specific models", () => {
  const { view } = harness();
  const features = {
    police_station: ["Police station building", "Police station badge", "Police vehicle body"],
    security_center: ["Security center operations", "Security camera", "Security camera lens"],
    street_lighting: ["Street light base", "Street light pole", "Street light lantern"],
    safety_training_center: ["Safety training classroom", "Safety training cone", "Safety training crossing"],
    neighborhood_watch: ["Neighborhood watch shelter", "Neighborhood watch camera", "Neighborhood watch notice board"],
    traffic_control_center: ["Traffic control center building", "Traffic signal housing", "Traffic signal lamp"]
  };
  const safetyTypes = catalog.buildings
    .filter(building => building.category === "public_safety")
    .map(building => building.id)
    .sort();
  assert.deepEqual(Object.keys(features).sort(), safetyTypes);

  for (const [type, expectedFeatures] of Object.entries(features)) {
    view.primitives = [];
    view.buildingRenderer.buildModel(1, 1, type);
    for (const feature of expectedFeatures) {
      assert.ok(view.primitives.some(item => item.name === feature), `${type}: ${feature}`);
    }
    assert.ok(!view.primitives.some(item => item.name === "Building body"), type);
    assert.ok(!view.primitives.some(item => item.name === "Building roof"), type);
    for (const primitive of view.primitives) {
      assert.ok(primitive.position.every(Number.isFinite), type);
      assert.ok(primitive.size.every(value => Number.isFinite(value) && value > 0), type);
      assert.ok(primitive.material, `${type}: missing material`);
    }
  }
  view.primitives = [];
  view.buildingRenderer.buildModel(1, 1, "custom_safety", {
    category: "public_safety"
  });
  assert.ok(view.primitives.some(item => item.name === "Building body"));
  assert.ok(view.primitives.some(item => item.name === "Safety shield sign"));
});

test("street lights fit around roads and preserve crossroads", () => {
  const { view } = harness();
  for (const [x, y, orientation] of [[1, 2, "horizontal"], [2, 1, "vertical"], [2, 2, "intersection"]]) {
    assert.equal(view.getRoadOrientation(x, y), orientation);
    view.primitives = [];
    view.buildingRenderer.buildModel(x, y, "street_lighting");
    assert.ok(!view.primitives.some(item => item.name.startsWith("Street lighting ")));
    const poles = view.primitives.filter(item => item.name === "Street light pole");
    assert.equal(poles.length, orientation === "intersection" ? 4 : 2);
    for (const pole of poles) {
      if (orientation !== "vertical") assert.ok(Math.abs(pole.position[2]) > .2);
      if (orientation !== "horizontal") assert.ok(Math.abs(pole.position[0]) > .2);
    }
    if (orientation === "intersection") {
      assert.equal(new Set(poles.map(pole => `${Math.sign(pole.position[0])},${Math.sign(pole.position[2])}`)).size, 4);
    }
  }
  assert.equal(view.getRoadOrientation(1, 1), null);
});

test("climate-adaptation buildings have distinct purpose-specific models", () => {
  const { view } = harness();
  const features = {
    cooling_center: ["Cooling center pavilion", "Cooling center fan", "Cooling center sign"],
    green_roof: ["Green roof structure", "Climate green roof", "Green roof plants"],
    climate_shelter: ["Climate shelter canopy", "Climate shelter support", "Climate shelter bench"],
    early_warning_station: ["Climate warning mast", "Warning station siren", "Climate warning beacon"],
    mangrove_buffer: ["Mangrove buffer tidal water", "Mangrove prop root", "Mangrove canopy"],
    air_monitoring_station: ["Air monitoring station sensor housing", "Air monitoring station solar panel"]
  };
  const climateTypes = catalog.buildings
    .filter(building => building.category === "climate_adaptation")
    .map(building => building.id)
    .sort();
  assert.deepEqual(Object.keys(features).sort(), climateTypes);

  for (const [type, expectedFeatures] of Object.entries(features)) {
    view.primitives = [];
    view.buildingRenderer.buildModel(1, 1, type);
    for (const feature of expectedFeatures) {
      assert.ok(view.primitives.some(item => item.name === feature), `${type}: ${feature}`);
    }
    assert.ok(!view.primitives.some(item => item.name === "Building body"), type);
    assert.ok(!view.primitives.some(item => item.name === "Building roof"), type);
    for (const primitive of view.primitives) {
      assert.ok(primitive.position.every(Number.isFinite), type);
      assert.ok(primitive.size.every(value => Number.isFinite(value) && value > 0), type);
      assert.ok(primitive.material, `${type}: missing material`);
    }
  }
  view.primitives = [];
  view.buildingRenderer.buildModel(1, 1, "custom_climate", {
    category: "climate_adaptation"
  });
  assert.ok(view.primitives.some(item => item.name === "Building body"));
  assert.ok(view.primitives.some(item => item.name === "Climate green roof"));
});

test("flood infrastructure has dedicated geometry and faces the river", () => {
  const { view } = harness();
  view.setGrid({ width: 15, height: 12, cell_size: 1.18, river: Array(12).fill(5) });
  for (const [type, feature] of [
    ["retention_pond", "Flood retention basin"],
    ["drainage_channel", "Drainage channel"],
    ["flood_barrier", "Flood barrier wall"],
    ["flood_pumping_station", "Flood pump pipe"],
  ]) {
    view.primitives = [];
    view.buildingRenderer.buildModel(4, 4, type);
    assert.ok(view.primitives.some(item => item.name === feature), type);
    assert.ok(!view.primitives.some(item => item.name === "Building body"), type);
    assert.ok(!view.primitives.some(item => item.name === "Building roof"), type);
  }
  for (const [type, feature] of [
    ["flood_barrier", "Flood barrier wall"],
    ["flood_pumping_station", "Flood pump outlet"],
  ]) {
    view.primitives = [];
    view.buildingRenderer.buildModel(4, 4, type);
    const east = view.primitives.find(item => item.name === feature);
    view.primitives = [];
    view.buildingRenderer.buildModel(6, 4, type);
    const west = view.primitives.find(item => item.name === feature);
    assert.ok(east.position[0] > 0, type);
    assert.ok(west.position[0] < 0, type);
  }
  for (const [type, feature] of [
    ["flood_barrier", "Flood barrier wall"],
    ["flood_pumping_station", "Flood pump outlet"],
  ]) {
    view.setGrid({
      width: 15, height: 12, cell_size: 1.18,
      river: [5, 7, 7, 5, ...Array(8).fill(7)],
    });
    view.primitives = [];
    view.buildingRenderer.buildModel(5, 1, type);
    const north = view.primitives.find(item => item.name === feature);
    view.primitives = [];
    view.buildingRenderer.buildModel(5, 2, type);
    const south = view.primitives.find(item => item.name === feature);
    assert.ok(north.position[2] < 0, type);
    assert.ok(south.position[2] > 0, type);
  }
});

test("river adjacency follows the configured river path", () => {
  const { view } = harness();
  view.setGrid({ width: 15, height: 12, cell_size: 1.18, river: [5, 5, 6, 6, 5, 4, 4, 5, 5, 5, 5, 5] });
  assert.equal(view.isAdjacentToRiver(4, 0), true);
  assert.equal(view.isAdjacentToRiver(6, 0), true);
  assert.equal(view.isAdjacentToRiver(5, 0), true);
  assert.equal(view.isAdjacentToRiver(2, 0), false);
  assert.equal(view.isAdjacentToRiver(-1, 0), false);
  assert.equal(view.isAdjacentToRiver(0, 12), false);
});

test("faith buildings use their own architectural features", () => {
  const { view } = harness();
  const features = {
    church: "Church bell tower spire", cathedral: "Cathedral tower spire",
    basilica: "Basilica dome", chapel: "Chapel bell tower spire",
    parish_church: "Parish church bell tower spire", pilgrimage_church: "Pilgrimage church crossing dome",
    mosque: "Mosque minaret", temple: "Classical temple pediment",
    hindu_temple: "Temple sanctuary tower", buddhist_temple: "Temple roof tier",
    jain_temple: "Jain temple dome", synagogue: "Synagogue tablets",
    gurdwara: "Gurdwara Nishan Sahib pole", bahai_house_of_worship: "Bahai House of Worship dome"
  };
  const buildings = catalog.buildings.filter(building => building.category === "religion");
  assert.deepEqual(buildings.map(building => building.id).sort(), Object.keys(features).sort());
  for (const building of buildings) {
    view.primitives = [];
    view.buildingRenderer.buildModel(0, 0, building.id);
    assert.ok(view.primitives.some(item => item.name === features[building.id]), building.id);
    assert.ok(!view.primitives.some(item => item.name === "Building body"), building.id);
  }
  view.primitives = [];
  view.buildingRenderer.buildModel(0, 0, "bahai_house_of_worship");
  assert.equal(view.primitives.filter(item => item.name === "Bahai House of Worship column").length, 9);
  view.primitives = [];
  view.buildingRenderer.buildModel(0, 0, "cathedral");
  assert.equal(view.primitives.filter(item => item.name === "Cathedral tower").length, 2);
});

test("marker clicks target the building rather than the ground underneath", () => {
  const { view, selected } = harness();
  view.buildingRenderer.markers.items = [{ x: 3, y: 4, screenX: 100, screenY: 100 }];
  view.pickGridCellFromPointer = () => [8, 9];
  const event = { pointerId: 1, isPrimary: true, button: 0, clientX: 100, clientY: 100 };
  view.handleMapPointerDown(event);
  view.handleMapPointerUp(event);
  assert.deepEqual(selected, [[3, 4]]);
  assert.deepEqual(Array.from(view.pickMapTarget({ clientX: 120, clientY: 100 })), [8, 9]);
});

test("clicking any part of an occupied building opens its details without placing", () => {
  const { view, map, selected, inspected, setRunning } = harness();
  map["3,4"] = "home";
  view.buildingRenderer.markers.items = [{
    x: 3, y: 4, screenX: 100, screenY: 100,
    hitBounds: { left: 80, right: 120, top: 70, bottom: 115 }
  }];
  view.pickGridCellFromPointer = () => [8, 9];
  const event = { pointerId: 1, isPrimary: true, button: 0, clientX: 82, clientY: 96 };
  view.handleMapPointerDown(event);
  view.handleMapPointerUp(event);
  assert.deepEqual(inspected, [[3, 4, "home"]]);
  assert.deepEqual(selected, []);

  setRunning(true);
  view.handleMapPointerDown(event);
  view.handleMapPointerUp(event);
  assert.deepEqual(inspected, [[3, 4, "home"], [3, 4, "home"]]);
  assert.deepEqual(selected, []);
});

test("clicking any reserved stadium cell selects its anchor building", () => {
  const { view, map, selected, inspected } = harness();
  map["3,4"] = "stadium";
  view.pickGridCellFromPointer = () => [4, 5];
  const event = { pointerId: 1, isPrimary: true, button: 0, clientX: 82, clientY: 96 };
  view.handleMapPointerDown(event);
  view.handleMapPointerUp(event);

  assert.deepEqual(inspected, [[3, 4, "stadium"]]);
  assert.deepEqual(selected, []);
});

test("clicking either reserved river cell selects its port anchor", () => {
  const { view, map, selected, inspected } = harness();
  view.setGrid({ width: 15, height: 12, cell_size: 1.18, river: Array(12).fill(5) });
  map["4,3"] = "port";
  view.pickGridCellFromPointer = () => [5, 4];
  const event = { pointerId: 1, isPrimary: true, button: 0, clientX: 82, clientY: 96 };
  view.handleMapPointerDown(event);
  view.handleMapPointerUp(event);

  assert.deepEqual(inspected, [[4, 3, "port"]]);
  assert.deepEqual(selected, []);
});

test("hovering a reserved port cell highlights its anchor marker", () => {
  const { view, map } = harness();
  view.setGrid({ width: 15, height: 12, cell_size: 1.18, river: Array(12).fill(5) });
  map["4,3"] = "port";
  view.updateHoveredGridCell([5, 4]);
  assert.equal(view.buildingRenderer.markers.hovered, "4,3");
});

test("default camera is angled while saved camera state is preserved", () => {
  const { view } = harness();
  assert.equal(view.yaw, view.DEFAULT_MAP_YAW);
  assert.equal(view.zoom, 8.8);
  view.renderMapMode = () => {};
  view.setCameraState({ zoom: 8, yaw: .3, pitch: 1, targetX: 2, targetZ: -1, mode: "pan" });
  assert.equal(view.yaw, .3);
  assert.equal(view.zoom, 8);
  view.setCameraState(null);
  assert.equal(view.yaw, view.DEFAULT_MAP_YAW);
});

test("saved camera state supports close building inspection and stays within zoom limits", () => {
  const { view } = harness();
  view.renderMapMode = () => {};
  view.setCameraState({ zoom: 0.9, yaw: .3, pitch: 1, targetX: 0, targetZ: 0, mode: "pan" });
  assert.equal(view.zoom, 0.9);
  assert.equal(view.getCameraState().zoom, 0.9);
  view.setCameraState({ zoom: 0.89, yaw: .3, pitch: 1, targetX: 0, targetZ: 0, mode: "pan" });
  assert.equal(view.zoom, view.MIN_MAP_ZOOM);
  view.setCameraState({ zoom: 30, yaw: .3, pitch: 1, targetX: 0, targetZ: 0, mode: "pan" });
  assert.equal(view.zoom, view.MAX_MAP_ZOOM);
});

test("saved camera state rejects non-finite values and invalid modes", () => {
  const { view } = harness();
  const valid = {
    zoom: 8,
    yaw: .3,
    pitch: 1,
    targetX: 2,
    targetZ: -1,
    mode: "pan"
  };
  assert.throws(
    () => view.setCameraState({ ...valid, zoom: Number.NaN }),
    /Invalid camera state/
  );
  assert.throws(
    () => view.setCameraState({ ...valid, mode: "invalid" }),
    /Invalid camera state/
  );
});

test("touch pinch zooms the camera and prevents two-finger tile selection", () => {
  const { view } = harness(true);
  const saves = [];
  view.cameraEntity = { camera: {}, setPosition() {}, lookAt() {} };
  view.updateBuildingMarkers = () => {};
  view.updateHoveredGridCell = () => {};
  view.pickMapTarget = () => [1, 1];
  view.mapPoint = () => null;
  view.onScheduleSave = delay => saves.push(delay);

  view.zoom = 8;
  view.handleMapPointerDown({
    pointerId: 1, pointerType: "touch", isPrimary: true,
    button: 0, clientX: 100, clientY: 100, preventDefault() {}
  });
  view.handleMapPointerDown({
    pointerId: 2, pointerType: "touch", isPrimary: false,
    button: 0, clientX: 140, clientY: 100, preventDefault() {}
  });
  view.handleMapPointerMove({
    pointerId: 2, pointerType: "touch",
    clientX: 160, clientY: 100, preventDefault() {}
  });

  assert.ok(view.zoom < 8);
  view.handleMapPointerUp({
    pointerId: 1, pointerType: "touch", clientX: 100, clientY: 100, preventDefault() {}
  });
  view.handleMapPointerUp({
    pointerId: 2, pointerType: "touch", clientX: 160, clientY: 100, preventDefault() {}
  });
  assert.deepEqual(saves, [undefined]);
});

test("two-finger twist rotates the camera without a directional jump", () => {
  const { view } = harness(true);
  view.cameraEntity = { camera: {}, setPosition() {}, lookAt() {} };
  view.updateBuildingMarkers = () => {};
  view.updateHoveredGridCell = () => {};
  view.pickMapTarget = () => [1, 1];
  view.mapPoint = () => null;

  const startYaw = view.yaw;
  view.handleMapPointerDown({
    pointerId: 1, pointerType: "touch", isPrimary: true,
    button: 0, clientX: 100, clientY: 100, preventDefault() {}
  });
  view.handleMapPointerDown({
    pointerId: 2, pointerType: "touch", isPrimary: false,
    button: 0, clientX: 140, clientY: 100, preventDefault() {}
  });
  view.handleMapPointerMove({
    pointerId: 2, pointerType: "touch",
    clientX: 100, clientY: 140, preventDefault() {}
  });

  assert.ok(Math.abs(view.yaw - startYaw) > 1);
  assert.ok(view.yaw > startYaw);
});

test("two-finger midpoint movement pans the map while fingers stay together", () => {
  const { view } = harness(true);
  view.cameraEntity = { camera: {}, setPosition() {}, lookAt() {} };
  view.updateBuildingMarkers = () => {};
  view.updateHoveredGridCell = () => {};
  view.pickMapTarget = () => [1, 1];
  view.mapPoint = (x, y) => ({ x, z: y });

  const startX = view.cameraTargetX;
  const startZ = view.cameraTargetZ;
  view.handleMapPointerDown({
    pointerId: 1, pointerType: "touch", isPrimary: true,
    button: 0, clientX: 100, clientY: 100, preventDefault() {}
  });
  view.handleMapPointerDown({
    pointerId: 2, pointerType: "touch", isPrimary: false,
    button: 0, clientX: 140, clientY: 100, preventDefault() {}
  });
  view.handleMapPointerMove({
    pointerId: 1, pointerType: "touch",
    clientX: 110, clientY: 110, preventDefault() {}
  });
  view.handleMapPointerMove({
    pointerId: 2, pointerType: "touch",
    clientX: 150, clientY: 110, preventDefault() {}
  });

  assert.ok(view.cameraTargetX < startX);
  assert.ok(view.cameraTargetZ < startZ);
  assert.ok(view.cameraTargetX >= -view.W * view.CELL / 2);
  assert.ok(view.cameraTargetZ >= -view.H * view.CELL / 2);
});

test("each configured map creates walking pedestrians on road routes", () => {
  const { view } = harness(true);
  view.app = { graphicsDevice: {}, on() {} };
  view.pedestrianRoot = new Entity("Walking pedestrians");
  view.createMaterial = (key, hex) => ({ key, hex });

  view.initializePedestrians();

  assert.ok(view.pedestrians.length >= 2);
  assert.ok(view.pedestrians.length <= 4);
  for (const pedestrian of view.pedestrians) {
    assert.equal(pedestrian.path.length, 2);
    assert.ok(pedestrian.speed > 0);
    assert.ok(pedestrian.scale >= .6175 && pedestrian.scale <= .6825);
    assert.ok(pedestrian.entity.findComponents("render").length >= 20);
    assert.ok(pedestrian.leftArm.elbow);
    assert.ok(pedestrian.rightLeg.knee);
  }
  assert.ok(view.pedestrians.every(({ materials }) => materials === view.pedestrians[0].materials));
  const modelNames = new Set();
  const collectNames = entity => {
    entity.children.forEach(child => {
      modelNames.add(child.name);
      collectNames(child);
    });
  };
  collectNames(view.pedestrians[0].entity);
  for (const feature of [
    "KangarooPocket", "Hood", "Backpack", "BackpackStrap-1", "LeftSneaker", "LeftSole",
    "Head", "Face", "HairTuft", "EyeWhite-1", "Nose"
  ]) {
    assert.ok(modelNames.has(feature), `pedestrian model is missing ${feature}`);
  }

  const pedestrian = view.pedestrians[0];
  const start = [...pedestrian.entity.localPosition];
  pedestrian.update(.5);
  assert.notDeepEqual(pedestrian.entity.localPosition, start);
});

test("stationary two-finger touch neither changes nor saves the camera", () => {
  const { view, selected } = harness(true);
  const saves = [];
  view.updateHoveredGridCell = () => {};
  view.pickMapTarget = () => [2, 3];
  view.mapPoint = () => null;
  view.onScheduleSave = delay => saves.push(delay);

  const start = view.getCameraState();
  view.handleMapPointerDown({
    pointerId: 1, pointerType: "touch", isPrimary: true,
    button: 0, clientX: 100, clientY: 100, preventDefault() {}
  });
  view.handleMapPointerDown({
    pointerId: 2, pointerType: "touch", isPrimary: false,
    button: 0, clientX: 140, clientY: 100, preventDefault() {}
  });
  view.handleMapPointerUp({
    pointerId: 1, pointerType: "touch", clientX: 100, clientY: 100, preventDefault() {}
  });
  view.handleMapPointerUp({
    pointerId: 2, pointerType: "touch", clientX: 140, clientY: 100, preventDefault() {}
  });

  assert.deepEqual(view.getCameraState(), start);
  assert.deepEqual(selected, []);
  assert.deepEqual(saves, []);
});

test("lost pointer capture preserves a completed multitouch camera change", () => {
  const { view } = harness(true);
  const saves = [];
  view.cameraEntity = { camera: {}, setPosition() {}, lookAt() {} };
  view.updateBuildingMarkers = () => {};
  view.updateHoveredGridCell = () => {};
  view.mapPoint = () => null;
  view.onScheduleSave = delay => saves.push(delay);

  const startZoom = view.zoom;
  view.handleMapPointerDown({
    pointerId: 1, pointerType: "touch", isPrimary: true,
    button: 0, clientX: 100, clientY: 100, preventDefault() {}
  });
  view.handleMapPointerDown({
    pointerId: 2, pointerType: "touch", isPrimary: false,
    button: 0, clientX: 140, clientY: 100, preventDefault() {}
  });
  view.handleMapPointerMove({
    pointerId: 2, pointerType: "touch",
    clientX: 160, clientY: 100, preventDefault() {}
  });
  view.handleMapPointerCancel({
    pointerId: 1, pointerType: "touch"
  });
  view.handleMapPointerCancel({
    pointerId: 2, pointerType: "touch"
  });

  assert.ok(view.zoom < startZoom);
  assert.deepEqual(saves, [undefined]);
});

test("single touch taps select tiles and drags save camera changes", () => {
  const { view, selected } = harness(true);
  const saves = [];
  view.updateHoveredGridCell = () => {};
  view.pickMapTarget = () => [2, 3];
  view.mapPoint = (_x, _y) => ({ x: 0, z: 0 });
  view.onScheduleSave = delay => saves.push(delay);

  view.handleMapPointerDown({
    pointerId: 1, pointerType: "touch", isPrimary: true,
    button: 0, clientX: 100, clientY: 100, preventDefault() {}
  });
  view.handleMapPointerUp({
    pointerId: 1, pointerType: "touch",
    clientX: 100, clientY: 100, preventDefault() {}
  });
  assert.deepEqual(selected, [[2, 3]]);

  view.handleMapPointerDown({
    pointerId: 2, pointerType: "touch", isPrimary: true,
    button: 0, clientX: 100, clientY: 100, preventDefault() {}
  });
  view.handleMapPointerMove({
    pointerId: 2, pointerType: "touch",
    clientX: 120, clientY: 120, preventDefault() {}
  });
  view.handleMapPointerUp({
    pointerId: 2, pointerType: "touch",
    clientX: 120, clientY: 120, preventDefault() {}
  });
  assert.deepEqual(saves, [undefined]);
  assert.deepEqual(selected, [[2, 3]]);
});

test("zoom buttons and mouse wheel reach and leave the closer limit", () => {
  const { view } = harness();
  const handlers = {}, canvasHandlers = {};
  const saves = [];
  view.cameraEntity = { camera: {}, setPosition() {}, lookAt() {} };
  view.updateBuildingMarkers = () => {};
  view.query = selector => ({ on: (event, handler) => { handlers[`${selector}:${event}`] = handler; } });
  view.canvas.addEventListener = (event, handler) => { canvasHandlers[event] = handler; };
  view.onScheduleSave = delay => saves.push(delay);
  view.bindMapControls();
  view.bindPointerHandlers();
  view.zoom = 2.5;
  for (let i = 0; i < 3; i++) handlers["#zoom-in:click"]();
  assert.equal(view.zoom, 0.9);
  assert.equal(view.cameraEntity.camera.orthoHeight, 0.9);
  handlers["#zoom-out:click"]();
  assert.ok(view.zoom > 0.9);
  let prevented = false;
  canvasHandlers.wheel({ deltaY: -1, preventDefault() { prevented = true; } });
  canvasHandlers.wheel({ deltaY: -1, preventDefault() { prevented = true; } });
  assert.equal(view.zoom, 0.9);
  assert.equal(view.cameraEntity.camera.orthoHeight, 0.9);
  assert.equal(prevented, true);
  assert.deepEqual(saves, [undefined, undefined, undefined, 500, 500]);
});

test("mobile map opens at a closer zoom than the previous default", () => {
  const { view } = harness(true);
  assert.equal(view.zoom, 11);
});

test("large maps use a wider default camera without overriding saved zoom", () => {
  for (const mobile of [false, true]) {
    const { view } = harness(mobile);
    view.setGrid({ width: 30, height: 30, cell_size: 1.18, river: Array(30).fill(15) });
    view.renderMapMode = () => {};
    view.setCameraState(null);
    assert.equal(view.zoom, 21);
    view.setCameraState({ zoom: 9, yaw: .3, pitch: 1, targetX: 2, targetZ: -1, mode: "pan" });
    assert.equal(view.zoom, 9);
  }
});

test("only the hovered building displays its existing influence overlay", () => {
  const { view, map } = harness();
  view.hoverTile = new Entity("hover");
  map["1,1"] = "factory";
  map["2,1"] = "park";
  view.updateHoveredGridCell([1, 1]);
  assert.equal(view.effectsRoot.children.length, 1);
  assert.equal(view.effectsRoot.children[0].name, "factory influence");
  view.updateHoveredGridCell([2, 1]);
  assert.equal(view.effectsRoot.children.length, 1);
  assert.equal(view.effectsRoot.children[0].name, "park influence");
  view.updateHoveredGridCell(null);
  assert.equal(view.effectsRoot.children.length, 0);
});

test("repeated city renders reuse unchanged buildings and influence zones", () => {
  const { view, map } = harness();
  view.app = {};
  view.hoverTile = new Entity("hover");
  map["1,1"] = "factory";
  view.updateHoveredGridCell([1, 1]);
  const influenceZone = view.effectsRoot.children[0];

  view.render();
  const building = view.buildingRenderer.tiles.get("1,1").group;
  const primitiveCount = view.primitives.length;
  view.render();

  assert.equal(view.buildingRenderer.tiles.get("1,1").group, building);
  assert.equal(view.effectsRoot.children[0], influenceZone);
  assert.equal(view.primitives.length, primitiveCount);
});

test("decorative trees avoid roads and river tiles", () => {
  const { view } = harness();
  view.terrainRoot = new Entity("terrain");
  view.addLandscapeTrees("leaf", "trunk");
  for (const grove of view.terrainRoot.children) {
    const [x, y] = grove.gridKey.split(",").map(Number);
    assert.notEqual(x, view.RX[y]);
    assert.equal(view.isRoadTile(x, y), false);
  }
  assert.ok(view.terrainRoot.children.length > 0);
});

test("protected terrain renders distinct natural features and avoids roads", () => {
  const { view } = harness();
  const natural = ["forest", "mountain", "water", "wetland", "desert", "grassland"];
  view.setGrid({ width: 15, height: 12, cell_size: 1.18, river: Array(12).fill(7),
    natural_areas: natural.map((type, x) => ({ x, y: 0, type })) });
  view.terrainRoot = new Entity("terrain");
  for (const [x, feature] of ["Forest canopy", "Mountain peak", "Lake surface",
    "Wetland reeds", "Sand dune", "Meadow grass"].entries()) {
    view.primitives = [];
    view.addNaturalArea(x, 0, natural[x]);
    assert.ok(view.primitives.some(item => item.name === feature), natural[x]);
    assert.equal(view.isRoadTile(x, 0), false);
  }
  view.addRoadNetwork(["land"], "road", "lane");
  assert.ok(!view.primitives.some(item => /^(Road|Lane).* [0-5]-0$/.test(item.name)));
  view.addLandscapeTrees("leaf", "trunk");
  assert.ok(!view.terrainRoot.children.some(item => item.gridKey && /^[0-5],0$/.test(item.gridKey)));
  assert.throws(() => view.setGrid({ width: 15, height: 12, cell_size: 1.18,
    river: Array(12).fill(7), natural_areas: [{ x: 7, y: 0, type: "forest" }] }), /Invalid natural areas/);
  assert.equal(view.naturalAreas.get("0,0"), "forest");
});

test("natural-area features scale with the configured cell size", () => {
  const { view } = harness();
  view.setGrid({ width: 8, height: 8, cell_size: 2, river: Array(8).fill(7) });
  view.terrainRoot = new Entity("terrain");
  for (const type of ["forest", "mountain", "water", "wetland", "desert", "grassland"]) {
    view.primitives = [];
    view.addNaturalArea(0, 0, type);
    const group = view.terrainRoot.children.at(-1);
    assert.deepEqual(group.scale, [2, 2, 2]);
    assert.ok(view.primitives.length >= 3, `${type} needs visual detail`);
    for (const primitive of view.primitives) {
      assert.ok(primitive.position.every(Number.isFinite), `${type}: invalid position`);
      assert.ok(primitive.size.every(value => Number.isFinite(value) && value > 0), `${type}: invalid size`);
    }
  }
});

test("mountain ridges span only adjacent protected mountain cells", () => {
  const { view } = harness();
  const areas = [
    { x: 0, y: 0, type: "mountain" }, { x: 1, y: 0, type: "mountain" },
    { x: 3, y: 0, type: "mountain" }, { x: 3, y: 1, type: "mountain" },
    { x: 5, y: 1, type: "mountain" }, { x: 6, y: 1, type: "forest" },
    { x: 0, y: 2, type: "mountain" }, { x: 1, y: 2, type: "mountain" },
    { x: 2, y: 2, type: "mountain" }
  ];
  view.setGrid({ width: 8, height: 4, cell_size: 1.18, river: Array(4).fill(7), natural_areas: areas });
  view.terrainRoot = new Entity("terrain");
  view.hoverRoot = new Entity("hover");
  view.initializeTerrain();
  const mountains = view.primitives.filter(item => item.name === "Mountain");
  assert.equal(mountains.length, 5);
  const ridge = (x, y) => mountains.find(item => item.parent.name === `Protected mountain ${x}-${y}`);
  const platform = (x, y) => view.primitives.find(item =>
    item.name === "Mountain grass platform" && item.parent.name === `Protected mountain ${x}-${y}`);
  assert.ok(ridge(0, 0).size[0] > 1);
  assert.equal(ridge(0, 0).size[2], .9);
  assert.equal(platform(0, 0).size[0], 1.9);
  assert.equal(platform(0, 0).material, "natural-mountain-grass");
  assert.ok(ridge(3, 0).size[2] > 1);
  assert.equal(ridge(3, 0).size[0], .9);
  assert.equal(platform(3, 0).size[2], 1.9);
  assert.deepEqual(Array.from(ridge(5, 1).size), [.9, 1.08, .9]);
  assert.deepEqual(Array.from(ridge(2, 2).size), [.9, 1.08, .9]);
  for (const feature of ["Mountain grass edge", "Mountain shadow facet", "Mountain snow ridge"]) {
    assert.equal(view.primitives.filter(item => item.name === feature).length, 5, feature);
  }
  assert.equal(view.primitives.find(item => item.name === "Tile 5-1").material, "natural-mountain");
  assert.equal(view.naturalAreas.size, areas.length);
  assert.equal(view.naturalAreas.get("1,0"), "mountain");
  assert.equal(view.naturalAreas.get("3,1"), "mountain");
  assert.equal(view.naturalAreas.has("4,0"), false);
});

test("natural-area meshes use static spatial batches when available", () => {
  const { view } = harness();
  const groups = [];
  view.app = { batcher: { addGroup(name, dynamic, maxSize) {
    const group = { name, dynamic, maxSize, id: groups.length };
    groups.push(group);
    return group;
  } } };
  view.setGrid({ width: 12, height: 2, cell_size: 1.18, river: [11, 11],
    natural_areas: [
      { x: 0, y: 0, type: "forest" }, { x: 1, y: 0, type: "water" },
      { x: 6, y: 0, type: "desert" }
    ] });
  view.terrainRoot = new Entity("terrain");
  view.hoverRoot = new Entity("hover");
  view.initializeTerrain();
  assert.equal(groups.length, 2);
  assert.ok(groups.every(group => !group.dynamic && group.maxSize === 1.18 * 8));
  for (const entity of view.terrainRoot.children.filter(child => child.name.startsWith("Protected"))) {
    const expectedId = entity.name.endsWith("6-0") ? 1 : 0;
    assert.ok(entity.findComponents("render").length > 0);
    assert.ok(entity.findComponents("render").every(render => render.batchGroupId === expectedId));
  }
});

test("clicking protected terrain reports its type instead of invoking placement", () => {
  const { view, selected } = harness();
  const natural = [];
  view.onNaturalAreaSelected = (x, y, type) => natural.push([x, y, type]);
  view.setGrid({ width: 15, height: 12, cell_size: 1.18, river: Array(12).fill(7),
    natural_areas: [{ x: 1, y: 1, type: "forest" }, { x: 2, y: 1, type: "mountain" },
      { x: 3, y: 1, type: "mountain" }] });
  const event = { pointerId: 1, isPrimary: true, button: 0, clientX: 100, clientY: 100 };
  for (const cell of [[1, 1], [2, 1], [3, 1]]) {
    view.pickMapTarget = () => cell;
    view.handleMapPointerDown(event);
    view.handleMapPointerUp(event);
  }
  assert.deepEqual(natural, [[1, 1, "forest"], [2, 1, "mountain"], [3, 1, "mountain"]]);
  assert.deepEqual(selected, []);
});

test("placing and removing buildings hides and restores decorative trees", () => {
  const { view, map } = harness();
  view.terrainRoot = new Entity("terrain");
  const grove = new Entity("grove");
  grove.gridKey = "1,1";
  view.terrainRoot.addChild(grove);
  view.app = {};
  view.updateBuildingMarkers = () => {};
  map["1,1"] = "home";
  view.render();
  assert.equal(grove.enabled, false);
  delete map["1,1"];
  view.render();
  assert.equal(grove.enabled, true);
});
