# Eudapolis Building Catalog & Investment System

**Technical specification**  
**Catalog schema:** `3.0.0`
**Source:** `data/seed/catalog.json`
**Catalog size:** 21 categories and 108 buildings

## 1. Purpose and scope

This document describes the Eudapolis building catalog, its 21 city-development categories, the 108 buildings currently defined, and the relationship between category investment, building construction, lesson unlocks, and city outcomes.

The catalog is data for a city-building simulation. It defines classifications and numerical parameters; it does not, by itself, define every formula used by the simulation engine. In particular, the catalog does not specify how building effects are aggregated over time, how capacity is consumed, or how distance and events modify effects.

## 2. Core simulation dimensions

The catalog uses three city outcome dimensions in a fixed order:

| Position | Key | Player-facing outcome |
|---:|---|---|
| 1 | `health` | Health |
| 2 | `wealth` | Wealth |
| 3 | `happiness` | Happiness |

Every `impacts` array must contain exactly three values and must follow this order. Do not reorder the dimensions without migrating all category and building records and the simulation engine.

### Two different impact scales

The catalog deliberately distinguishes category impact weights from building simulation modifiers:

- **Category `impacts`** use a non-negative 0–3 scale. They describe relative importance and seed lesson impact scores. The simulation scales those scores by mastery and caps their combined contribution to each metric at ±10.
- **Building `impacts`** are signed modifiers consumed by the game engine; the observed range is -30 to 55. The original eight building types use dedicated formulas, while other buildings use a population-scaled generic formula. Values may be positive or negative and must not be compared directly with category weights.

Example: a category impact of `[3, 0, 1]` means the category is primarily associated with Health, with a secondary relationship to Happiness. A building impact of `[45, 0, 0]` is an engine-level modifier, not a category weight.

## 3. Catalog structure

The JSON root contains five keys:

| Root key | Purpose |
|---|---|
| `schemaVersion` | Version identifier for the catalog structure. Current value: `3.0.0`. |
| `impactModel` | Defines outcome dimension order and the distinction between category weights and building modifiers. |
| `costModel` | Documents the difference between category investment cost and individual building construction cost. |
| `categories` | The 21 category definitions used for investment and lesson-based unlock mapping. |
| `buildings` | The 108 placeable building definitions. |

### 3.1 Category record

Each category contains:

| Field | Type | Meaning |
|---|---|---|
| `id` | string | Stable category identifier used by building references. |
| `en` | string | English display name. |
| `vi` | string | Vietnamese display name. |
| `energyCost` | integer | Planning reference for a possible category investment; not charged by the current game. |
| `impacts` | integer[3] | Relative category weights in Health, Wealth, Happiness order; each value is 0–3. |
| `tradeoffs.en` | string | English description of possible costs, constraints, or unintended effects. |
| `tradeoffs.vi` | string | Vietnamese equivalent of the trade-off description. |

### 3.2 Building record

Each building contains the following fields:

| Field | Type | Meaning |
|---|---|---|
| `id` | string | Unique building identifier. |
| `en` / `vi` | string | English and Vietnamese display names. |
| `icon` | string | Emoji icon used by the game UI. |
| `cost` | integer | Energy deducted when this building is placed. |
| `unlock` | integer | Category array index required to unlock the building; `-1` means initially available. |
| `unlockCategoryId` | string or null | Stable category ID corresponding to `unlock`; null for the initially available building. |
| `category` | string | Stable category ID identifying the building category. |
| `capacity` | integer | Factory and market capacity contribute to employment; market capacity also provides market-service coverage; clinic, hall and school capacity provide their named services. Other uses are defined by simulation/weather systems; capacity is a synthetic game value, not real-world facility throughput. |
| `residents` | number | Home-equivalent population multiplier; multiplied by `people_per_home` and demographic growth. |
| `impacts` | integer[3] | Signed building modifiers in Health, Wealth, Happiness order. |

The catalog includes all these fields on all 108 building records. A value of `0` is a valid catalog value; the engine must define whether it means “none”, “not applicable”, or another explicit behavior for `capacity` and `residents`.

## 4. The 21 building categories

`energyCost` is a planning reference for a possible category investment, separate from the construction cost of any building. The current game does not charge it. Category trade-offs are educational planning context, not a list of simulated mechanics.

| # | Category ID | English | Vietnamese | Investment energy | Category impacts (H/W/Hap) | Buildings |
|---:|---|---|---|---:|---:|---:|
| 0 | `housing` | Housing and neighbourhoods | Nhà ở và khu dân cư | 3 | `H 2 / W 1 / Hap 2` | 6 |
| 1 | `local_business` | Local businesses and markets | Kinh doanh địa phương và chợ | 2 | `H 0 / W 2 / Hap 2` | 7 |
| 2 | `industry_logistics` | Industry and logistics | Công nghiệp và logistics | 4 | `H 0 / W 3 / Hap 0` | 5 |
| 3 | `transport_networks` | Roads and transport infrastructure | Đường sá và hạ tầng giao thông | 3 | `H 1 / W 2 / Hap 1` | 5 |
| 4 | `public_transit` | Public transportation | Giao thông công cộng | 4 | `H 1 / W 2 / Hap 2` | 4 |
| 5 | `green_space` | Parks, forests and green spaces | Công viên, rừng và không gian xanh | 2 | `H 2 / W 0 / Hap 2` | 5 |
| 6 | `healthcare` | Healthcare and medical facilities | Y tế và cơ sở chăm sóc sức khỏe | 4 | `H 3 / W 0 / Hap 1` | 4 |
| 7 | `education` | Education and skills development | Giáo dục và phát triển kỹ năng | 3 | `H 2 / W 2 / Hap 1` | 6 |
| 8 | `community_services` | Community and social services | Dịch vụ cộng đồng và an sinh xã hội | 2 | `H 1 / W 0 / Hap 3` | 3 |
| 9 | `culture_recreation` | Culture, sports and recreation | Văn hóa, thể thao và giải trí | 2 | `H 0 / W 1 / Hap 3` | 5 |
| 10 | `water_supply` | Clean water and water infrastructure | Nước sạch và hạ tầng cấp nước | 4 | `H 3 / W 0 / Hap 1` | 4 |
| 11 | `sanitation_waste` | Sanitation, sewage and waste management | Vệ sinh môi trường, thoát nước và xử lý rác thải | 3 | `H 3 / W 0 / Hap 0` | 3 |
| 12 | `energy_utilities` | Energy and utility infrastructure | Năng lượng và hạ tầng tiện ích | 5 | `H 1 / W 3 / Hap 0` | 5 |
| 13 | `emergency_response` | Emergency and disaster response | Ứng phó khẩn cấp và thiên tai | 4 | `H 2 / W 0 / Hap 2` | 5 |
| 14 | `public_safety` | Public safety and security | An ninh và an toàn công cộng | 3 | `H 1 / W 0 / Hap 2` | 4 |
| 15 | `food_systems` | Food production and distribution | Sản xuất và phân phối thực phẩm | 3 | `H 2 / W 2 / Hap 1` | 4 |
| 16 | `flood_protection` | Flood control and drainage infrastructure | Chống ngập và hạ tầng thoát nước | 5 | `H 3 / W 1 / Hap 1` | 5 |
| 17 | `climate_adaptation` | Climate adaptation and environmental protection | Thích ứng khí hậu và bảo vệ môi trường | 4 | `H 2 / W 1 / Hap 2` | 4 |
| 18 | `digital_connectivity` | Digital infrastructure and connectivity | Hạ tầng số và kết nối Internet | 3 | `H 1 / W 2 / Hap 1` | 5 |
| 19 | `civic_governance` | Public administration and civic infrastructure | Quản trị công và hạ tầng hành chính | 3 | `H 1 / W 2 / Hap 2` | 5 |
| 20 | `religion` | Faith and places of worship | Tín ngưỡng và nơi thờ tự | 2 | `H 1 / W 0 / Hap 3` | 14 |

