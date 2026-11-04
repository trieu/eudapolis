# EUDAPOLIS — PLAYER GUIDE

**Build a City. Shape a Civilization.**

## Game Objective

Welcome to **Eudapolis** — where you learn to build a city and shape a civilization.

Your mission is to plan, develop, and manage a city, then test its ability to grow, adapt, and survive across 100 years of economic shifts, demographic changes, environmental challenges, and unexpected crises.

Every decision matters. Where you place buildings, how you allocate resources, and how you balance economic growth, public wellbeing, and happiness will shape the future of your city and the generations who live in it.

Eudapolis is an educational city-building and civilization simulation game. It is designed to help you understand the interconnected systems that shape cities and societies. It is not a real-world urban forecasting tool, and its simulation outcomes should not be interpreted as predictions of actual future events.

Your results depend on your planning decisions, building placement, simulation rules, and the underlying data used in each scenario. There is no guaranteed path to success. Experiment, learn from the consequences, adapt your strategy, and discover what it takes to build a thriving civilization that lasts.

## 1. Learn and Earn Energy

Energy is the resource you need to construct buildings and develop your city.

- Every new city starts with **6 points building energy**. The energy indicator shows how much you have left.
- New games receive a random path of **21 lessons**, one per building category: seven easy, seven medium, then seven hard. Complete them in order in the **Learning Library**. Taking notes is optional.
- Scoring **at least 3 points** unlocks the lesson's building category and the next lesson. Higher mastery scores may also improve the effectiveness of related buildings.
- If you score below 3, you may retry that lesson. Energy earned on a retry is only the increase over your previous best score.

**Example:** A first-attempt score of 3 earns 3 energy and unlocks the lesson's building category.

Read each question carefully before answering. A passed lesson cannot be retaken. Older saved games retain their original unlock and attempt rules.

## 2. Build Your City

Once you have enough energy and have unlocked buildings, you can start developing your city.

- Open the **Build** menu, choose a building category, and select the building you want. Then click or tap an empty tile on the map. The building's energy cost will be deducted immediately.
- **Bridges can only be placed on river tiles.** All other buildings must be placed on land. Each tile can hold only one building.
- **Ports and ferry terminals must be placed on open land directly beside a river tile.** They cannot be placed on the river or elsewhere.
- Forests, mountains, lakes and other water, wetlands, deserts, and grasslands marked as protected natural areas cannot be built on. Bridges remain allowed on river tiles.
- Your city must have at least **one residential building** before you can run a simulation. Houses, apartments, and other residential buildings may have different population capacities.
- Use the map controls to pan, rotate, zoom in, or zoom out.
- To remove a building, click or tap it to open **Building details**. Review the displayed energy refund, then select **Remove building** and confirm. The refund is half the original building cost, rounded down.

**Example:** Removing a building that originally cost 3 energy gives you 1 energy back.

Always check the displayed building costs and unlock requirements before construction.

## 3. Understand Your City's Indicators

Your city is evaluated across three main dimensions: **Health, Wealth, and Happiness**.

These indicators are influenced by building types, their placement, and your lesson mastery. As your population grows, demand for jobs and public services grows as well.

Here are some examples of how buildings affect your city:

- **Parks and Markets:** Placing them near residential areas can improve access to local amenities.
- **Factories:** Create jobs and support the economy, but may also increase pollution around nearby residential areas.
- **Clinics and Schools:** Provide essential public services, but each building has a limited service capacity.
- **Bridges:** Connect areas on opposite sides of a river and help prevent isolation penalties when your city develops on both banks.

You can also use the map legend to identify rivers and areas affected by different buildings.

**Keep all three indicators in balance.** Focusing on just one can create problems elsewhere. For example, adding more housing may increase your population, but if schools, clinics, and other services cannot keep up, residents' quality of life may suffer.

## 4. Run the Simulation and Review Results

Once your city has at least one residential building, select **Complete City** to start the simulation.

The run uses the last server-saved city for the selected map, including all
saved buildings and lesson mastery. Unsaved browser edits are not included;
check that progress is saved before running. The live metrics preview may
still reflect unsaved edits.

