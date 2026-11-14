# EUDAPOLIS — PLAYER GUIDE

**Build a City. Shape a Civilization.**

> **Screenshot placeholders:** Replace each placeholder below with the matching in-game screenshot before publication. Keep the numbered filenames aligned with the Vietnamese guide.

## Welcome to Eudapolis

Eudapolis is an educational city-building and civilization simulation game. You plan, build, and manage a city, then test how it grows, adapts, and survives through a default simulation of **100 years**.

During the simulation, your city faces changing population and economic conditions, environmental challenges, and unexpected events. Your building choices, their locations, and the way you balance public wellbeing, wealth, and happiness shape the city's future.

Eudapolis helps you explore how urban systems interact. It is **not** a real-world urban planning or forecasting tool. Its results are outcomes of the game's rules and scenario data, not predictions of what will happen in an actual city.

There is no single guaranteed winning strategy. Experiment, review the consequences, learn from setbacks, and adjust your plan.

### Your play loop

1. **Learn:** Complete lessons to earn Building Energy. Pass the first 21 Easy lessons to unlock all building categories.
2. **Plan and build:** Select a map, choose buildings, and place them where they are allowed.
3. **Prepare:** Make sure at least one residential building is placed and your latest changes are saved.
4. **Simulate:** Select **Complete City** and let the city run through the simulation.
5. **Review and improve:** Study the five-year checkpoints, strengthen weak indicators, and try another run.

### The key terms

| Game term | Meaning in this guide |
|---|---|
| **Wellbeing** | A combined indicator of residents' living conditions and wellbeing. |
| **Wealth** | The city's economic indicator. |
| **Happiness** | The city's social and quality-of-life indicator. |
| **Resilience** | The city's ability to withstand setbacks in the simulation. |
| **Building Energy** | The resource spent to place buildings. |
| **Lesson mastery** | Your recorded performance in the Learning Library. |
| **Flourishing** | The highest end-of-run outcome. |
| **Fragile** | An end-of-run outcome when the city survives but does not meet every Flourishing threshold. |

## 1. Learn, earn Energy, and unlock categories

Building Energy is the resource you spend to construct buildings.

- Every new city starts with **6 Building Energy points**. The energy indicator shows your remaining balance.
- A new game starts with a randomized sequence of **21 category lessons**. They are all **Easy**, and each building category appears exactly once.
- Complete those 21 category lessons in the order shown in the **Learning Library**. Passing one unlocks its category and makes the next category lesson available.
- The rest of the lesson library—additional Easy lessons plus all Medium and Hard lessons—remains available for earning Building Energy. These lessons do **not** unlock building categories and are not required to finish the 21-category sequence.
- A score of **at least 3 points out of 6** passes a lesson. Higher scores may improve the effectiveness of related buildings.
- Energy is also earned from quiz scores. On a retry, you receive only the increase above your previous best score.
- A score below 3 does not pass the lesson, but you may retry it. Once you pass a lesson, you cannot take it again.

**Example:** If the current category lesson scores 3/6, you earn 3 Building Energy points, unlock that category, and can then open the next category lesson. Passing an additional library lesson can earn more Energy, but it does not unlock another category.

> **[Screenshot placeholder — 01: Learning Library and Energy]**  
> File: `screenshots/01-learning-library-energy.png`  
> Capture: Show the lesson sequence, a lesson score, unlocked and locked categories, and the remaining Building Energy balance.

## 2. Select a map and build your city

Once you have enough Building Energy and have unlocked a building category, you can start building.

### Music controls

Background music starts automatically when the map is ready. If your browser blocks autoplay, select the music button or interact with the page to start playback. Use the music button in the header to turn music on or off. Your choice is saved in the current browser, and music pauses when the page is hidden.

### Choose a map

**Select map** displays up to three map cards per page, including the default map. Each card shows its grid, protected tiles, starting population and housing units, and—when the city has been played—its Wellbeing, Wealth, and Happiness indicators.

