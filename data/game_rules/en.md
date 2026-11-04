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

The simulation advances demographic and economic systems each year. The default rule covers 100 years; results show population, Health, Wealth, Happiness, Resilience, and recorded events at ten-year checkpoints.

Each run selects a demographic profile, an economic profile, and one weather scenario. The progress panel shows the selected values and explains their effects. The live city preview uses the rule's configured inputs and may differ. Historical runs retain their selected input details.

### How the current simulation works

- **Population:** Initial population comes from residential capacity and the selected people-per-home assumption. The model tracks five age cohorts, ages residents between cohorts, and calculates births and deaths from age-specific rates per 1,000 people per year. Results include working-age population, a dependency ratio, and a synthetic life-expectancy estimate. Domestic and international migration are tracked separately. The selected growth-per-decade value is converted into an annual net-growth target; economic conditions, housing pressure, and historical events can change the resulting migration and fertility. Household occupancy is not population density, and housing capacity stays fixed at the city's placed residential capacity.
- **Economic and demographic scenarios:** Each run uses annual economic rates for GDP growth, inflation, unemployment, wages, business closures, and investment. These are separate measures: recession severity is a 0–100 scenario stress score, not a GDP decline percentage. The model derives purchasing power, consumption, interest rates, business survival, public finances, and other bounded indices. Previous-year economic conditions affect later fertility and migration, while population and dependency ratios affect housing pressure, productivity, and public spending.
- **Historical events:** A selected demographic or economic scenario can trigger a citywide event with a start, duration, affected groups, and recovery period. Its direct demographic shock is applied once; recovery flows are bounded, and economic rates return toward their baseline as the event recovers. Economic and demographic events can overlap. Event names and active or recovery status appear in the simulation log. Historical references identify scenario inspiration; all model rates and impacts are illustrative synthetic assumptions, not measured historical observations.
- **City indicators:** Building impacts, service capacity relative to population, access to nearby amenities, factory pollution, river connections, and lesson mastery contribute to Health, Wealth, and Happiness. Each indicator is rounded and kept between 0 and 100. Services can become insufficient as population grows.
- **Economic shock:** The default rule schedules economic scenarios in year 30. Structured economic profiles change annual macroeconomic rates and do not receive a second flat recession penalty. Baseline or legacy profiles retain the economic-diversity Wealth adjustment.
- **Weather scenario:** Under the default rule, the selected weather profile is resolved in year 50. The catalog includes neutral conditions, river floods, heatwaves, cold waves, drought, heavy rain, flash floods, tropical cyclones, severe thunderstorms, tornadoes, strong winds, winter storms, dense fog, dust storms, wildfire smoke, coastal storm surge, and pleasant weather. The current development sampler chooses a weather type uniformly, then one of its profiles uniformly. These equal weights are for scenario testing; they are not local weather probabilities, return periods, or a climate forecast.
- **Weather effects:** A profile's severity is a game scale, not a physical measurement. Its Health, Wealth, and Happiness values are illustrative score-point changes for the profile, not percentages or measured real-world impacts. If a hybrid forecast falls between profile tiers, the engine interpolates only between profiles of the selected weather type. Profile impacts already include their severity tier and reference duration, so neither is applied a second time. Relevant placed building capacity and lesson mastery can reduce negative effects, subject to a resilience cap. Positive effects are not reduced by hazard protection. Current maps do not define weather footprints, so the engine applies citywide exposure rather than tile-by-tile effects. A neutral reference profile creates no event.
- **Duration and recovery:** The profile supplies a reference event duration and recovery period. The event is applied at its scheduled decade; later decade snapshots use any remaining recovery effect. Because the chart records decades, short events and recovery periods may happen between visible points. The profile already includes its severity and reference duration in its impact values.
- **Hybrid forecasts:** Hybrid rules use a synthetic model to forecast weather severity, recession severity, and population growth. It is derived from development scenarios and weather profiles, not observed local weather, so it should not be used to predict real-world conditions.
- **Social unrest:** Under the default rule, unrest is checked in year 70. If Happiness is below its configured threshold, Happiness and Resilience are reduced.

The default event years can differ when a simulation rule is changed. Weather scenarios are not automatically stacked with every related hazard; a run uses its selected profile rather than treating correlated hazards as independent losses.

### Resilience and Victory Conditions

Your city's **Resilience** changes at each decade according to its weakest indicator, with additional penalties for certain shocks. Under the default rule it rises by 6 when all indicators are at least 70; otherwise it falls by 4, 15, or 30 depending on whether the weakest indicator is at least 50, at least 35, or below 35. Event penalties can reduce it further.

If Resilience drops to **0**, your city collapses and the simulation run ends.

To achieve a **Prosperous** result, your city must meet all four conditions at the end of the simulation:

- Health must be at least **80**.
- Wealth must be at least **80**.
- Happiness must be at least **80**.
- Final Resilience must be **greater than 75** (at least **76** on the game's integer scale).

If your city survives until the end but fails to meet all four conditions, it will be classified as **Fragile**.

Your final score combines the average of your three main indicators, your final resilience, and your average lesson mastery. An early city collapse will reduce your score.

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