The simulation advances demographic and economic systems each year. The default rule covers 100 years; results show population, Health, Wealth, Happiness, Resilience, and recorded events at ten-year checkpoints.

Each run selects a demographic profile and an economic profile, plus a weather profile for each planned weather opportunity. The progress panel shows the selected values and explains their effects. The live city preview uses the rule's configured inputs and may differ. Historical runs retain their selected input details.

### What happens in a run

1. **Load your saved city.** The simulation reads the selected map, saved building placements and lesson mastery. The map determines valid land, river and protected-area placements; it does not currently supply a local weather-risk map. A city without a saved residential building cannot run.
2. **Choose scenarios.** Each run independently selects one demographic profile and one economic profile. For every planned weather year it selects a weather type and then a profile of that type. Another run may receive different inputs even if you have not changed your city. The chosen values and planned weather scenarios are saved with the run.
3. **Set the initial population.** Residential home-equivalents are multiplied by the selected profile's people per home. For example, 4 home-equivalents at 2.8 people each represent 11.2 people in the model, shown as 11 after rounding. The run keeps the placed housing capacity fixed; it does not automatically construct new homes.
4. **Advance one year at a time.** The model uses the previous year's population and economic conditions to calculate feedback, then updates the economy and population. Scheduled demographic, economic and weather effects are resolved in their respective years. The model tracks population as fractional values internally and rounds the displayed population.
5. **Evaluate each decade.** The city layout and current population determine service coverage and building effects. Economic adjustments and any weather effect still present at that checkpoint modify the three city indicators. The model checks scheduled unrest, updates Resilience from the weakest indicator and relevant penalties, and stops if Resilience reaches 0.
6. **Save the outcome.** Results retain the selected inputs, planned weather years and city context, along with annual history, decade checkpoints, events and final summary. The results chart and progress log show decade checkpoints; an event can occur between them.

### How the current simulation works

- **Population:** Initial population comes from residential capacity and the selected people-per-home assumption. The model tracks five age cohorts, ages residents between cohorts, and calculates births and deaths from age-specific rates per 1,000 people per year. Results include working-age population, a dependency ratio, and a synthetic life-expectancy estimate. Domestic and international migration are tracked separately. The selected growth-per-decade value is converted into an annual net-growth target; economic conditions, housing pressure, and historical events can change the resulting migration and fertility. Household occupancy is not population density, and housing capacity stays fixed at the city's placed residential capacity.
- **Economic and demographic scenarios:** Each run uses annual economic rates for GDP growth, inflation, unemployment, wages, business closures, and investment. These are separate measures: recession severity is a 0–100 scenario stress score, not a GDP decline percentage. The model derives purchasing power, consumption, interest rates, business survival, public finances, and other bounded indices. Previous-year economic conditions affect later fertility and migration, while population and dependency ratios affect housing pressure, productivity, and public spending.
- **Historical events:** A selected demographic or economic scenario can trigger a citywide event with a start, duration, affected groups, and recovery period. Its direct demographic shock is applied once; recovery flows are bounded, and economic rates return toward their baseline as the event recovers. Economic and demographic events can overlap. Event names and active or recovery status appear in the simulation log. Historical references identify scenario inspiration; all model rates and impacts are illustrative synthetic assumptions, not measured historical observations.
- **City indicators:** Building impacts, service capacity relative to population, access to nearby amenities, factory pollution, river connections, and lesson mastery contribute to Health, Wealth, and Happiness. Each indicator is rounded and kept between 0 and 100. Services can become insufficient as population grows.
- **Economic shock:** The default rule schedules the selected economic scenario in year 30. V3 scenarios change annual macroeconomic rates and do not receive a second flat Wealth penalty; the baseline has no scenario shock. If a non-baseline scenario is selected and Wealth is below 50 at the scheduled year, Resilience loses 5 points. Month durations influence annual effects, including cumulative business closures.
- **Weather scenario:** The first weather opportunity is scheduled randomly from year 10 through 30; each subsequent opportunity follows after another random 10–30 years. Each opportunity selects a new non-reference weather type and profile; consecutive types differ when more than one type is available. Hybrid forecasts can adjust each event's severity. The catalog includes river floods, heatwaves, cold waves, drought, heavy rain, flash floods, tropical cyclones, severe thunderstorms, tornadoes, strong winds, winter storms, dense fog, dust storms, wildfire smoke, coastal storm surge, and pleasant weather. The development sampler chooses a type uniformly from the eligible types, then a profile uniformly within that type. These intervals and equal weights are for scenario testing; they are not local weather probabilities, return periods, or a climate forecast.
- **Weather effects:** A profile's severity is a game scale, not a physical measurement. Its Health, Wealth, and Happiness values are illustrative score-point changes for the profile, not percentages or measured real-world impacts. If a hybrid forecast falls between profile tiers, the engine interpolates only between profiles of the selected weather type. Profile impacts already include their severity tier and reference duration, so neither is applied a second time. Relevant placed building capacity and lesson mastery can reduce negative effects, subject to a resilience cap. Positive effects are not reduced by hazard protection. Current maps do not define weather footprints, so the engine applies citywide exposure rather than tile-by-tile effects. A neutral reference profile creates no event.
- **Duration and recovery:** Each event is resolved in its actual simulation year. Its duration and recovery period determine the effect remaining at later snapshots; each new occurrence is applied once. The annual history records event years, while the decade log reports events that occurred since the previous checkpoint. A weather-related resilience penalty, when applicable, is carried to the next checkpoint. Short-lived impacts can recover before that checkpoint.
- **Hybrid forecasts:** Hybrid rules use a synthetic model to forecast weather severity, recession severity, and population growth. It is derived from development scenarios and weather profiles, not observed local weather, so it should not be used to predict real-world conditions.
- **Social unrest:** Under the default rule, unrest is checked in year 70 after weather effects. If Happiness is below 55, it loses 15 points and Resilience receives a further 10-point penalty. Otherwise, the city remains calm.