The currently selected map can show your latest browser edits, including edits that have not yet been saved. Other maps show indicators calculated from their saved cities. Progress is stored separately for each map. On the default map, population and housing are derived from buildings rather than supplied as mapped-city baseline values.

> **[Screenshot placeholder — 02: Map Selection]**  
> File: `screenshots/02-map-selection.png`  
> Capture: Show the map cards, map grid, protected-tile count, starting population and housing, and the three city indicators for a played map.

### Place buildings

1. Open the **Build** menu.
2. Choose a building category, then select the building you want.
3. Click or tap a valid tile on the map. The building's energy cost is deducted immediately when it is placed.

Use the map controls to pan, rotate, zoom in, or zoom out. Check the displayed building cost and unlock requirement before placing a building.

### Placement rules

- **Bridges** can only be placed on river tiles.
- **Street lighting** can only be placed on an empty road tile. Other buildings cannot be placed on roads.
- **Ports, ferry terminals, flood barriers, and flood pumping stations** must be placed on open land directly beside a river tile. They cannot be placed on the river or elsewhere.
- Other buildings must be placed on valid land tiles. Each tile can hold only one building.
- Forests, mountains, lakes and other water, wetlands, deserts, and grasslands cannot be built on when they are marked as protected natural areas. Bridges are still allowed on river tiles.

The special placement rules above take priority over the general land-placement rule.

> **[Screenshot placeholder — 03: Building Menu and Placement Rules]**  
> File: `screenshots/03-building-menu-and-placement.png`  
> Capture: Show the Build menu, a selected building with its cost, and examples of valid land, road, river, and river-adjacent placement tiles.

### Remove a building

Click or tap a placed building to open **Building details**. Review the displayed energy refund, select **Remove building**, and confirm. The refund is **half of the building's original cost, rounded down**.

**Example:** Removing a building that originally cost 3 Building Energy points returns 1 point.

### Before you can run a simulation

Your city must contain at least **one placed residential building**. The map's existing or base housing stock alone does not satisfy this requirement.

## 3. Understand your city's indicators

Your city is evaluated using three main indicators: **Wellbeing, Wealth, and Happiness**. They are influenced by building type, building count and capacity, placement, and your mastery of related lessons. As the population grows, demand for jobs and public services grows as well.

### How building choices affect the indicators

- **Parks and markets:** Placing them near residential areas can improve access to local amenities.
- **Factories:** They create jobs and support the economy, but may also increase pollution around nearby residential areas.
- **Clinics and schools:** They provide essential public services, but each building has a limited service capacity.
- **Bridges:** When your city develops on both sides of a river, bridges connect the areas and help prevent isolation penalties.

Use the map legend to identify rivers and areas affected by different buildings.

### How the live indicators are calculated

- A new city starts at **0 Wellbeing, 0 Wealth, and 0 Happiness**.
- The live indicators recalculate when you place buildings and are rounded to whole points.
- Map population, base housing stock, and real-city statistics do **not** directly award indicator points. Placed buildings generate the points.
- Building type, count, capacity, placement, and related lesson mastery determine each building's contribution.
- Essential-service shortages reduce indicators in proportion to unmet demand. The assessment uses illustrative catalog capacities, not measured service coverage.
- During a simulation, weather and economic events can also change the indicators.
- Each indicator is kept within the range **0–100**.
- The results panel shows the most recently completed run and the buildings recorded for that run. Run the simulation again to include later city edits.

**Keep all three indicators in balance.** Adding housing increases the housing supply; it does not automatically create residents in a mapped city. Population changes through demographic rates and scenarios. Too much housing can create vacancies, while services that do not keep pace with population growth can reduce quality of life.

> **[Screenshot placeholder — 04: City Indicators and Map Legend]**  
> File: `screenshots/04-city-indicators-and-map-legend.png`  
> Capture: Show the three live indicators, the map legend, and placed examples such as housing, a park, a factory, or a bridge.

## 4. Run the simulation

When your city has at least one placed residential building, select **Complete City** to start a simulation.

### Check your saved city first

