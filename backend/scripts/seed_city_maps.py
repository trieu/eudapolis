"""Seed 35 real-city map anchors with game-scale baseline conditions."""

import csv
import hashlib
import os
import random
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from dotenv import load_dotenv
from sqlalchemy import create_engine, select
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from backend.models.city_map import CityMap
from backend.models.environment_data import EnvironmentData
from backend.models.governance_data import GovernanceData
from backend.models.infrastructure_data import InfrastructureData
from backend.services.city_maps import (
    CITY_MAP_INITIAL_RESILIENCE_KEY,
    CITY_MAP_NAMES_KEY,
    CityMapGrid,
    NaturalArea,
    NaturalAreaType,
    validate_city_map_names,
)
from backend.services.world_baseline import seed_world_baseline


SAMPLE_MAPS = (
    ("riverbend", "Ho Chi Minh City", [5, 5, 6, 6, 5, 4, 4, 5, 5, 5, 5, 5]),
    ("west-bank", "Hanoi", [3, 3, 4, 4, 5, 5, 4, 4, 3, 3, 4, 4]),
    ("east-bank", "Da Nang", [10, 10, 9, 9, 8, 8, 9, 9, 10, 10, 9, 9]),
    ("central-crossing", "Hai Phong", [7, 7, 7, 6, 6, 7, 7, 8, 8, 7, 7, 7]),
    ("meandering-river", "Can Tho", [4, 4, 5, 5, 6, 6, 7, 7, 6, 6, 5, 5]),
)

SAMPLE_MAP_VI_NAMES = {
    "riverbend": "Thành phố Hồ Chí Minh",
    "west-bank": "Hà Nội",
    "east-bank": "Đà Nẵng",
    "central-crossing": "Hải Phòng",
    "meandering-river": "Cần Thơ",
}

NATURAL_PATCHES: tuple[tuple[NaturalAreaType, int, int], ...] = (
    ("forest", 0, 0), ("mountain", 11, 0), ("water", 11, 3),
    ("wetland", 0, 6), ("desert", 11, 6), ("grassland", 0, 9),
)

WORLD_MAPS: tuple[tuple[str, str, NaturalAreaType], ...] = (
    ("emerald-canopy", "Hue", "wetland"),
    ("whispering-grove", "Tokyo", "water"),
    ("jadewood-basin", "Seoul", "forest"),
    ("ancient-greenwild", "Beijing", "desert"),
    ("skyspire-highlands", "Shanghai", "water"),
    ("silver-peak-valley", "Singapore", "forest"),
    ("cloudcrest-reaches", "Bangkok", "wetland"),
    ("stonecrown-basin", "London", "grassland"),
    ("sapphire-lake", "Paris", "grassland"),
    ("azure-mere", "Berlin", "forest"),
    ("moonwater-basin", "Rome", "grassland"),
    ("blue-horizon", "Amsterdam", "water"),
    ("mistmarsh", "Moscow", "forest"),
    ("reedwater-haven", "New York City", "water"),
    ("twilight-marsh", "Los Angeles", "desert"),
    ("heron-wetlands", "Chicago", "grassland"),
    ("golden-dunes", "Toronto", "forest"),
    ("sunstone-expanse", "Vancouver", "forest"),
    ("amber-dune-valley", "Mexico City", "mountain"),
    ("sunrise-sands", "Rio de Janeiro", "forest"),
    ("verdant-meadow", "Buenos Aires", "grassland"),
    ("windflower-plains", "Santiago", "mountain"),
    ("green-horizon", "Bogotá", "mountain"),
    ("dawnfield-prairie", "Cairo", "desert"),
    ("grand-city", "São Paulo", "forest"),
    ("lagos", "Lagos", "wetland"),
    ("nairobi", "Nairobi", "grassland"),
    ("cape-town", "Cape Town", "grassland"),
    ("sydney", "Sydney", "water"),
    ("melbourne", "Melbourne", "grassland"),
)

WORLD_MAP_SIZE_OVERRIDES: dict[str, tuple[int, int]] = {"grand-city": (30, 30)}