The default demographic and economic event years can differ when a simulation rule is changed. Weather events use their individual selected profiles; related hazards are not automatically added as independent losses.

### How to interpret the simulation

**Population and households**

- Population is accounted for as **previous population + births − deaths + net domestic migration + net international migration**. People also move between the five age groups as they age; that transition alone does not add or remove residents.
- Fertility and mortality assumptions are annual rates per 1,000 people in the modeled age group. The game uses aggregate cohorts, not individual families or a complete breakdown by sex or occupation.
- The growth-per-decade value is a target, not a guarantee. For example, `0.06` means a **6% target over a decade**, not 6% per year. Births, deaths, migration, economic conditions, housing pressure and events determine the realized result.
- When population exceeds the fixed housing capacity, housing pressure can lower fertility, discourage net migration and reduce productivity. Regular and recovery migration flows are bounded; a direct event shock is handled separately.

**Economy and public services**

- GDP growth, inflation, unemployment and wage growth are different economic measures. Unemployment is a rate level; recession severity is a game stress index. A higher inflation rate can weaken purchasing power when wages do not keep up.
- The model also tracks synthetic indices for income, consumption, businesses, investment, property values and productive capital. Income or higher property prices are not added directly to one combined measure of city wealth. These indices are illustrative, not currency amounts.
- The selected economic scenario can change GDP growth, prices, employment and other rates for its active period and recovery. Building service capacity, education and infrastructure feed into city metrics and modeled productivity; demographic and economic feedback uses earlier state rather than a simultaneous instant loop.
- A historical scenario name describes its inspiration. The game does not claim that its shock values reproduce that event's historical statistics. Demographic recovery is represented by simplified flows; it is not a reconstruction of actual individual lives.

**Weather, events and the chart**