A simulation uses the **most recently saved city on the server** for the selected map, including its saved building placements and lesson mastery. Unsaved browser edits are not included. Check the save status before running. The live indicator preview may still reflect unsaved edits, so it can differ from the simulation input.

> **[Screenshot placeholder — 05: Save Status and Complete City]**  
> File: `screenshots/05-save-status-and-complete-city.png`  
> Capture: Show the save-status indicator, the selected map, and the Complete City action before starting a run.

### What the simulation shows

The default rule simulates **100 years**. The demographic and economic systems advance each year. The results chart and progress log report population, Wellbeing, Wealth, Happiness, Resilience, and recorded events at **five-year checkpoints**.

Each run selects initial demographic and economic profiles. It then selects new demographic, economic, and weather scenarios at every five-year stage. The progress panel shows the selected inputs and explains their effects. The live city preview uses the profiles configured in the rules and may therefore differ from a run. Each saved run retains its own selected inputs.

### The six steps in a simulation run

1. **Load your saved city.** The simulation reads the selected map, saved building placements, and saved lesson mastery. The map defines valid land, river, and protected-area placements and may specify preferred weather profiles. It does not provide local weather-exposure maps or measured hazard probabilities. The city must have at least one placed residential building; base map housing alone is not enough.
2. **Select scenarios.** The run selects initial demographic and economic profiles, then a demographic, economic, and weather scenario for each five-year stage. If a map defines `popular_weather_conditions`, weather profiles are selected from that list using the corresponding `WeatherData.name` values. Otherwise, the general non-reference catalog is used. A later run can select different inputs even when the city has not changed. The planned scenarios are saved with the run.
3. **Set starting population and housing.** A selected city map supplies its base population, existing housing units, average household size, and annual demographic rates. Placed residential buildings add housing units; they do not add residents. For a city without a selected map, the legacy estimate derives starting population from residential capacity and the selected people-per-home input.
4. **Advance one year at a time.** The model uses the previous year's population and economic conditions to calculate feedback, then updates the economy and population. Scheduled demographic, economic, and weather effects are applied in their designated years. Population can be fractional inside the model; displayed values are rounded.
5. **Evaluate every five years.** The current city layout and population determine service coverage and building effects. Economic adjustments and weather effects that remain active at the checkpoint change the three city indicators. The model checks scheduled social unrest, updates Resilience using the weakest indicator and relevant event penalties, and stops the run if Resilience reaches 0.
6. **Save the outcome.** The run stores its selected inputs, planned scenarios, and city context, together with annual history, five-year checkpoints, events, and a final summary. The chart and progress log show five-year checkpoints, although an event's effects can continue between them.

> **[Screenshot placeholder — 06: Simulation Progress and Selected Scenarios]**  
> File: `screenshots/06-simulation-progress-and-scenarios.png`  
> Capture: Show the five-year progress timeline, selected demographic/economic/weather inputs, and an event description.

## 5. Detailed simulation rules

This section explains the model behind the player-facing results. It is a reference for players who want to understand why population, housing, the economy, and city indicators change during a run.

### Population and age groups

- For mapped cities, starting population comes from the map's base demographic data, not from the number of homes you place. The selected demographic scenario adjusts the map's baseline annual growth target.
- Population changes through **births, deaths, net domestic migration, and net international migration**. In formula form: previous population + births − deaths + net domestic migration + net international migration.
- The model tracks five age cohorts, domestic and international migration, working-age population, the dependency ratio, and a synthetic life-expectancy estimate. Moving from one age cohort to another does not itself add or remove residents.
- Fertility and mortality assumptions are annual rates per 1,000 people in the modeled age group. The game uses aggregate population cohorts; it does not simulate individual families or a complete population breakdown by sex or occupation.
- For mapped cities, annual growth, birth, death, immigration, and emigration fields are proportions per year. For example, `0.01` means **1% per year**. Seeded birth, death, and migration assumptions are balanced to the configured growth rate.
- The growth-per-decade value is a target, not a guaranteed outcome. For example, `0.06` means a **6% target over one decade**, not 6% every year. Births, deaths, migration, economic conditions, housing pressure, and events determine the actual result.

