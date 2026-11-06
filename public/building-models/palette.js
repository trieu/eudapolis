/** Accent colour per catalog category (moved verbatim from mapview.js). */
export const BUILDING_CATEGORY_COLORS = Object.freeze({
  housing: "#b4533c",
  industry_logistics: "#64748b",
  local_business: "#d49a24",
  transport_networks: "#2563eb",
  green_space: "#2f855a",
  healthcare: "#dc5151",
  community_services: "#0d9488",
  education: "#3478b9",
  public_transit: "#0891b2",
  emergency_response: "#ea580c",
  public_safety: "#dc2626",
  water_supply: "#0284c7",
  sanitation_waste: "#65a30d",
  energy_utilities: "#ca8a04",
  culture_recreation: "#8b5cf6",
  civic_governance: "#475569",
  digital_connectivity: "#4f46e5",
  food_systems: "#65a30d",
  flood_protection: "#0e7490",
  climate_adaptation: "#059669",
  religion: "#a16207"
});

export const FALLBACK_ACCENT_HEX = "#64748b";

/**
 * Colours every building model can use. Keys double as CityMapView.createMaterial
 * keys, so they stay shared with the materials created before the refactor.
 * Value: [hex, createMaterial options?]
 */
export const SHARED_PALETTE = Object.freeze({
  stone: ["#e6e8e4"],
  dark: ["#334155"],
  roof: ["#b4533c"],
  wood: ["#9a6b43"],
  glass: ["#8dd3e8", { metalness: .18, gloss: 85 }],
  leaf: ["#2f855a"],
  trunk: ["#76543a"],
  white: ["#f8fafc"],
  red: ["#dc5151"],
  gold: ["#e7b94f"],
  blue: ["#3478b9"]
});