- The first planned weather year and every later interval are independently drawn from **10–30 years inclusive**. For example, a run might schedule opportunities in years 12, 27 and 55. Those years are a game scenario schedule, not measured local disaster frequencies.
- The neutral reference profile is excluded from new weather opportunities; pleasant weather can still have beneficial effects. If the city collapses early, later planned years are not reached. The list shows planned years, not a promise that every event occurred.
- A weather event is calculated using the city's relevant protective capacity and population at the event year. Negative effects can be reduced by protection; positive effects are not. Repeated events have separate recovery periods, and remaining effects can overlap.
- If an event occurs in year 12, its actual year appears in annual history and the event is reported at the year-20 checkpoint. A short-lived impact may already have recovered by year 20, so the checkpoint's indicator values need not show the full year-12 shock.
- At the event year, if a negatively affected indicator is below 50 after the weather effect, **10 Resilience points** are deducted at the next checkpoint. Multiple events and their penalties can be recorded in the same checkpoint period.

**Reading a run**

- Expand the selected-input details to see the demographic, economic and weather profiles, their assumptions, and planned weather years. In hybrid mode the panel also shows the forecast median used for the selected decade.
- Compare the weakest indicator, population, Resilience and event descriptions at each checkpoint. A historical demographic or economic event can be active or recovering at the same time as a weather event.
- A saved run preserves its own selected inputs and results. The live preview can differ because it uses the rule's configured profiles and the current browser layout, whereas a run uses the last server-saved city and independently selected scenarios.

### Resilience and Victory Conditions

Your city starts with **100 Resilience**. At each decade, Resilience changes according to its weakest indicator, with additional penalties for certain shocks. Under the default rule it rises by 6 when all indicators are at least 70; otherwise it falls by 4, 15, or 30 depending on whether the weakest indicator is at least 50, at least 35, or below 35. Resilience cannot rise above 100. Event penalties can reduce it further.

For example, if the weakest indicator is 64 and Resilience was 90, the decade adjustment reduces it to 86. A 10-point weather penalty carried to that checkpoint would reduce it further to 76.

If Resilience drops to **0**, your city collapses and the simulation run ends.

To achieve a **Prosperous** result, your city must meet all four conditions at the end of the simulation:

- Health must be at least **80**.
- Wealth must be at least **80**.
- Happiness must be at least **80**.
- Final Resilience must be **greater than 75** (at least **76** on the game's integer scale).

If your city survives until the end but fails to meet all four conditions, it will be classified as **Fragile**.

Your final score combines the average of your three main indicators, your final resilience, and your average lesson mastery. An early city collapse will reduce your score.

More precisely, before rounding, the score is **50% of the average of Health, Wealth and Happiness, plus 30% of Resilience, plus up to 20 points for average recorded lesson mastery**. If the city collapses, that total is multiplied by the collapse year divided by 100. Resilience and the outcome are evaluated at decade checkpoints, not every year.

After a simulation is complete, select **View Results** or **View History** to review your completed runs.

## 5. Strategies Worth Trying

There is no single perfect way to build a city. Experiment with different layouts, observe the results, and adjust your strategy as you play.

1. **Start with the basics.** Build one house first, then complete lessons to earn more energy and unlock additional buildings. Always check construction costs before placing a building.

2. **Think carefully about building placement.** Try placing parks near residential areas and factories farther away. Compare how your indicators change instead of assuming every placement will have a positive effect.

3. **Balance jobs and public services.** Factories, markets, and schools can help create a more diverse economy and improve your city's ability to handle economic downturns. For weather scenarios, consider the relevant systems: green space and healthcare for heat, water and food systems for drought, or flood protection and emergency response for flooding.

4. **Focus on your weakest indicator.** If Health is low, consider adding clinics or parks. If Wealth is low, look at buildings that support employment and education. If Happiness is low, consider improving local amenities and connections between neighborhoods.

5. **Simulate, review, and improve.** Study the events that occur in each decade to understand why your city becomes weaker. Then focus on the weakest indicator and run another simulation. Remember that as your population grows, services that were sufficient at the beginning may no longer meet demand.

## 6. Save Your Progress and Manage Your Account

Eudapolis automatically saves your progress while you play. Check the save status to make sure your data has been recorded successfully and to identify potential saving errors or conflicts.

When playing as a guest, your progress and simulation history are available only while your guest session remains active.

To access the leaderboard, you need to register or sign in to an account.

**Important:** Signing in to an existing account may replace your current guest profile. Your guest progress and history are not automatically merged into the account you sign in with.