### Housing supply and demand

- Total housing units equal the map's base housing stock plus the capacity of placed residential buildings. Residential building types, such as houses and apartments, can have different capacities.
- Estimated households equal population divided by the current average household size, rounded to the nearest whole household.
- Occupied units are the smaller of estimated households and available housing units. Vacant units are the remaining units.
- Average people per occupied unit equals population divided by occupied units. If there are no occupied units, this value is 0.
- Occupancy equals occupied units divided by total housing units. The supply-demand ratio equals total housing units divided by estimated households.
- Housing demand is estimated from population and average household size, not from the number of buildings. When households exceed available homes, housing pressure can reduce fertility, discourage net migration, and reduce productivity. When supply exceeds demand, vacancies rise and investment signals weaken; extra homes do not create residents.
- Ordinary migration and recovery migration flows are bounded. A direct demographic shock caused by an event is handled separately.

### Housing market effects

Maps can configure `housing_thresholds` for healthy occupancy and supply-demand ranges, along with vacancy and oversupply warnings.

Housing availability contributes to Wellbeing. Overcrowding creates pressure on Happiness. Excessive vacancies reduce Wealth and the attractiveness of residential investment. A housing surplus gradually lowers property values and improves affordability; a shortage reduces affordability and can discourage migration. The simulation may show signals that encourage construction, but **the player decides whether to place buildings**.

### Economic and demographic scenarios

Each run uses annual economic rates for GDP growth, inflation, unemployment, wages, business closures, and investment. These measures describe different things:

- GDP growth is not the same as inflation, unemployment, or wage growth.
- Unemployment is a rate level.
- Recession severity is a **0–100 scenario stress score**, not a percentage decline in GDP.
- Higher inflation can weaken purchasing power when wages do not keep up.

The model also derives synthetic indices for purchasing power, consumption, interest rates, business survival, public finances, income, investment, property values, and productive capital. These are illustrative indices, **not currency amounts**. Income or higher property values are not added directly into a single combined city-wealth measure.

The selected economic scenario can change GDP growth, prices, employment, and other rates during its active period and recovery. Economic conditions in the previous year affect fertility and migration in later years. Population and dependency ratios affect housing pressure, productivity, and public spending. Building service capacity, education, and infrastructure affect city indicators and modeled productivity. Demographic and economic feedback uses the previous state; it is not calculated as one simultaneous instant loop.

### Historical demographic and economic events

A selected demographic or economic scenario can trigger a citywide event. Each event has a start time, duration, affected groups, and recovery period.

- A direct demographic shock is applied once.
- Recovery flows are bounded.
- Economic rates move back toward their baseline as an event recovers.
- Demographic and economic events can overlap.
- The simulation log shows event names and whether they are active or recovering.

Historical event names indicate the source of inspiration. The game's rates and impacts are **illustrative synthetic assumptions**, not measured historical observations. Demographic recovery uses simplified flows; it does not reconstruct individual lives.

### City indicator calculations

City indicators start at 0. Their contributions come from placed buildings, building capacity, access to nearby amenities, factory pollution, river connections, housing availability, and relevant lesson mastery.

Generic building impacts are added for each placement using the catalog's game-balance scale. Core buildings use dedicated formulas for employment, service capacity, and placement. A factory contributes only when one is actually placed; the model does not award factory-related Wellbeing or Happiness in the absence of a factory. Each indicator is rounded and kept between **0 and 100**. Services that meet demand early in a run may become insufficient as the population grows.

The infrastructure assessment sums mastery-adjusted capacity of placed direct providers. Demand equals population, except that housing uses estimated households. Sanitation requires both wastewater and waste capacity. The unmet fraction is `max(0, demand - capacity) / max(demand, 1)`. A complete water or food deficit deducts 10 Wellbeing points; food also deducts 5 Happiness points. Complete energy, sanitation, healthcare, housing, emergency and green-space deficits deduct 5 points per affected indicator. Existing housing Happiness and factory pollution effects are not charged a second time. These weights can be overridden by the simulation rule's `infrastructure_penalties`.