WORLD_MAP_VI_NAMES = {
    "emerald-canopy": "Huế",
    "whispering-grove": "Tokyo",
    "jadewood-basin": "Seoul",
    "ancient-greenwild": "Bắc Kinh",
    "skyspire-highlands": "Thượng Hải",
    "silver-peak-valley": "Singapore",
    "cloudcrest-reaches": "Băng Cốc",
    "stonecrown-basin": "London",
    "sapphire-lake": "Paris",
    "azure-mere": "Berlin",
    "moonwater-basin": "Rome",
    "blue-horizon": "Amsterdam",
    "mistmarsh": "Moscow",
    "reedwater-haven": "Thành phố New York",
    "twilight-marsh": "Los Angeles",
    "heron-wetlands": "Chicago",
    "golden-dunes": "Toronto",
    "sunstone-expanse": "Vancouver",
    "amber-dune-valley": "Thành phố Mexico",
    "sunrise-sands": "Rio de Janeiro",
    "verdant-meadow": "Buenos Aires",
    "windflower-plains": "Santiago",
    "green-horizon": "Bogotá",
    "dawnfield-prairie": "Cairo",
    "grand-city": "São Paulo",
    "lagos": "Lagos",
    "nairobi": "Nairobi",
    "cape-town": "Cape Town",
    "sydney": "Sydney",
    "melbourne": "Melbourne",
}
CITY_GEOGRAPHY = {
    "riverbend": ("VNM", "Vietnam", "Ho Chi Minh City", 10.8231, 106.6297, 2095.4, 5),
    "west-bank": ("VNM", "Vietnam", "Hanoi", 21.0285, 105.8542, 3358.6, 12),
    "east-bank": ("VNM", "Vietnam", "Da Nang", 16.0544, 108.2022, 1285.4, 13),
    "central-crossing": ("VNM", "Vietnam", "Hai Phong", 20.8449, 106.6881, 1526.0, 1),
    "meandering-river": ("VNM", "Vietnam", "Can Tho", 10.0452, 105.7469, 1439.2, 1),
    "emerald-canopy": ("VNM", "Vietnam", "Thua Thien Hue", 16.4637, 107.5909, 265.0, 15),
    "whispering-grove": ("JPN", "Japan", "Tokyo Metropolis", 35.6762, 139.6503, 2194.0, 40),
    "jadewood-basin": ("KOR", "South Korea", "Seoul", 37.5665, 126.9780, 605.2, 38),
    "ancient-greenwild": ("CHN", "China", "Beijing", 39.9042, 116.4074, 16410.5, 43),
    "skyspire-highlands": ("CHN", "China", "Shanghai", 31.2304, 121.4737, 6340.5, 4),
    "silver-peak-valley": ("SGP", "Singapore", "Singapore", 1.3521, 103.8198, 734.3, 15),
    "cloudcrest-reaches": ("THA", "Thailand", "Bangkok", 13.7563, 100.5018, 1568.7, 2),
    "stonecrown-basin": ("GBR", "United Kingdom", "England", 51.5072, -0.1276, 1572.0, 11),
    "sapphire-lake": ("FRA", "France", "Ile-de-France", 48.8566, 2.3522, 105.4, 35),
    "azure-mere": ("DEU", "Germany", "Berlin", 52.5200, 13.4050, 891.7, 34),
    "moonwater-basin": ("ITA", "Italy", "Lazio", 41.9028, 12.4964, 1287.0, 21),
    "blue-horizon": ("NLD", "Netherlands", "North Holland", 52.3676, 4.9041, 219.3, -2),
    "mistmarsh": ("RUS", "Russia", "Moscow", 55.7558, 37.6173, 2511.0, 156),
    "reedwater-haven": ("USA", "United States", "New York", 40.7128, -74.0060, 778.2, 10),
    "twilight-marsh": ("USA", "United States", "California", 34.0522, -118.2437, 1215.9, 71),
    "heron-wetlands": ("USA", "United States", "Illinois", 41.8781, -87.6298, 606.1, 181),
    "golden-dunes": ("CAN", "Canada", "Ontario", 43.6532, -79.3832, 630.2, 76),
    "sunstone-expanse": ("CAN", "Canada", "British Columbia", 49.2827, -123.1207, 114.97, 70),
    "amber-dune-valley": ("MEX", "Mexico", "Mexico City", 19.4326, -99.1332, 1485.0, 2240),
    "sunrise-sands": ("BRA", "Brazil", "Rio de Janeiro", -22.9068, -43.1729, 1200.3, 2),
    "verdant-meadow": ("ARG", "Argentina", "Buenos Aires", -34.6037, -58.3816, 203.0, 25),
    "windflower-plains": ("CHL", "Chile", "Santiago Metropolitan Region", -33.4489, -70.6693, 641.0, 570),
    "green-horizon": ("COL", "Colombia", "Bogota D.C.", 4.7110, -74.0721, 1775.0, 2640),
    "dawnfield-prairie": ("EGY", "Egypt", "Cairo Governorate", 30.0444, 31.2357, 606.0, 23),
    "grand-city": ("BRA", "Brazil", "Sao Paulo State", -23.5505, -46.6333, 1521.0, 760),
    "lagos": ("NGA", "Nigeria", "Lagos State", 6.5244, 3.3792, 1171.0, 10),
    "nairobi": ("KEN", "Kenya", "Nairobi County", -1.2921, 36.8219, 696.0, 1795),
    "cape-town": ("ZAF", "South Africa", "Western Cape", -33.9249, 18.4241, 2446.0, 25),
    "sydney": ("AUS", "Australia", "New South Wales", -33.8688, 151.2093, 12368.0, 58),
    "melbourne": ("AUS", "Australia", "Victoria", -37.8136, 144.9631, 9992.0, 31),
}
CITY_POPULAR_WEATHER_CONDITIONS = {
    "riverbend": {
        "hot_season": "heatwave_moderate",
        "wet_season": "heavy_rain_moderate",
        "flood_season": "minimal_flood",
    },
    "west-bank": {
        "summer": "heatwave_moderate",
        "monsoon": "heavy_rain_moderate",
        "cold_season": "cold_wave_mild",
        "typhoon_season": "tropical_cyclone_mild",
    },
    "east-bank": {
        "rainy_season": "heavy_rain_severe",
        "typhoon_season": "tropical_cyclone_moderate",
        "hot_season": "heatwave_mild",
    },
    "central-crossing": {
        "coastal_storms": "tropical_cyclone_moderate",
        "rainy_season": "heavy_rain_moderate",
        "hot_season": "heatwave_mild",
    },
    "meandering-river": {
        "wet_season": "heavy_rain_severe",
        "flood_season": "mild_flood",
        "hot_season": "heatwave_mild",
    },
    "emerald-canopy": {
        "rainy_season": "heavy_rain_severe",
        "typhoon_season": "tropical_cyclone_moderate",
        "flash_floods": "flash_flood_moderate",
        "hot_season": "heatwave_mild",
    },
    "whispering-grove": {
        "summer": "heatwave_moderate",
        "rainy_season": "heavy_rain_severe",
        "typhoon_season": "tropical_cyclone_severe",
        "winter": "cold_wave_mild",
    },
    "jadewood-basin": {
        "summer": "heatwave_moderate",
        "monsoon": "heavy_rain_moderate",
        "winter": "cold_wave_moderate",
        "winter_storms": "winter_storm_mild",
    },
    "ancient-greenwild": {
        "summer": "heatwave_severe",
        "winter": "cold_wave_severe",
        "dust_storms": "dust_storm_mild",
        "dry_season": "drought_mild",
    },
    "skyspire-highlands": {
        "summer": "heatwave_moderate",
        "rainy_season": "heavy_rain_moderate",
        "typhoon_season": "tropical_cyclone_moderate",
        "winter": "cold_wave_mild",
    },
    "silver-peak-valley": {
        "wet_season": "heavy_rain_moderate",
        "thunderstorms": "severe_thunderstorm_mild",
        "hot_season": "heatwave_mild",
    },
    "cloudcrest-reaches": {
        "rainy_season": "heavy_rain_moderate",
        "flood_risk": "flash_flood_moderate",
        "hot_season": "heatwave_moderate",
    },
    "stonecrown-basin": {
        "wet_season": "heavy_rain_moderate",
        "highland_fog": "dense_fog_moderate",
        "cold_nights": "cold_wave_mild",
        "thunderstorms": "severe_thunderstorm_mild",
    },
    "sapphire-lake": {
        "rainy_season": "heavy_rain_mild",
        "fog": "dense_fog_mild",
        "cold_season": "cold_wave_mild",
        "summer": "heatwave_moderate",
    },
    "azure-mere": {
        "summer": "heatwave_severe",
        "dry_season": "drought_moderate",
        "heavy_rain": "heavy_rain_moderate",
        "thunderstorms": "severe_thunderstorm_mild",
    },
    "moonwater-basin": {
        "rainy_weather": "heavy_rain_mild",
        "windy_season": "strong_wind_mild",
        "fog": "dense_fog_mild",
        "cold_weather": "cold_wave_mild",
    },
    "blue-horizon": {
        "wet_season": "heavy_rain_moderate",
        "strong_winds": "strong_wind_mild",
        "fog": "dense_fog_mild",
        "cold_season": "cold_wave_mild",
    },
    "mistmarsh": {
        "winter": "cold_wave_severe",
        "snowstorms": "winter_storm_moderate",
        "windy_season": "strong_wind_moderate",
    },
    "reedwater-haven": {
        "summer": "heatwave_moderate",
        "winter": "cold_wave_moderate",
        "coastal_storms": "tropical_cyclone_mild",
        "heavy_rain": "heavy_rain_moderate",
    },
    "twilight-marsh": {
        "summer": "heatwave_severe",
        "dry_season": "drought_moderate",
        "wildfire_season": "wildfire_smoke_severe",
        "flash_floods": "flash_flood_mild",
    },
    "heron-wetlands": {
        "winter": "cold_wave_severe",
        "snowstorms": "winter_storm_moderate",
        "summer": "heatwave_moderate",
        "thunderstorms": "severe_thunderstorm_mild",
    },
    "golden-dunes": {
        "winter": "winter_storm_moderate",
        "cold_snaps": "cold_wave_moderate",
        "summer": "heatwave_mild",
        "fog": "dense_fog_mild",
    },
    "sunstone-expanse": {
        "wet_season": "heavy_rain_moderate",
        "winter": "winter_storm_mild",
        "strong_winds": "strong_wind_mild",
        "smoke_season": "wildfire_smoke_mild",
    },
    "amber-dune-valley": {
        "summer": "heatwave_moderate",
        "dry_season": "drought_mild",
        "dust_storms": "dust_storm_mild",
        "rainy_season": "heavy_rain_moderate",
    },
    "sunrise-sands": {
        "summer": "heatwave_moderate",
        "dry_season": "drought_moderate",
        "thunderstorms": "severe_thunderstorm_moderate",
        "smoke_season": "wildfire_smoke_mild",
    },
    "verdant-meadow": {
        "summer": "heatwave_moderate",
        "heavy_rain": "heavy_rain_moderate",
        "thunderstorms": "severe_thunderstorm_moderate",
        "strong_wind": "strong_wind_mild",
    },
    "windflower-plains": {
        "summer": "heatwave_moderate",
        "dry_season": "drought_moderate",
        "strong_wind": "strong_wind_mild",
        "wildfire_season": "wildfire_smoke_mild",
    },
    "green-horizon": {
        "wet_season": "heavy_rain_moderate",
        "flood_risk": "flash_flood_moderate",
        "fog": "dense_fog_mild",
        "cold_nights": "cold_wave_mild",
    },
    "dawnfield-prairie": {
        "summer": "heatwave_severe",
        "dust_storms": "dust_storm_moderate",
        "dry_season": "drought_moderate",
        "heavy_rain": "heavy_rain_mild",
    },
    "grand-city": {
        "rainy_season": "heavy_rain_moderate",
        "flash_flooding": "flash_flood_moderate",
        "heat_season": "heatwave_mild",
        "thunderstorms": "severe_thunderstorm_moderate",
    },
    "lagos": {
        "rainy_season": "heavy_rain_severe",
        "river_flooding": "moderate_flood",
        "flash_flooding": "flash_flood_moderate",
        "thunderstorms": "severe_thunderstorm_mild",
    },
    "nairobi": {
        "rainy_season": "heavy_rain_moderate",
        "dry_season": "drought_mild",
        "thunderstorms": "severe_thunderstorm_mild",
        "cool_nights": "cold_wave_mild",
    },
    "cape-town": {
        "dry_season": "drought_moderate",
        "strong_winds": "strong_wind_moderate",
        "wildfire_season": "wildfire_smoke_mild",
        "winter_rain": "heavy_rain_mild",
    },
    "sydney": {
        "summer_heat": "heatwave_moderate",
        "smoke_season": "wildfire_smoke_moderate",
        "dry_season": "drought_mild",
        "coastal_storms": "coastal_storm_surge_mild",
    },
    "melbourne": {
        "summer_heat": "heatwave_moderate",
        "cold_snaps": "cold_wave_mild",
        "thunderstorms": "severe_thunderstorm_moderate",
        "strong_winds": "strong_wind_moderate",
    },
}
COUNTRY_REGIONS = {
    "VNM": "asia", "JPN": "asia", "KOR": "asia", "CHN": "asia",
    "SGP": "asia", "THA": "asia",
    "GBR": "europe", "FRA": "europe", "DEU": "europe",
    "ITA": "europe", "NLD": "europe", "RUS": "europe",
    "USA": "north_america", "CAN": "north_america",
    "MEX": "latin_america", "BRA": "latin_america",
    "ARG": "latin_america", "CHL": "latin_america", "COL": "latin_america",
    "EGY": "africa", "NGA": "africa", "KEN": "africa", "ZAF": "africa",
    "AUS": "oceania",
}