### 4.1 Category descriptions and trade-offs

#### 0. Housing and neighbourhoods (`housing`)
- **Vietnamese:** Nhà ở và khu dân cư
- **Investment energy:** 3
- **Category impacts (H/W/Hap):** `H 2 / W 1 / Hap 2`
- **Trade-off:** Poorly planned growth can increase urban sprawl and demand for infrastructure.
- **Đánh đổi:** Phát triển thiếu quy hoạch có thể gây đô thị hóa dàn trải và tăng áp lực hạ tầng.

#### 1. Local businesses and markets (`local_business`)
- **Vietnamese:** Kinh doanh địa phương và chợ
- **Investment energy:** 2
- **Category impacts (H/W/Hap):** `H 0 / W 2 / Hap 2`
- **Trade-off:** Benefits depend on local demand and accessibility; commercial growth can increase land costs.
- **Đánh đổi:** Hiệu quả phụ thuộc vào nhu cầu và khả năng tiếp cận; thương mại phát triển có thể làm tăng giá đất.

#### 2. Industry and logistics (`industry_logistics`)
- **Vietnamese:** Công nghiệp và logistics
- **Investment energy:** 4
- **Category impacts (H/W/Hap):** `H 0 / W 3 / Hap 0`
- **Trade-off:** Creates employment and economic output but may increase pollution and resource consumption.
- **Đánh đổi:** Tạo việc làm và giá trị kinh tế nhưng có thể làm tăng ô nhiễm và tiêu thụ tài nguyên.

#### 3. Roads and transport infrastructure (`transport_networks`)
- **Vietnamese:** Đường sá và hạ tầng giao thông
- **Investment energy:** 3
- **Category impacts (H/W/Hap):** `H 1 / W 2 / Hap 1`
- **Trade-off:** Improves connectivity but can cause congestion, pollution and land consumption.
- **Đánh đổi:** Cải thiện kết nối nhưng có thể gây ùn tắc, ô nhiễm và chiếm dụng đất.

#### 4. Public transportation (`public_transit`)
- **Vietnamese:** Giao thông công cộng
- **Investment energy:** 4
- **Category impacts (H/W/Hap):** `H 1 / W 2 / Hap 2`
- **Trade-off:** Reduces dependence on private vehicles but requires substantial investment and sufficient ridership.
- **Đánh đổi:** Giảm phụ thuộc vào phương tiện cá nhân nhưng cần vốn đầu tư lớn và lượng hành khách đủ cao.

#### 5. Parks, forests and green spaces (`green_space`)
- **Vietnamese:** Công viên, rừng và không gian xanh
- **Investment energy:** 2
- **Category impacts (H/W/Hap):** `H 2 / W 0 / Hap 2`
- **Trade-off:** Improves environmental quality and wellbeing but requires land and ongoing maintenance.
- **Đánh đổi:** Cải thiện môi trường và chất lượng sống nhưng cần diện tích đất và chi phí duy trì.

#### 6. Healthcare and medical facilities (`healthcare`)
- **Vietnamese:** Y tế và cơ sở chăm sóc sức khỏe
- **Investment energy:** 4
- **Category impacts (H/W/Hap):** `H 3 / W 0 / Hap 1`
- **Trade-off:** Improves public health but requires operating budgets, staff and sufficient capacity.
- **Đánh đổi:** Nâng cao sức khỏe cộng đồng nhưng cần ngân sách vận hành, nhân lực và năng lực phục vụ phù hợp.

#### 7. Education and skills development (`education`)
- **Vietnamese:** Giáo dục và phát triển kỹ năng
- **Investment energy:** 3
- **Category impacts (H/W/Hap):** `H 2 / W 2 / Hap 1`
- **Trade-off:** Builds long-term human capital, but benefits take time and require adequate school capacity.
- **Đánh đổi:** Phát triển nguồn nhân lực dài hạn nhưng cần thời gian để phát huy hiệu quả và đủ năng lực trường học.

#### 8. Community and social services (`community_services`)
- **Vietnamese:** Dịch vụ cộng đồng và an sinh xã hội
- **Investment energy:** 2
- **Category impacts (H/W/Hap):** `H 1 / W 0 / Hap 3`
- **Trade-off:** Strengthens social wellbeing but requires sustained funding as the population grows.
- **Đánh đổi:** Tăng cường phúc lợi xã hội nhưng cần nguồn ngân sách ổn định khi dân số tăng.