#### Infrastructure systems and buildings counted

Only buildings actually placed on the map and explicitly classified as direct service providers count toward these systems. Capacities are illustrative game values, not real-world estimates. The priority shown is the priority used for recommendations when capacity is missing or insufficient.

| System | Priority | Placed buildings counted |
|---|---|---|
| Clean water | **CRITICAL** | Water treatment plant |
| Food | **CRITICAL** | Urban farm, food market, community kitchen, hydroponic greenhouse, food bank |
| Electricity | **CRITICAL** | Solar power plant, wind turbine, power station, rooftop solar installation |
| Sanitation | **CRITICAL** | Wastewater treatment and waste facility; both capacities are required |
| Housing | **HIGH** | Every placed residential building with housing capacity, including homes, apartments, affordable housing, shelters, townhouses, and student housing |
| Healthcare | **HIGH** | Clinic, hospital |
| Emergency response | **HIGH** | Fire station, emergency response center, rescue station |
| Transportation | **MEDIUM** | Bus station, rail station, bicycle hub, metro station, tram stop |
| Education | **MEDIUM** | School, childcare center, university, vocational school, adult learning center |
| Public safety | **MEDIUM** | Police station, security center, neighborhood watch post |
| Green space | **LOW** | Park, community garden, playground, urban forest, botanical garden, riverside greenway |

A bridge is recommended separately, at **MEDIUM** priority, only when placed buildings occupy both banks of the map's river and no bridge is present. It addresses river isolation; it does not count as general transport capacity. Other buildings in the same broad catalog categories are not automatically service providers: for example, water towers, reservoirs, desalination plants, recycling centers, composting facilities, pharmacies, airports, ports, parking garages, and internet hubs do not count toward the systems above. City-map baseline access rates and unplaced or unlocked buildings also do not add capacity.

The assessment can recommend transportation, education, and public-safety buildings for identified gaps, but those gaps do not currently deduct Wellbeing, Wealth, or Happiness directly. Digital connectivity, governance, community services, and food storage/logistics are not assessed for capacity shortages. Existing factory-pollution and housing-shortage scoring still applies separately.

The assessment and recommendations are available in the simulation metrics response, saved run's initial metrics, and final run summary. The summary lists the latest checkpoint's missing or insufficient buildings with priority, estimated capacity, demand, and gap. These results are illustrative, not proof of actual survival: transport networks, service dependencies, external supplies, staffing, local weather exposure and terrain suitability are not modeled. Deficits can reduce Resilience through the existing weakest-indicator rules; collapse still occurs when Resilience reaches zero. If a placed building lacks infrastructure classification, the simulation reports an error instead of estimating its capacity; catalog-backed buildings must be reseeded and custom buildings must be classified.

### Economic shocks and Resilience penalties

A new economic scenario starts every five years. Its annual macroeconomic effects are blended, within limits, with earlier scenarios that are still active or recovering. The model does **not** apply a second flat Wealth penalty on top of those effects.

At the start of a negative economic event, Resilience loses **10 points** when its configured recession severity is at least 70 and Wealth is below **35**, or **5 points** when Wealth is from **35** to below **50**. An event qualifies as negative when its severity is positive and its economic effects are negative or its economic rates show stress compared with the baseline. Positive and neutral economic events do not incur this penalty. Event durations are configured in months and affect annual impacts, including cumulative business closures.

### Weather scenario selection

- Every five-year stage is a weather opportunity with a default **5% chance** of producing a disaster. If no disaster is selected, that opportunity has no weather effect.
- When a disaster is selected, the model chooses a `WeatherData` hazard profile that is neither a neutral reference nor a benign-weather profile.
- Mapped cities draw from their configured `popular_weather_conditions`; other cities use the general hazard catalog.
- Consecutive disaster types differ when more than one type is available.
- A hybrid severity forecast is used only when its weather type matches the selected disaster. Otherwise, the severity in the selected hazard profile is used.
- The map's weather profile choices are representative options. They are not measured local weather probabilities, hazard return periods, or climate forecasts.
- Across 20 five-year opportunities in a 100-year run, a 5% chance at each opportunity gives approximately a **64% chance of at least one disaster**.