# Population figures below are game-scale district baselines, not full-city census totals.
CITY_DEMOGRAPHICS = {
    "riverbend": (70_000, 3.2, 34.0),
    "west-bank": (65_000, 3.4, 35.0),
    "east-bank": (45_000, 3.1, 36.0),
    "central-crossing": (45_000, 3.3, 36.0),
    "meandering-river": (40_000, 3.2, 35.0),
    "emerald-canopy": (35_000, 3.1, 36.0),
    "whispering-grove": (100_000, 2.1, 47.0),
    "jadewood-basin": (90_000, 2.4, 44.0),
    "ancient-greenwild": (100_000, 2.5, 43.0),
    "skyspire-highlands": (100_000, 2.4, 41.0),
    "silver-peak-valley": (80_000, 3.1, 43.0),
    "cloudcrest-reaches": (80_000, 2.8, 40.0),
    "stonecrown-basin": (80_000, 2.5, 36.0),
    "sapphire-lake": (75_000, 2.1, 40.0),
    "azure-mere": (70_000, 2.0, 43.0),
    "moonwater-basin": (60_000, 2.3, 47.0),
    "blue-horizon": (60_000, 2.1, 40.0),
    "mistmarsh": (80_000, 2.2, 40.0),
    "reedwater-haven": (90_000, 2.6, 39.0),
    "twilight-marsh": (90_000, 2.8, 38.0),
    "heron-wetlands": (75_000, 2.4, 39.0),
    "golden-dunes": (70_000, 2.6, 40.0),
    "sunstone-expanse": (60_000, 2.4, 41.0),
    "amber-dune-valley": (100_000, 3.3, 35.0),
    "sunrise-sands": (80_000, 2.9, 37.0),
    "verdant-meadow": (75_000, 2.5, 38.0),
    "windflower-plains": (75_000, 3.0, 37.0),
    "green-horizon": (80_000, 3.1, 35.0),
    "dawnfield-prairie": (90_000, 4.0, 27.0),
    "grand-city": (100_000, 2.8, 37.0),
    "lagos": (100_000, 4.1, 21.0),
    "nairobi": (75_000, 3.5, 29.0),
    "cape-town": (70_000, 3.4, 34.0),
    "sydney": (80_000, 2.6, 39.0),
    "melbourne": (75_000, 2.6, 38.0),
}