#### 9. Culture, sports and recreation (`culture_recreation`)
- **Vietnamese:** Văn hóa, thể thao và giải trí
- **Investment energy:** 2
- **Category impacts (H/W/Hap):** `H 0 / W 1 / Hap 3`
- **Trade-off:** Improves quality of life and cultural identity; benefits depend on public accessibility.
- **Đánh đổi:** Nâng cao chất lượng sống và bản sắc văn hóa; hiệu quả phụ thuộc vào khả năng tiếp cận của người dân.

#### 10. Clean water and water infrastructure (`water_supply`)
- **Vietnamese:** Nước sạch và hạ tầng cấp nước
- **Investment energy:** 4
- **Category impacts (H/W/Hap):** `H 3 / W 0 / Hap 1`
- **Trade-off:** Essential for public health but depends on reliable water sources and infrastructure maintenance.
- **Đánh đổi:** Thiết yếu đối với sức khỏe cộng đồng nhưng phụ thuộc vào nguồn nước ổn định và bảo trì hạ tầng.

#### 11. Sanitation, sewage and waste management (`sanitation_waste`)
- **Vietnamese:** Vệ sinh môi trường, thoát nước và xử lý rác thải
- **Investment energy:** 3
- **Category impacts (H/W/Hap):** `H 3 / W 0 / Hap 0`
- **Trade-off:** Reduces pollution and disease risks but requires effective collection and treatment systems.
- **Đánh đổi:** Giảm ô nhiễm và nguy cơ dịch bệnh nhưng cần hệ thống thu gom và xử lý hiệu quả.

#### 12. Energy and utility infrastructure (`energy_utilities`)
- **Vietnamese:** Năng lượng và hạ tầng tiện ích
- **Investment energy:** 5
- **Category impacts (H/W/Hap):** `H 1 / W 3 / Hap 0`
- **Trade-off:** Supports economic activity but fossil-fuel-based energy can increase emissions and pollution.
- **Đánh đổi:** Hỗ trợ hoạt động kinh tế nhưng năng lượng hóa thạch có thể làm tăng phát thải và ô nhiễm.

#### 13. Emergency and disaster response (`emergency_response`)
- **Vietnamese:** Ứng phó khẩn cấp và thiên tai
- **Investment energy:** 4
- **Category impacts (H/W/Hap):** `H 2 / W 0 / Hap 2`
- **Trade-off:** Reduces disaster losses but effectiveness depends on coverage, accessibility and response time.
- **Đánh đổi:** Giảm thiệt hại do thiên tai nhưng hiệu quả phụ thuộc vào phạm vi phục vụ, khả năng tiếp cận và thời gian ứng cứu.

#### 14. Public safety and security (`public_safety`)
- **Vietnamese:** An ninh và an toàn công cộng
- **Investment energy:** 3
- **Category impacts (H/W/Hap):** `H 1 / W 0 / Hap 2`
- **Trade-off:** Improves perceived safety but requires responsible management and sustained investment.
- **Đánh đổi:** Cải thiện cảm giác an toàn nhưng cần quản lý có trách nhiệm và đầu tư liên tục.

#### 15. Food production and distribution (`food_systems`)
- **Vietnamese:** Sản xuất và phân phối thực phẩm
- **Investment energy:** 3
- **Category impacts (H/W/Hap):** `H 2 / W 2 / Hap 1`
- **Trade-off:** Improves food security and local employment but can increase land and water demand.
- **Đánh đổi:** Tăng cường an ninh lương thực và việc làm địa phương nhưng có thể làm tăng nhu cầu đất và nước.

#### 16. Flood control and drainage infrastructure (`flood_protection`)
- **Vietnamese:** Chống ngập và hạ tầng thoát nước
- **Investment energy:** 5
- **Category impacts (H/W/Hap):** `H 3 / W 1 / Hap 1`
- **Trade-off:** Reduces flood damage but requires significant capital investment and regular maintenance.
- **Đánh đổi:** Giảm thiệt hại do ngập lụt nhưng đòi hỏi vốn đầu tư lớn và bảo trì thường xuyên.

#### 17. Climate adaptation and environmental protection (`climate_adaptation`)
- **Vietnamese:** Thích ứng khí hậu và bảo vệ môi trường
- **Investment energy:** 4
- **Category impacts (H/W/Hap):** `H 2 / W 1 / Hap 2`
- **Trade-off:** Improves long-term resilience but benefits may take time to materialize.
- **Đánh đổi:** Cải thiện khả năng chống chịu dài hạn nhưng lợi ích có thể cần thời gian mới thể hiện rõ.

#### 18. Digital infrastructure and connectivity (`digital_connectivity`)
- **Vietnamese:** Hạ tầng số và kết nối Internet
- **Investment energy:** 3
- **Category impacts (H/W/Hap):** `H 1 / W 2 / Hap 1`
- **Trade-off:** Improves access to information and economic opportunities but requires reliable infrastructure and affordable access.
- **Đánh đổi:** Cải thiện khả năng tiếp cận thông tin và cơ hội kinh tế nhưng cần hạ tầng ổn định và chi phí phù hợp.

#### 19. Public administration and civic infrastructure (`civic_governance`)
- **Vietnamese:** Quản trị công và hạ tầng hành chính
- **Investment energy:** 3
- **Category impacts (H/W/Hap):** `H 1 / W 2 / Hap 2`
- **Trade-off:** Improves coordination and public services but depends on institutional capacity and public trust.
- **Đánh đổi:** Cải thiện điều phối và dịch vụ công nhưng phụ thuộc vào năng lực thể chế và niềm tin của người dân.

#### 20. Faith and places of worship (`religion`)
- **Vietnamese:** Tín ngưỡng và nơi thờ tự
- **Investment energy:** 2
- **Category impacts (H/W/Hap):** `H 1 / W 0 / Hap 3`
- **Trade-off:** Places of worship provide space for community and devotion but require land and ongoing maintenance.
- **Đánh đổi:** Nơi thờ tự tạo không gian cho cộng đồng và sinh hoạt tín ngưỡng nhưng cần đất và chi phí duy trì.

## 5. Building inventory and category mapping

All buildings are grouped below by their `category` value. The category ID must match one of the 21 category IDs exactly.

### Housing and neighbourhoods (`housing`) — 6 building(s)