### Weather effects, protection, and recovery

- A weather profile's severity is a game scale, not a physical measurement.
- Its Wellbeing, Wealth, and Happiness values are illustrative **score-point changes**, not percentages or measured real-world impacts.
- If a hybrid forecast falls between profile tiers, the engine interpolates only between profiles of the selected weather type.
- Profile impacts already include the severity tier and reference duration. The model does not apply either factor a second time.
- Weather effects are calculated using the population and relevant protective capacity in place in the event year. Relevant placed-building capacity and lesson mastery can reduce negative effects, subject to a resilience cap. Protection does not reduce positive effects.
- Maps do not define weather footprints. The model applies exposure citywide rather than calculating a different effect for each tile.
- A neutral reference profile does not create an event.
- Each event is applied in its actual simulation year and only once per occurrence. Its duration and recovery period determine how much of its effect remains at later checkpoints. Repeated events have separate recovery periods, and their remaining effects can overlap.
- Annual history records the actual year of each event. The five-year progress log reports events since the previous checkpoint. A short-lived impact may have recovered before the next checkpoint.
- If a negatively affected indicator is below **50 after a weather effect** in the event year, **10 Resilience points** are deducted at the next checkpoint. Multiple events and penalties can be recorded in the same checkpoint period.

### Hybrid forecasts

Hybrid rules forecast weather severity, recession severity, and population growth at every five-year stage. Forecasts use that stage's selected weather, economic, and demographic scenarios.

The model's forecast horizon is measured in decades. A stage is mapped to `ceil(stage year / 10)`, so the 5-year and 10-year stages both use horizon 1, but each receives a forecast from its own scenario inputs.

These forecasts are derived from development scenarios, not observed local weather. They must not be used to predict actual local conditions.

### Social unrest

Under the default rule, social unrest is checked in **year 70**, after weather effects. If Happiness is below **55**, Happiness loses **15 points** and Resilience receives a further **10-point penalty**. Otherwise, the city remains calm.

Demographic, economic, and weather events begin at five-year stages. Each weather event uses its selected profile; related hazards are not automatically added as separate losses.

### City-map data and its limitations

The **35 seeded maps** use real city names, country codes, regions, and approximate city-center geography. Their generated grids are stylized game maps, not real street maps.

Population, economy, and infrastructure values in the seeded maps are synthetic game-scale baselines, not city census or measured infrastructure statistics. `popular_weather_conditions` maps season labels to exact `WeatherData.name` profiles. These profile choices are representative and do not express measured local hazard probabilities.

Seeding adds missing sample IDs and leaves existing map baselines unchanged.

## 6. Review results, Resilience, and end-of-run outcomes

### Read a simulation result

- Expand the selected-input details to review demographic, economic, and weather profiles, their assumptions, and planned weather-event years.
- In hybrid mode, the panel also shows the reference forecast median used for the selected stage.
- Compare the weakest indicator, population, Resilience, and event descriptions at each five-year checkpoint.
- A demographic or economic event can still be active or recovering when a weather event occurs.
- A saved run retains its own selected inputs and results. The live preview can differ because it uses configured rule profiles and the current browser layout, while a run uses the last server-saved city and independently selected scenarios.
- The saved plan records five-year weather opportunities and the disaster years actually selected by the 5% trials. If the city collapses early, later planned years are not reached.

> **[Screenshot placeholder — 07: Simulation Results and Run History]**  
> File: `screenshots/07-simulation-results-and-history.png`  
> Capture: Show the results chart, five-year checkpoints, population, the three indicators, Resilience, and the run-history view.

### How Resilience changes

Seeded maps start with a stable location-derived score from **1 to 30**. The default map and maps without a configured starting score start with **20**. These scores are synthetic game values, not real-world risk assessments. At every five-year checkpoint, Resilience changes according to the weakest of the three city indicators, with additional penalties for certain events.