CITY_GROWTH_RATES = {
    "riverbend": 0.009, "west-bank": 0.008, "east-bank": 0.008,
    "central-crossing": 0.008, "meandering-river": 0.009,
    "emerald-canopy": 0.007, "whispering-grove": 0.001,
    "jadewood-basin": 0.003, "ancient-greenwild": 0.002,
    "skyspire-highlands": 0.004, "silver-peak-valley": 0.005,
    "cloudcrest-reaches": 0.004, "stonecrown-basin": 0.010,
    "sapphire-lake": 0.003, "azure-mere": 0.003,
    "moonwater-basin": 0.001, "blue-horizon": 0.005,
    "mistmarsh": 0.002, "reedwater-haven": 0.006,
    "twilight-marsh": 0.008, "heron-wetlands": 0.003,
    "golden-dunes": 0.009, "sunstone-expanse": 0.012,
    "amber-dune-valley": 0.010, "sunrise-sands": 0.006,
    "verdant-meadow": 0.003, "windflower-plains": 0.007,
    "green-horizon": 0.010, "dawnfield-prairie": 0.018,
    "grand-city": 0.007, "lagos": 0.023, "nairobi": 0.022,
    "cape-town": 0.010, "sydney": 0.011, "melbourne": 0.012,
}

REGIONAL_ANNUAL_RATES = {
    "asia": (0.008, 0.004, 0.002),
    "europe": (0.010, 0.006, 0.003),
    "north_america": (0.009, 0.007, 0.002),
    "latin_america": (0.007, 0.003, 0.003),
    "africa": (0.008, 0.003, 0.003),
    "oceania": (0.008, 0.006, 0.003),
}