| Building ID | English / Vietnamese | Build cost | Unlock | Capacity | Residents | Building impacts (H/W/Hap) |
|---|---|---:|---|---:|---:|---:|
| `home` | Home / Nhà 🏠 | 2 | Initially available | 0 | 1 | `H 0 / W 0 / Hap 0` |
| `apartment` | Apartment building / Chung cư 🏢 | 6 | `0` / `housing` | 0 | 4 | `H 2 / W 1 / Hap 1` |
| `social_housing` | Affordable housing / Nhà ở giá phải chăng 🏘️ | 4 | `0` / `housing` | 0 | 2 | `H 3 / W 0 / Hap 2` |
| `shelter` | Emergency shelter / Nơi trú ẩn khẩn cấp 🏠 | 4 | `0` / `housing` | 0 | 1 | `H 3 / W 0 / Hap 1` |
| `townhouse` | Townhouse / Nhà phố 🏘️ | 4 | `0` / `housing` | 0 | 2 | `H 3 / W 0 / Hap 2` |
| `student_housing` | Student housing / Ký túc xá sinh viên 🏠 | 4 | `0` / `housing` | 0 | 1 | `H 3 / W 0 / Hap 1` |

### Local businesses and markets (`local_business`) — 7 building(s)

| Building ID | English / Vietnamese | Build cost | Unlock | Capacity | Residents | Building impacts (H/W/Hap) |
|---|---|---:|---|---:|---:|---:|
| `market` | Market / Chợ 🏪 | 4 | `1` / `local_business` | 8 | 0 | `H 0 / W 15 / Hap 20` |
| `office` | Office / Văn phòng 🏢 | 4 | `1` / `local_business` | 0 | 0 | `H 0 / W 3 / Hap 0` |
| `shop` | Neighborhood shop / Cửa hàng khu phố 🛍️ | 3 | `1` / `local_business` | 0 | 0 | `H 0 / W 2 / Hap 1` |
| `restaurant` | Restaurant / Nhà hàng 🍽️ | 3 | `1` / `local_business` | 0 | 0 | `H 0 / W 1 / Hap 2` |
| `hotel` | Hotel / Khách sạn 🏨 | 5 | `1` / `local_business` | 0 | 0 | `H 0 / W 3 / Hap 1` |
| `bank` | Bank / Ngân hàng 🏦 | 4 | `1` / `local_business` | 0 | 0 | `H 0 / W 4 / Hap -1` |
| `supermarket` | Supermarket / Siêu thị 🛒 | 4 | `1` / `local_business` | 0 | 0 | `H 1 / W 2 / Hap 1` |

### Industry and logistics (`industry_logistics`) — 5 building(s)

| Building ID | English / Vietnamese | Build cost | Unlock | Capacity | Residents | Building impacts (H/W/Hap) |
|---|---|---:|---|---:|---:|---:|
| `factory` | Factory / Nhà máy 🏭 | 4 | `2` / `industry_logistics` | 12 | 0 | `H -30 / W 55 / Hap -25` |
| `warehouse` | Warehouse / Kho hàng 📦 | 4 | `2` / `industry_logistics` | 0 | 0 | `H -1 / W 3 / Hap 0` |
| `workshop` | Workshop / Xưởng sản xuất 🔧 | 3 | `2` / `industry_logistics` | 0 | 0 | `H -1 / W 2 / Hap 0` |
| `distribution_center` | Distribution center / Trung tâm phân phối 📦 | 4 | `2` / `industry_logistics` | 0 | 0 | `H -1 / W 3 / Hap 0` |
| `repair_workshop` | Repair workshop / Xưởng sửa chữa 🔧 | 3 | `2` / `industry_logistics` | 0 | 0 | `H -1 / W 2 / Hap 0` |

### Roads and transport infrastructure (`transport_networks`) — 5 building(s)

| Building ID | English / Vietnamese | Build cost | Unlock | Capacity | Residents | Building impacts (H/W/Hap) |
|---|---|---:|---|---:|---:|---:|
| `bridge` | Bridge / Cầu 🌉 | 6 | `3` / `transport_networks` | 0 | 0 | `H 0 / W 0 / Hap 15` |
| `airport` | Airport / Sân bay ✈️ | 8 | `3` / `transport_networks` | 0 | 0 | `H -2 / W 5 / Hap 0` |
| `port` | Port / Cảng 🚢 | 7 | `3` / `transport_networks` | 0 | 0 | `H -1 / W 4 / Hap 0` |
| `freight_terminal` | Freight terminal / Ga hàng hóa 🚚 | 7 | `3` / `transport_networks` | 0 | 0 | `H -1 / W 4 / Hap 0` |
| `ferry_terminal` | Ferry terminal / Bến phà ⛴️ | 7 | `3` / `transport_networks` | 0 | 0 | `H -1 / W 4 / Hap 0` |

### Public transportation (`public_transit`) — 4 building(s)

| Building ID | English / Vietnamese | Build cost | Unlock | Capacity | Residents | Building impacts (H/W/Hap) |
|---|---|---:|---|---:|---:|---:|
| `bus_station` | Bus station / Bến xe buýt 🚌 | 4 | `4` / `public_transit` | 0 | 0 | `H 1 / W 2 / Hap 1` |
| `rail_station` | Rail station / Nhà ga đường sắt 🚉 | 6 | `4` / `public_transit` | 0 | 0 | `H 1 / W 3 / Hap 1` |
| `bicycle_hub` | Bicycle hub / Trạm xe đạp 🚲 | 3 | `4` / `public_transit` | 0 | 0 | `H 2 / W 1 / Hap 1` |
| `metro_station` | Metro station / Ga tàu điện ngầm 🚇 | 6 | `4` / `public_transit` | 0 | 0 | `H 2 / W 3 / Hap 0` |

### Parks, forests and green spaces (`green_space`) — 5 building(s)

| Building ID | English / Vietnamese | Build cost | Unlock | Capacity | Residents | Building impacts (H/W/Hap) |
|---|---|---:|---|---:|---:|---:|
| `park` | Park / Công viên 🌳 | 3 | `5` / `green_space` | 0 | 0 | `H 25 / W 0 / Hap 30` |
| `community_garden` | Community garden / Vườn cộng đồng 🌱 | 3 | `5` / `green_space` | 0 | 0 | `H 3 / W 0 / Hap 2` |
| `playground` | Playground / Sân chơi 🛝 | 3 | `5` / `green_space` | 0 | 0 | `H 1 / W 0 / Hap 4` |
| `urban_forest` | Urban forest / Rừng đô thị 🌲 | 3 | `5` / `green_space` | 0 | 0 | `H 3 / W 0 / Hap 2` |
| `botanical_garden` | Botanical garden / Vườn thực vật 🌿 | 3 | `5` / `green_space` | 0 | 0 | `H 1 / W 0 / Hap 4` |