At onset, a weather event with a negative impact on an indicator below 50 costs **10** Resilience if its configured severity is at least 50, or **5** otherwise. Weather recovery and beneficial weather add no penalty. A population decline or rapid growth under housing shortage costs **10** if the immediate population shock is at least 10% and Wellbeing or Happiness is below 35, or **5** when the weaker indicator is from 35 to below 50. Rapid growth means a configured growth rate of at least 10% per decade or an immediate increase of at least 10%. Event penalties are applied once at onset, not repeatedly during recovery.

The result summary lists the events that incurred resilience penalties, explains how the final score is calculated, and suggests an indicator to improve. The amounts listed are penalties before the checkpoint adjustment and score limits.

Under the default rule:

| Checkpoint condition | Resilience change |
|---|---:|
| All three indicators are at least 70 | **+6** |
| The weakest indicator is at least 50, but not all three are at least 70 | **−4** |
| The weakest indicator is at least 35 but below 50 | **−15** |
| The weakest indicator is below 35 | **−30** |

Resilience cannot rise above **100**. Event penalties can reduce it further.

**Example:** If the weakest indicator is 64 and Resilience is 90, the checkpoint adjustment reduces Resilience to 86. If a 10-point weather penalty also applies at that checkpoint, Resilience falls to 76.

If Resilience reaches **0**, the city collapses and the simulation run ends.

### End-of-run outcomes

To achieve a **Flourishing** result, the city must meet **all four** conditions at the end of the simulation:

- Wellbeing is at least **80**.
- Wealth is at least **80**.
- Happiness is at least **80**.
- Final Resilience is **greater than 75**—at least **76** on the game's integer scale.

If the city survives to the end but does not meet all four conditions, its result is **Fragile**.

### Final score

The final score combines the average of the three main indicators, final Resilience, and average recorded lesson mastery. Before rounding, it is calculated as:

**50% × average(Wellbeing, Wealth, Happiness) + 30% × final Resilience + up to 20 points for average recorded lesson mastery.**

If the city collapses, this total is multiplied by **the collapse year ÷ 100**. Resilience and the outcome are evaluated at five-year checkpoints, not every year.

After a run, select **View Results** or **View History** to review completed simulations.

## 7. Strategies worth trying

There is no single perfect city layout. Try different approaches, review the results, and adjust your plan.

1. **Start with the basics.** Check the map's existing housing stock, then add housing if demand requires it. Complete lessons to earn Building Energy and unlock new building categories. Check the cost before each placement.
2. **Think about location.** Try placing parks near residential areas and factories farther away. Compare the resulting indicators instead of assuming every placement is beneficial.
3. **Balance jobs and public services.** Factories, markets, and schools can support a more varied economy and help the city handle downturns. For weather scenarios, consider the relevant systems: green space and healthcare for heat, water and food systems for drought, and flood protection and emergency response for flooding.
4. **Work on the weakest indicator.** If Wellbeing is low, consider clinics, parks, and housing availability. If Wealth is low, consider buildings that support employment and education. If Happiness is low, consider local amenities and connections between neighborhoods.
5. **Simulate, review, and improve.** Study the events at each five-year checkpoint to understand why the city weakens. Improve the weakest indicator and run another simulation. As population grows, services that were sufficient early in the run may no longer meet demand.

## 8. Save your progress and manage your account

Eudapolis automatically saves your progress while you play. Check the save status to confirm that your data was recorded successfully and to spot possible save errors or conflicts.

Registering converts the current guest profile into a local account and preserves its progress. When you sign in to a different existing account, guest progress is copied only if that account has no saved city for the selected map. If it already has a saved city for that map, the two profiles are **not** merged automatically.

Account linking has a separate confirmation step and may archive conflicting city snapshots.

You must register or sign in to use the leaderboard. When you play as a guest, your progress and simulation history are tied to the active guest session. Save or register before switching accounts if you want to continue using that profile.
