import { STANDALONE_MODELS } from "./models/standalone.js";
import { GreenFoodModel } from "./models/greenFood.js";
import { HealthcareModel } from "./models/healthcare.js";
import { CatalogModel, CATALOG_CATEGORY_MODELS } from "./models/catalog.js";
import { WorshipModel } from "./models/worship.js";
import { EmergencyResponseModel } from "./models/emergencyResponse.js";
import { EducationModel } from "./models/education.js";
import { CultureRecreationModel } from "./models/cultureRecreation.js";
import { PublicTransitModel } from "./models/publicTransit.js";
import { TransportNetworkModel } from "./models/transportNetwork.js";

/**
 * Maps a catalog (type, category) to the model that draws it:
 * exact type first, then category, then the fallback. O(1), no if/else chain.
 */
export class BuildingModelRegistry {
  #byType = new Map();
  #byCategory = new Map();
  #fallback = null;

  register(...ModelClasses) {
    for (const ModelClass of ModelClasses) {
      const model = new ModelClass();
      for (const type of ModelClass.types) this.#claim(this.#byType, type, model, "type");
      for (const category of ModelClass.categories) this.#claim(this.#byCategory, category, model, "category");
    }
    return this;
  }

  setFallback(ModelClass) {
    this.#fallback = new ModelClass();
    return this;
  }

  resolve(type, category) {
    const model = this.#byType.get(type) ?? this.#byCategory.get(category) ?? this.#fallback;
    if (!model) throw new Error(`No building model registered for "${type}".`);
    return model;
  }

  #claim(table, key, model, kind) {
    const existing = table.get(key);
    if (existing) {
      throw new Error(`${kind} "${key}" is claimed by both ${existing.constructor.name} and ${model.constructor.name}.`);
    }
    table.set(key, model);
  }
}

export function createDefaultRegistry() {
  return new BuildingModelRegistry()
    .register(
      ...STANDALONE_MODELS, GreenFoodModel, HealthcareModel,
      ...CATALOG_CATEGORY_MODELS, WorshipModel, EmergencyResponseModel,
      EducationModel, CultureRecreationModel, PublicTransitModel, TransportNetworkModel
    )
    .setFallback(CatalogModel);
}