### Healthcare and medical facilities (`healthcare`) — 4 building(s)

| Building ID | English / Vietnamese | Build cost | Unlock | Capacity | Residents | Building impacts (H/W/Hap) |
|---|---|---:|---|---:|---:|---:|
| `clinic` | Clinic / Phòng khám 🏥 | 5 | `6` / `healthcare` | 30 | 0 | `H 45 / W 0 / Hap 0` |
| `hospital` | Hospital / Bệnh viện 🏥 | 7 | `6` / `healthcare` | 0 | 0 | `H 5 / W -1 / Hap 2` |
| `pharmacy` | Pharmacy / Nhà thuốc 💊 | 3 | `6` / `healthcare` | 0 | 0 | `H 2 / W 1 / Hap 0` |
| `nursing_home` | Nursing home / Nhà dưỡng lão 🏡 | 5 | `6` / `healthcare` | 0 | 0 | `H 3 / W 0 / Hap 2` |

### Education and skills development (`education`) — 6 building(s)

| Building ID | English / Vietnamese | Build cost | Unlock | Capacity | Residents | Building impacts (H/W/Hap) |
|---|---|---:|---|---:|---:|---:|
| `school` | School / Trường học 🏫 | 5 | `7` / `education` | 30 | 0 | `H 0 / W 30 / Hap 0` |
| `childcare` | Childcare center / Trung tâm chăm sóc trẻ 🧸 | 4 | `7` / `education` | 0 | 0 | `H 2 / W 1 / Hap 2` |
| `university` | University / Trường đại học 🎓 | 7 | `7` / `education` | 0 | 0 | `H 1 / W 4 / Hap 1` |
| `library` | Library / Thư viện 📚 | 3 | `7` / `education` | 0 | 0 | `H 1 / W 1 / Hap 2` |
| `vocational_school` | Vocational school / Trường dạy nghề 🎓 | 7 | `7` / `education` | 0 | 0 | `H 1 / W 4 / Hap 1` |
| `adult_learning_center` | Adult learning center / Trung tâm giáo dục người lớn 📚 | 3 | `7` / `education` | 0 | 0 | `H 1 / W 1 / Hap 2` |

### Community and social services (`community_services`) — 3 building(s)

| Building ID | English / Vietnamese | Build cost | Unlock | Capacity | Residents | Building impacts (H/W/Hap) |
|---|---|---:|---|---:|---:|---:|
| `hall` | Community hall / Nhà sinh hoạt cộng đồng 🏛️ | 5 | `8` / `community_services` | 30 | 0 | `H 0 / W 0 / Hap 25` |
| `place_of_worship` | Place of worship / Cơ sở tín ngưỡng 🕊️ | 4 | `8` / `community_services` | 0 | 0 | `H 0 / W 0 / Hap 3` |
| `youth_center` | Youth center / Trung tâm thanh thiếu niên 🏘️ | 4 | `8` / `community_services` | 0 | 0 | `H 1 / W 0 / Hap 2` |

### Culture, sports and recreation (`culture_recreation`) — 5 building(s)

| Building ID | English / Vietnamese | Build cost | Unlock | Capacity | Residents | Building impacts (H/W/Hap) |
|---|---|---:|---|---:|---:|---:|
| `sports_center` | Sports center / Trung tâm thể thao 🏟️ | 4 | `9` / `culture_recreation` | 0 | 0 | `H 2 / W 0 / Hap 3` |
| `museum` | Museum / Bảo tàng 🏛️ | 5 | `9` / `culture_recreation` | 0 | 0 | `H 0 / W 2 / Hap 3` |
| `theater` | Theater / Nhà hát 🎭 | 4 | `9` / `culture_recreation` | 0 | 0 | `H 0 / W 1 / Hap 3` |
| `art_gallery` | Art gallery / Phòng trưng bày nghệ thuật 🖼️ | 5 | `9` / `culture_recreation` | 0 | 0 | `H 0 / W 2 / Hap 3` |
| `swimming_pool` | Swimming pool / Hồ bơi 🏊 | 4 | `9` / `culture_recreation` | 0 | 0 | `H 2 / W 0 / Hap 3` |

### Clean water and water infrastructure (`water_supply`) — 4 building(s)

| Building ID | English / Vietnamese | Build cost | Unlock | Capacity | Residents | Building impacts (H/W/Hap) |
|---|---|---:|---|---:|---:|---:|
| `water_plant` | Water treatment plant / Nhà máy xử lý nước 💧 | 6 | `10` / `water_supply` | 0 | 0 | `H 4 / W 1 / Hap 0` |
| `water_tower` | Water tower / Tháp nước 🗼 | 4 | `10` / `water_supply` | 0 | 0 | `H 3 / W 1 / Hap 0` |
| `rainwater_harvesting` | Rainwater harvesting / Thu gom nước mưa 🌧️ | 3 | `10` / `water_supply` | 0 | 0 | `H 2 / W 1 / Hap 1` |
| `desalination_plant` | Desalination plant / Nhà máy khử mặn ⚗️ | 7 | `10` / `water_supply` | 0 | 0 | `H 5 / W 0 / Hap -1` |

### Sanitation, sewage and waste management (`sanitation_waste`) — 3 building(s)

| Building ID | English / Vietnamese | Build cost | Unlock | Capacity | Residents | Building impacts (H/W/Hap) |
|---|---|---:|---|---:|---:|---:|
| `wastewater_plant` | Wastewater treatment / Nhà máy xử lý nước thải 🚰 | 6 | `11` / `sanitation_waste` | 0 | 0 | `H 4 / W 0 / Hap 1` |
| `recycling_center` | Recycling center / Trung tâm tái chế ♻️ | 4 | `11` / `sanitation_waste` | 0 | 0 | `H 3 / W 1 / Hap 1` |
| `waste_facility` | Waste facility / Cơ sở xử lý rác 🚛 | 4 | `11` / `sanitation_waste` | 0 | 0 | `H 2 / W 2 / Hap -1` |

### Energy and utility infrastructure (`energy_utilities`) — 5 building(s)