REGIONAL_BASE_CONDITIONS = {
    "asia": {
        "base_gdp_per_capita": 22_000, "base_employment_rate": 0.93,
        "base_poverty_rate": 0.15, "base_inflation_rate": 0.030,
        "base_food_security_rate": 0.89, "base_water_security_rate": 0.94,
        "base_healthcare_coverage_rate": 0.84, "base_education_access_rate": 0.91,
        "base_electricity_access_rate": 0.97, "base_environmental_quality": 62,
        "base_pollution_level": 34, "base_water_availability": 68,
        "base_natural_resource_level": 58, "base_governance_quality": 66,
        "base_social_cohesion": 68, "base_public_safety": 70, "base_social_trust": 59,
    },
    "europe": {
        "base_gdp_per_capita": 40_000, "base_employment_rate": 0.95,
        "base_poverty_rate": 0.11, "base_inflation_rate": 0.025,
        "base_food_security_rate": 0.97, "base_water_security_rate": 0.99,
        "base_healthcare_coverage_rate": 0.96, "base_education_access_rate": 0.98,
        "base_electricity_access_rate": 0.995, "base_environmental_quality": 73,
        "base_pollution_level": 22, "base_water_availability": 82,
        "base_natural_resource_level": 55, "base_governance_quality": 78,
        "base_social_cohesion": 72, "base_public_safety": 78, "base_social_trust": 64,
    },
    "north_america": {
        "base_gdp_per_capita": 46_000, "base_employment_rate": 0.94,
        "base_poverty_rate": 0.12, "base_inflation_rate": 0.030,
        "base_food_security_rate": 0.95, "base_water_security_rate": 0.98,
        "base_healthcare_coverage_rate": 0.91, "base_education_access_rate": 0.96,
        "base_electricity_access_rate": 0.99, "base_environmental_quality": 66,
        "base_pollution_level": 30, "base_water_availability": 78,
        "base_natural_resource_level": 60, "base_governance_quality": 73,
        "base_social_cohesion": 68, "base_public_safety": 74, "base_social_trust": 59,
    },
    "latin_america": {
        "base_gdp_per_capita": 20_000, "base_employment_rate": 0.92,
        "base_poverty_rate": 0.20, "base_inflation_rate": 0.040,
        "base_food_security_rate": 0.88, "base_water_security_rate": 0.92,
        "base_healthcare_coverage_rate": 0.82, "base_education_access_rate": 0.89,
        "base_electricity_access_rate": 0.96, "base_environmental_quality": 61,
        "base_pollution_level": 37, "base_water_availability": 69,
        "base_natural_resource_level": 70, "base_governance_quality": 62,
        "base_social_cohesion": 68, "base_public_safety": 65, "base_social_trust": 54,
    },
    "africa": {
        "base_gdp_per_capita": 13_000, "base_employment_rate": 0.88,
        "base_poverty_rate": 0.25, "base_inflation_rate": 0.040,
        "base_food_security_rate": 0.75, "base_water_security_rate": 0.84,
        "base_healthcare_coverage_rate": 0.68, "base_education_access_rate": 0.78,
        "base_electricity_access_rate": 0.82, "base_environmental_quality": 57,
        "base_pollution_level": 36, "base_water_availability": 60,
        "base_natural_resource_level": 70, "base_governance_quality": 56,
        "base_social_cohesion": 63, "base_public_safety": 55, "base_social_trust": 49,
    },
    "oceania": {
        "base_gdp_per_capita": 43_000, "base_employment_rate": 0.95,
        "base_poverty_rate": 0.10, "base_inflation_rate": 0.030,
        "base_food_security_rate": 0.97, "base_water_security_rate": 0.99,
        "base_healthcare_coverage_rate": 0.95, "base_education_access_rate": 0.97,
        "base_electricity_access_rate": 0.995, "base_environmental_quality": 75,
        "base_pollution_level": 20, "base_water_availability": 85,
        "base_natural_resource_level": 64, "base_governance_quality": 78,
        "base_social_cohesion": 76, "base_public_safety": 80, "base_social_trust": 67,
    },
}