| Building ID | English / Vietnamese | Build cost | Unlock | Capacity | Residents | Building impacts (H/W/Hap) |
|---|---|---:|---|---:|---:|---:|
| `solar_plant` | Solar power plant / Nhà máy điện mặt trời ☀️ | 6 | `12` / `energy_utilities` | 0 | 0 | `H 2 / W 2 / Hap 1` |
| `wind_turbine` | Wind turbine / Tua-bin gió 🌬️ | 5 | `12` / `energy_utilities` | 0 | 0 | `H 2 / W 2 / Hap 0` |
| `power_station` | Power station / Nhà máy điện ⚡ | 5 | `12` / `energy_utilities` | 0 | 0 | `H -2 / W 3 / Hap -1` |
| `solar_rooftop` | Rooftop solar installation / Hệ thống điện mặt trời mái nhà ☀️ | 5 | `12` / `energy_utilities` | 0 | 0 | `H 2 / W 2 / Hap 0` |
| `electrical_substation` | Electrical substation / Trạm biến áp ⚡ | 5 | `12` / `energy_utilities` | 0 | 0 | `H -2 / W 3 / Hap -1` |

### Emergency and disaster response (`emergency_response`) — 5 building(s)

| Building ID | English / Vietnamese | Build cost | Unlock | Capacity | Residents | Building impacts (H/W/Hap) |
|---|---|---:|---|---:|---:|---:|
| `fire_station` | Fire station / Trạm cứu hỏa 🚒 | 5 | `13` / `emergency_response` | 0 | 0 | `H 3 / W 0 / Hap 1` |
| `emergency_center` | Emergency response center / Trung tâm ứng phó khẩn cấp 🚨 | 5 | `13` / `emergency_response` | 0 | 0 | `H 2 / W 1 / Hap 1` |
| `ambulance_depot` | Ambulance depot / Trạm xe cấp cứu 🚑 | 5 | `13` / `emergency_response` | 0 | 0 | `H 2 / W 0 / Hap 2` |
| `rescue_station` | Rescue station / Trạm cứu hộ 🚨 | 5 | `13` / `emergency_response` | 0 | 0 | `H 3 / W 0 / Hap 1` |
| `emergency_supply_depot` | Emergency supply depot / Kho vật tư khẩn cấp 📦 | 5 | `13` / `emergency_response` | 0 | 0 | `H 2 / W 1 / Hap 1` |

### Public safety and security (`public_safety`) — 4 building(s)

| Building ID | English / Vietnamese | Build cost | Unlock | Capacity | Residents | Building impacts (H/W/Hap) |
|---|---|---:|---|---:|---:|---:|
| `police_station` | Police station / Đồn cảnh sát 🚓 | 4 | `14` / `public_safety` | 0 | 0 | `H 1 / W 0 / Hap 3` |
| `security_center` | Security center / Trung tâm an ninh 🛡️ | 5 | `14` / `public_safety` | 0 | 0 | `H 2 / W 0 / Hap 2` |
| `street_lighting` | Street lighting / Đèn chiếu sáng đường phố 💡 | 3 | `14` / `public_safety` | 0 | 0 | `H 1 / W 1 / Hap 2` |
| `safety_training_center` | Safety training center / Trung tâm đào tạo an toàn 🦺 | 4 | `14` / `public_safety` | 0 | 0 | `H 2 / W 1 / Hap 1` |

### Food production and distribution (`food_systems`) — 4 building(s)

| Building ID | English / Vietnamese | Build cost | Unlock | Capacity | Residents | Building impacts (H/W/Hap) |
|---|---|---:|---|---:|---:|---:|
| `urban_farm` | Urban farm / Nông trại đô thị 🌾 | 4 | `15` / `food_systems` | 20 | 0 | `H 2 / W 3 / Hap 1` |
| `food_market` | Food market / Chợ thực phẩm 🥕 | 4 | `15` / `food_systems` | 0 | 0 | `H 1 / W 2 / Hap 2` |
| `grain_silo` | Grain silo / Kho ngũ cốc 🌾 | 5 | `15` / `food_systems` | 0 | 0 | `H 0 / W 4 / Hap 0` |
| `community_kitchen` | Community kitchen / Bếp cộng đồng 🍲 | 3 | `15` / `food_systems` | 0 | 0 | `H 2 / W 1 / Hap 2` |

### Flood control and drainage infrastructure (`flood_protection`) — 5 building(s)

| Building ID | English / Vietnamese | Build cost | Unlock | Capacity | Residents | Building impacts (H/W/Hap) |
|---|---|---:|---|---:|---:|---:|
| `flood_barrier` | Flood barrier / Đê chắn lũ 🧱 | 6 | `16` / `flood_protection` | 0 | 0 | `H 4 / W 1 / Hap 0` |
| `retention_pond` | Stormwater retention pond / Hồ điều tiết nước mưa 💧 | 5 | `16` / `flood_protection` | 0 | 0 | `H 3 / W 1 / Hap 2` |
| `drainage_channel` | Drainage channel / Kênh thoát nước 🌊 | 4 | `16` / `flood_protection` | 0 | 0 | `H 3 / W 1 / Hap 1` |
| `flood_pumping_station` | Flood pumping station / Trạm bơm chống ngập 💧 | 4 | `16` / `flood_protection` | 0 | 0 | `H 3 / W 1 / Hap 1` |
| `floodplain_park` | Floodplain park / Công viên vùng ngập lũ 🌳 | 5 | `16` / `flood_protection` | 0 | 0 | `H 3 / W 1 / Hap 2` |

### Climate adaptation and environmental protection (`climate_adaptation`) — 4 building(s)

| Building ID | English / Vietnamese | Build cost | Unlock | Capacity | Residents | Building impacts (H/W/Hap) |
|---|---|---:|---|---:|---:|---:|
| `cooling_center` | Heat relief center / Trung tâm tránh nóng ❄️ | 4 | `17` / `climate_adaptation` | 30 | 0 | `H 3 / W 0 / Hap 2` |
| `green_roof` | Green roof / Mái nhà xanh 🌿 | 4 | `17` / `climate_adaptation` | 0 | 0 | `H 3 / W 0 / Hap 2` |
| `climate_shelter` | Climate resilience shelter / Nơi trú ẩn chống chịu khí hậu ⛺ | 5 | `17` / `climate_adaptation` | 0 | 0 | `H 4 / W 0 / Hap 1` |
| `early_warning_station` | Early warning station / Trạm cảnh báo sớm 📢 | 4 | `17` / `climate_adaptation` | 0 | 0 | `H 2 / W 1 / Hap 2` |