def city_base_profile(key: str) -> dict[str, int | float]:
    """Build a coherent game-scale baseline from the city and regional profile."""
    location = CITY_GEOGRAPHY.get(key)
    city_data = CITY_DEMOGRAPHICS.get(key)
    growth = CITY_GROWTH_RATES.get(key)
    if location is None or city_data is None or growth is None:
        raise ValueError(f"No baseline data is configured for city map {key}")
    country_code = location[0]
    region_group = COUNTRY_REGIONS[country_code]
    death_rate, immigration_rate, emigration_rate = REGIONAL_ANNUAL_RATES[region_group]
    population, household_size, median_age = city_data
    birth_rate = growth + death_rate - immigration_rate + emigration_rate
    if not 0 <= birth_rate <= 0.2:
        raise ValueError(f"City-map birth rate is outside supported bounds: {key}")
    return {
        "base_year": 2025,
        "base_population": population,
        "base_population_growth_rate": growth,
        "base_birth_rate": birth_rate,
        "base_death_rate": death_rate,
        "base_immigration_rate": immigration_rate,
        "base_emigration_rate": emigration_rate,
        "base_average_household_size": household_size,
        "base_median_age": median_age,
        "base_housing_units": round(population / household_size / 0.95),
        **REGIONAL_BASE_CONDITIONS[region_group],
    }


TERRAIN_TYPES: tuple[NaturalAreaType, ...] = (
    "forest", "mountain", "water", "wetland", "desert", "grassland"
)


def city_map_geography(key: str) -> dict[str, str | float]:
    """Return the geographic identity associated with one real seed city."""
    location = CITY_GEOGRAPHY.get(key)
    if location is None:
        raise ValueError(f"No geographic identity is configured for city map {key}")
    country_code, country_name, region, latitude, longitude, area_km2, elevation_m = location
    return {
        "country_code": country_code,
        "country_name": country_name,
        "region": region,
        "latitude": latitude,
        "longitude": longitude,
        "area_km2": area_km2,
        "elevation_m": elevation_m,
    }


def initial_resilience_for_geography(latitude: float, longitude: float) -> int:
    """Return a reproducible map-specific initial resilience score from coordinates."""
    location_seed = hashlib.sha256(
        f"eudapolis:initial-resilience:v1:{latitude:.6f},{longitude:.6f}".encode("utf-8")
    ).digest()
    return random.Random(int.from_bytes(location_seed, "big")).randint(1, 30)


def create_world_grid(key: str, dominant: NaturalAreaType) -> CityMapGrid:
    """Generate a stable, varied grid for one named landscape."""
    if not isinstance(key, str) or not key.strip() or dominant not in TERRAIN_TYPES:
        raise ValueError("A world key and supported dominant terrain are required")
    seed = hashlib.sha256(f"eudapolis:world-grid:v1:{key}".encode("utf-8")).digest()
    rng = random.Random(int.from_bytes(seed, "big"))
    size = WORLD_MAP_SIZE_OVERRIDES.get(key)
    width, height = size if size is not None else (rng.randint(15, 30), rng.randint(12, 30))
    column = rng.randint(4, width - 5)
    river = []
    for row in range(height):
        if row and rng.random() < 0.55:
            column = max(3, min(width - 4, column + rng.choice((-1, 1))))
        river.append(column)

    candidates = [
        (x, y) for y in range(height) for x in range(width)
        if x != river[y] and y not in (2, 5, 8, 10) and x not in (2, 6, 10, 13)
    ]
    target = min(len(candidates) // 3, round(width * height * rng.uniform(.12, .18)))
    counts = {kind: 2 for kind in TERRAIN_TYPES}
    remaining = target - len(TERRAIN_TYPES) * 2
    counts[dominant] += remaining // 2
    others: list[NaturalAreaType] = [kind for kind in TERRAIN_TYPES if kind != dominant]
    rng.shuffle(others)
    for index in range(remaining - remaining // 2):
        counts[others[index % len(others)]] += 1
    areas = []
    ordered_types: list[NaturalAreaType] = [dominant, *others]
    for kind in ordered_types:
        center = rng.choice(candidates)
        rng.shuffle(candidates)
        nearest = sorted(candidates, key=lambda point: (
            abs(point[0] - center[0]) + abs(point[1] - center[1])
        ))[:counts[kind]]
        areas.extend(NaturalArea(x=x, y=y, type=kind) for x, y in nearest)
        used = set(nearest)
        candidates = [point for point in candidates if point not in used]
    return CityMapGrid(width=width, height=height, cell_size=1.18, river=river, natural_areas=areas)


def _validate_popular_weather_names() -> None:
    """Keep city conditions aligned with WeatherData.name in the seed catalog."""
    catalog_path = Path(__file__).resolve().parents[2] / "data" / "seed" / "edp_weather_data.csv"
    with catalog_path.open(encoding="utf-8", newline="") as source:
        weather_names = {row["name"] for row in csv.DictReader(source)}
    configured_names = {
        profile_name
        for conditions in CITY_POPULAR_WEATHER_CONDITIONS.values()
        for profile_name in conditions.values()
    }
    unknown_names = sorted(configured_names - weather_names)
    if unknown_names:
        raise RuntimeError(
            "City maps reference missing WeatherData names: " + ", ".join(unknown_names)
        )


def upsert_sample_city_maps(db: Session) -> None:
    """Insert the original samples and generated worlds, preserving existing records."""
    _validate_popular_weather_names()
    dialect = db.get_bind().dialect.name
    if dialect == "postgresql":
        insert = postgres_insert
    elif dialect == "sqlite":
        insert = sqlite_insert
    else:
        raise ValueError(f"Unsupported database dialect for city map seeding: {dialect}")

    records = []
    for key, name, river in SAMPLE_MAPS:
        areas = [
            NaturalArea(x=x, y=y, type=kind)
            for kind, left, top in NATURAL_PATCHES
            for y in range(top, min(top + 2, 12))
            for x in range(left, min(left + 2, 15))
            if x != river[y] and y not in (2, 5, 8, 10) and x not in (2, 6, 10, 13)
        ]
        grid = CityMapGrid(width=15, height=12, cell_size=1.18, river=river, natural_areas=areas)
        records.append({
            "id": str(uuid5(NAMESPACE_URL, f"eudapolis:sample-city-map:nature-v1:{key}")),
            "name": name,
            **city_map_geography(key),
            **city_base_profile(key),
            "popular_weather_conditions": CITY_POPULAR_WEATHER_CONDITIONS[key],
            "metadata_json": {
                "grid": grid.model_dump(),
                CITY_MAP_INITIAL_RESILIENCE_KEY: initial_resilience_for_geography(
                    CITY_GEOGRAPHY[key][3], CITY_GEOGRAPHY[key][4]
                ),
                CITY_MAP_NAMES_KEY: validate_city_map_names({"vi": SAMPLE_MAP_VI_NAMES[key]}),
                "baseline_data_kind": "synthetic_game_scale",
                "weather_conditions_note": (
                    "Representative WeatherData.name profiles; not occurrence probabilities."
                ),
            },
        })
    for key, name, dominant in WORLD_MAPS:
        grid = create_world_grid(key, dominant)
        records.append({
            "id": str(uuid5(NAMESPACE_URL, f"eudapolis:sample-city-map:world-v1:{key}")),
            "name": name,
            **city_map_geography(key),
            **city_base_profile(key),
            "popular_weather_conditions": CITY_POPULAR_WEATHER_CONDITIONS[key],
            "metadata_json": {
                "grid": grid.model_dump(),
                CITY_MAP_INITIAL_RESILIENCE_KEY: initial_resilience_for_geography(
                    CITY_GEOGRAPHY[key][3], CITY_GEOGRAPHY[key][4]
                ),
                CITY_MAP_NAMES_KEY: validate_city_map_names({"vi": WORLD_MAP_VI_NAMES[key]}),
                "baseline_data_kind": "synthetic_game_scale",
                "weather_conditions_note": (
                    "Representative WeatherData.name profiles; not occurrence probabilities."
                ),
            },
        })

    statement = insert(CityMap).values(records)
    db.execute(statement.on_conflict_do_nothing(index_elements=[CityMap.id]))
    for record in records:
        existing = db.get(CityMap, record["id"])
        if existing is None or not isinstance(existing.metadata_json, dict):
            continue
        metadata_updates = {}
        if CITY_MAP_INITIAL_RESILIENCE_KEY not in existing.metadata_json:
            metadata_updates[CITY_MAP_INITIAL_RESILIENCE_KEY] = record["metadata_json"][
                CITY_MAP_INITIAL_RESILIENCE_KEY
            ]
        existing_names = existing.metadata_json.get(CITY_MAP_NAMES_KEY)
        if not isinstance(existing_names, dict) or "vi" not in existing_names:
            metadata_updates[CITY_MAP_NAMES_KEY] = {
                **(existing_names if isinstance(existing_names, dict) else {}),
                **record["metadata_json"][CITY_MAP_NAMES_KEY],
            }
        if any(existing.metadata_json.get(key) != value for key, value in metadata_updates.items()):
            existing.metadata_json = {**existing.metadata_json, **metadata_updates}


def seed_world_baselines(db: Session) -> None:
    """Create missing version-one domain baselines without overwriting data."""
    for city_map in db.scalars(select(CityMap).order_by(CityMap.id)):
        seed_world_baseline(db, city_map)


def main() -> None:
    """Load database configuration and seed the sample maps."""
    load_dotenv()
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise RuntimeError("DATABASE_URL must be set")

    engine = create_engine(database_url, pool_pre_ping=True)
    try:
        CityMap.metadata.create_all(
            engine,
            tables=[
                CityMap.metadata.tables[CityMap.__tablename__],
                CityMap.metadata.tables[InfrastructureData.__tablename__],
                CityMap.metadata.tables[EnvironmentData.__tablename__],
                CityMap.metadata.tables[GovernanceData.__tablename__],
            ],
        )
        with Session(engine) as db, db.begin():
            upsert_sample_city_maps(db)
            seed_world_baselines(db)
        print(
            f"Seeded {len(SAMPLE_MAPS) + len(WORLD_MAPS)} sample city maps; "
            "existing maps were preserved. World Model baselines are seeded."
        )
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