### Digital infrastructure and connectivity (`digital_connectivity`) — 5 building(s)

| Building ID | English / Vietnamese | Build cost | Unlock | Capacity | Residents | Building impacts (H/W/Hap) |
|---|---|---:|---|---:|---:|---:|
| `data_center` | Data center / Trung tâm dữ liệu 🖥️ | 6 | `18` / `digital_connectivity` | 0 | 0 | `H -1 / W 4 / Hap 0` |
| `broadband_hub` | Broadband network hub / Trung tâm hạ tầng băng rộng 📡 | 4 | `18` / `digital_connectivity` | 100 | 0 | `H 0 / W 3 / Hap 1` |
| `community_wifi` | Community Wi-Fi / Wi-Fi cộng đồng 📶 | 3 | `18` / `digital_connectivity` | 0 | 0 | `H 1 / W 2 / Hap 1` |
| `fiber_exchange` | Fiber network exchange / Trung tâm kết nối cáp quang 📡 | 4 | `18` / `digital_connectivity` | 100 | 0 | `H 0 / W 3 / Hap 1` |
| `public_internet_center` | Public internet center / Trung tâm internet công cộng 📶 | 3 | `18` / `digital_connectivity` | 0 | 0 | `H 1 / W 2 / Hap 1` |

### Public administration and civic infrastructure (`civic_governance`) — 5 building(s)

| Building ID | English / Vietnamese | Build cost | Unlock | Capacity | Residents | Building impacts (H/W/Hap) |
|---|---|---:|---|---:|---:|---:|
| `city_hall` | City hall / Tòa thị chính 🏛️ | 5 | `19` / `civic_governance` | 0 | 0 | `H 1 / W 1 / Hap 2` |
| `post_office` | Post office / Bưu điện 📮 | 3 | `19` / `civic_governance` | 0 | 0 | `H 0 / W 2 / Hap 1` |
| `courthouse` | Courthouse / Tòa án ⚖️ | 5 | `19` / `civic_governance` | 0 | 0 | `H 0 / W 1 / Hap 3` |
| `municipal_service_center` | Municipal service center / Trung tâm dịch vụ hành chính 🏛️ | 5 | `19` / `civic_governance` | 0 | 0 | `H 1 / W 1 / Hap 2` |
| `civil_registry_office` | Civil registry office / Văn phòng hộ tịch 📄 | 3 | `19` / `civic_governance` | 0 | 0 | `H 0 / W 2 / Hap 1` |

### Faith and places of worship (`religion`) — 14 buildings

The church, cathedral, basilica, chapel, parish church, pilgrimage church, mosque,
temple, Hindu temple, Buddhist temple, Jain temple, synagogue, gurdwara and Baháʼí
House of Worship share cost (4), capacity (30), residents (0), and impacts
(`H 0 / W 0 / Hap 3`). Their capacity is currently unused; their impacts
use the generic-building formula, unlike the community hall's coverage formula.
All use catalog unlock index 20.

## 6. Energy and investment model

The catalog defines two separate energy costs. They represent different player actions and should not be conflated:

1. **Category investment (`categories[].energyCost`)** — a planning reference for a potential investment; the current game does not charge it. Values range from 2 to 5.
2. **Building construction (`buildings[].cost`)** — energy deducted when the player places a specific building. The current values range from 2 to 8.

The catalog does not specify whether category investment is a one-time purchase, a repeatable upgrade, or a prerequisite for placing buildings. That behavior must be set in the game rules. Avoid charging both costs for the same action unless the UI clearly explains that the player is making two distinct investments.

### Suggested player-facing flow

1. The player earns energy through the learning system or other game mechanics.
2. The player may invest in a category, paying its `energyCost`, if category investment is enabled in the game rules.
3. Completing the associated lesson can unlock buildings through `unlockCategoryId` / `unlock`.
4. The player selects a building and pays its `cost` to place it.
5. The simulation reads the building category, capacity, residents, and signed impact modifiers when calculating city outcomes.

This is a recommended interpretation of the catalog fields, not proof that every step is already implemented in the game engine.

## 7. Lesson unlock mapping

The updated catalog retains the numeric `unlock` field and adds the stable `unlockCategoryId` field.

New games use a saved random path of 21 lessons, one for each category, in
seven easy, seven medium and seven hard lessons. A lesson's
`metadata.unlock_category_id` selects the category it unlocks; seeded lessons
default to the category used to generate them. The administrator can change this
in the lesson editor. Both published translations must agree for a lesson to be
eligible. Legacy games without a path retain the numeric lesson-order mapping.

- `unlock: -1` means the building is available from the start. The `home` building uses this setting and has `unlockCategoryId: null`.
- For a locked building, `unlock` is the zero-based index of its category in the `categories` array.
- `unlockCategoryId` stores the ID of that same category, avoiding ambiguity when reading or debugging the catalog.
- In the current catalog, every locked building has `unlockCategoryId` equal to both its `category` and the category ID at `categories[unlock]`.

### Current category index mapping

| `unlock` index | Category ID |
|---:|---|
| 0 | `housing` |
| 1 | `local_business` |
| 2 | `industry_logistics` |
| 3 | `transport_networks` |
| 4 | `public_transit` |
| 5 | `green_space` |
| 6 | `healthcare` |
| 7 | `education` |
| 8 | `community_services` |
| 9 | `culture_recreation` |
| 10 | `water_supply` |
| 11 | `sanitation_waste` |
| 12 | `energy_utilities` |
| 13 | `emergency_response` |
| 14 | `public_safety` |
| 15 | `food_systems` |
| 16 | `flood_protection` |
| 17 | `climate_adaptation` |
| 18 | `digital_connectivity` |
| 19 | `civic_governance` |
| 20 | `religion` |

The seeded database uses lesson sort order 1800 for the first religion lesson,
appended after the existing 1,800 lessons. This preserves legacy lesson orders
and differs from the category's catalog unlock index. New paths use category
IDs rather than this lesson order. Seed and publish eligible bilingual lessons
before starting a new game.

**Compatibility rule:** Keep `unlock` while existing game code depends on numeric indices. For new application code, prefer `unlockCategoryId` and `category` as stable references. If category order changes, regenerate numeric `unlock` values from `unlockCategoryId` rather than editing the numbers manually.

## 8. Catalog validation rules

The following rules should be enforced in CI or catalog-loading validation:

### Structural rules

- Root `schemaVersion` is present and supported by the application.
- `categories` and `buildings` are arrays.
- Category IDs are unique; building IDs are unique.
- Every category has non-empty `id`, `en`, and `vi` values.
- Every category has integer `energyCost` greater than or equal to zero.
- Every category impact vector has exactly three integer values, each from 0 through 3.
- Every building has all required fields and a non-empty category reference.
- Every building impact vector has exactly three numeric values.

### Referential rules

- Every `buildings[].category` must match an existing `categories[].id`.
- If `unlock` is `-1`, the building is initially available and `unlockCategoryId` is null.
- Otherwise, `unlock` must be a valid zero-based category index.
- For locked buildings, `categories[unlock].id` must equal `unlockCategoryId`.
- For the current one-category-per-building-category unlock policy, `unlockCategoryId` must also equal `category`. If a future building can be unlocked by a different lesson, document that rule explicitly and relax this final condition.

### Gameplay and semantic rules

- `buildings[].cost` is the placement cost; `categories[].energyCost` is the category investment cost.
- Category impact weights and building simulation modifiers must never be mixed in the same calculation without an explicit conversion rule.
- `capacity` and `residents` must have consistent meanings and units across all building types.
- Negative building modifiers must be preserved; they represent potential downsides rather than invalid values.
- The game engine should define how effects scale with distance, population, service capacity, maintenance, time, and simulation events. Those formulas are outside this JSON catalog.

## 9. Current coverage and balance observations

The current catalog contains **21 categories** and **108 buildings**. Every category has at least three mapped buildings.

| Coverage | Categories |
|---|---|
| 3 building(s) | `community_services`, `sanitation_waste` |
| 4 building(s) | `public_transit`, `healthcare`, `water_supply`, `public_safety`, `food_systems`, `climate_adaptation` |
| 5 building(s) | `industry_logistics`, `transport_networks`, `green_space`, `culture_recreation`, `energy_utilities`, `emergency_response`, `flood_protection`, `digital_connectivity`, `civic_governance` |
| 6 building(s) | `housing`, `education` |
| 7 building(s) | `local_business` |
| 14 building(s) | `religion` |

All categories meet the minimum three-building variety target. The 22 new types
reuse existing category peers' gameplay parameters; they do not introduce new
special-case rules. Only the original `bridge` can be placed on river cells and
provide river connectivity, and only the original `park` and `clinic` contribute
to the flood-protection formula. Other buildings use the existing generic
impact formula, regardless of their real-world function.

## 10. Recommended implementation practices

1. **Use IDs as references.** Treat `id`, `category`, and `unlockCategoryId` as stable keys. Display names can change without breaking references.
2. **Keep numeric unlock indices as compatibility data only.** Resolve unlocks using `unlockCategoryId` in new code and verify that the numeric value remains synchronized.
3. **Version catalog changes.** Increment `schemaVersion` when field names, required fields, array semantics, or reference behavior change. For simple balance updates, keep a separate catalog/data version if the application needs to track gameplay tuning independently.
4. **Keep simulation formulas out of taxonomy metadata.** Store category descriptors and building parameters in the catalog; implement aggregation, decay, adjacency, capacity saturation, and event responses in versioned simulation rules.
5. **Validate bilingual parity.** Require English and Vietnamese names and trade-off descriptions for every category. Keep terminology consistent across the UI, lessons, and player guide.
6. **Add automated tests.** Validate uniqueness, references, vector lengths, value ranges, and expected unlock behavior on every catalog change.

## 11. Open decisions before final gameplay balancing

The current JSON is structurally consistent, but these game-design rules should be finalized separately:

- Does category investment provide a one-time bonus, a persistent multiplier, an upgrade level, or only unlock access?
- Can players invest in a category multiple times? If yes, what are the maximum level and marginal costs?
- Does `capacity` represent jobs, service coverage, visitors, infrastructure throughput, or a type-specific unit? If it is type-specific, document that by building class.
- Does `residents` add directly to population, represent housing capacity per tile, or represent a base residential contribution?
- Are building impacts applied once, each simulation turn, per decade, or after distance and capacity modifiers?
- How are building maintenance, operating costs, pollution, congestion, land use, and infrastructure dependencies represented?
- Should lessons unlock an entire category or selected buildings within a category? The current catalog uses one category unlock per building category, with `home` as the initial exception.

These are not catalog validation failures. They are engine and game-design decisions that should be documented before the values are treated as final balance parameters.

## Appendix A. Compact JSON examples

### Category

```json
{
  "id": "housing",
  "en": "Housing and neighbourhoods",
  "vi": "Nhà ở và khu dân cư",
  "energyCost": 3,
  "impacts": [
    2,
    1,
    2
  ],
  "tradeoffs": {
    "en": "Poorly planned growth can increase urban sprawl and demand for infrastructure.",
    "vi": "Phát triển thiếu quy hoạch có thể gây đô thị hóa dàn trải và tăng áp lực hạ tầng."
  },
  "index": 0
}
```

### Initially available building

```json
{
  "id": "home",
  "en": "Home",
  "vi": "Nhà",
  "icon": "🏠",
  "cost": 2,
  "unlock": -1,
  "capacity": 0,
  "residents": 1,
  "impacts": [
    0,
    0,
    0
  ],
  "category": "housing",
  "unlockCategoryId": null
}
```

### Lesson-unlocked building

```json
{
  "id": "factory",
  "en": "Factory",
  "vi": "Nhà máy",
  "icon": "🏭",
  "cost": 4,
  "unlock": 2,
  "capacity": 12,
  "impacts": [
    -30,
    55,
    -25
  ],
  "category": "industry_logistics",
  "unlockCategoryId": "industry_logistics",
  "residents": 0
}
```

---

**Document note:** This specification describes the contents and semantics explicitly encoded in `catalog_updated.json`. Recommendations and unresolved items are labelled as such; simulation formulas are not inferred from catalog values.
