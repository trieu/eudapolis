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

- Background music starts automatically when the map is ready. If your browser blocks autoplay, tap the music button or interact with the page to start it. Use the music button in the header to turn it on or off; your choice is saved in this browser. Music pauses when the page is hidden.
- **Select map** shows up to three maps per page, including the default map. Each card shows its grid, protected tiles, starting population and housing units, plus Wellbeing, Wealth and Happiness for played cities. The current map includes unsaved edits; other maps show scores calculated from their saved cities. The default map derives population and housing from buildings; progress is saved separately for each map.
- Open the **Build** menu, choose a building category, and select the building you want. Then click or tap an empty tile on the map. The building's energy cost will be deducted immediately.
- **Bridges can only be placed on river tiles.** All other buildings must be placed on land. Each tile can hold only one building.
- **Street lighting can only be placed on an empty road tile.** Other buildings cannot be placed on roads.
- **Ports, ferry terminals, flood barriers and flood pumping stations must be placed on open land directly beside a river tile.** They cannot be placed on the river or elsewhere.
- Forests, mountains, lakes and other water, wetlands, deserts, and grasslands marked as protected natural areas cannot be built on. Bridges remain allowed on river tiles.
- Your city must have at least one **placed residential building** before you can run a simulation. Map base housing stock alone does not qualify.
- Use the map controls to pan, rotate, zoom in, or zoom out.
- To remove a building, click or tap it to open **Building details**. Review the displayed energy refund, then select **Remove building** and confirm. The refund is half the original building cost, rounded down.

**Example:** Removing a building that originally cost 3 energy gives you 1 energy back.

Always check the displayed building costs and unlock requirements before construction.

## 3. Understand Your City's Indicators

Your city is evaluated across three main dimensions: **Wellbeing, Wealth, and Happiness**.

These indicators are influenced by building types, their placement, and your lesson mastery. As your population grows, demand for jobs and public services grows as well.

The live indicators recalculate as you place buildings and are rounded to whole points. **A new city starts at 0 Wellbeing, 0 Wealth, and 0 Happiness.** Map population, housing stock, and real-city statistics do not give score points; placed buildings do. Building type, count, capacity, placement, and lesson mastery determine each contribution. Weather and economic events can still change scores during a run. A simulation requires at least one placed residential building. The results panel shows the last completed run and its recorded buildings; run the simulation again to include later edits.

Here are some examples of how buildings affect your city:

- **Parks and Markets:** Placing them near residential areas can improve access to local amenities.
- **Factories:** Create jobs and support the economy, but may also increase pollution around nearby residential areas.
- **Clinics and Schools:** Provide essential public services, but each building has a limited service capacity.
- **Bridges:** Connect areas on opposite sides of a river and help prevent isolation penalties when your city develops on both banks.

You can also use the map legend to identify rivers and areas affected by different buildings.

**Keep all three indicators in balance.** Focusing on just one can create problems elsewhere. For a mapped city, adding housing increases supply but does not create residents; population changes through demographic rates and scenarios. Excess supply can create vacancies, while insufficient services can still reduce residents' quality of life.

## 4. Run the Simulation and Review Results

Once your city has at least one residential building, select **Complete City** to start the simulation.

The run uses the last server-saved city for the selected map, including all
saved buildings and lesson mastery. Unsaved browser edits are not included;
check that progress is saved before running. The live metrics preview may
still reflect unsaved edits.

The simulation advances demographic and economic systems each year. The default rule covers 100 years; results show population, Wellbeing, Wealth, Happiness, Resilience, and recorded events at five-year checkpoints.

Each run selects initial demographic and economic profiles, plus a new demographic, economic and weather scenario every five years. The progress panel shows the selected values and explains their effects. The live city preview uses the rule's configured inputs and may differ. Historical runs retain their selected input details.

### What happens in a run

1. **Load your saved city.** The simulation reads the selected map, saved building placements and lesson mastery. The map determines valid land, river and protected-area placements and may define preferred weather profiles; it does not provide local exposure maps or measured hazard probabilities. A city must have at least one placed residential building; map base housing stock alone is not enough.
2. **Choose scenarios.** Each run selects initial demographic and economic profiles and a fresh demographic, economic and weather scenario for each five-year stage. For a mapped city, weather profiles are selected from its `popular_weather_conditions` when configured; otherwise the general non-reference catalog is used. Another run may receive different inputs even if you have not changed your city. The planned scenarios are saved with the run.
3. **Set the initial population and housing stock.** A selected city map supplies its base population, existing housing units, average household size and annual demographic rates. Placed residential buildings add housing units but do not add residents. For cities without a selected map, the legacy estimate still derives initial population from residential capacity and the selected people-per-home input.
4. **Advance one year at a time.** The model uses the previous year's population and economic conditions to calculate feedback, then updates the economy and population. Scheduled demographic, economic and weather effects are resolved in their respective years. The model tracks population as fractional values internally and rounds the displayed population.
5. **Evaluate every five years.** The city layout and current population determine service coverage and building effects. Economic adjustments and any weather effect still present at that checkpoint modify the three city indicators. The model checks scheduled unrest, updates Resilience from the weakest indicator and relevant penalties, and stops if Resilience reaches 0.
6. **Save the outcome.** Results retain the selected inputs, planned scenarios and city context, along with annual history, five-year checkpoints, events and final summary. The results chart and progress log show five-year checkpoints; an effect can continue between them.

### How the current simulation works

- **Population:** For mapped cities, initial population comes from the map's base demographics, not the number of placed homes. Annual birth, death, immigration and emigration rates are applied to that population; the selected demographic scenario adjusts the map's annual growth baseline. Five age cohorts, domestic and international migration, working-age population, dependency ratio and a synthetic life-expectancy estimate are tracked. Housing pressure can constrain fertility and migration, while adding housing alone never creates population.
- **Housing:** Total housing units equal map base housing stock plus the capacity of placed residential buildings. Estimated households are the population divided by the current average household size, rounded to the nearest whole household. Occupied units are the lesser of estimated households and available units; vacant units are the remainder. Average people per occupied unit is population divided by occupied units, occupancy is occupied units divided by total units, and the supply-demand ratio is total units divided by estimated households. If there are no occupied units, average people per occupied unit is zero.
- **Housing market:** Map-level `housing_thresholds` configure healthy occupancy and supply-demand ranges, as well as vacancy and oversupply warnings. Housing availability contributes to Wellbeing, overcrowding pressures Happiness, and excessive vacancy reduces Wealth and residential investment attractiveness. Housing surplus gradually lowers property values and improves affordability; shortages reduce affordability and discourage migration. The simulation reports construction incentives, but physical building placement remains player-driven.
- **Economic and demographic scenarios:** Each run uses annual economic rates for GDP growth, inflation, unemployment, wages, business closures, and investment. These are separate measures: recession severity is a 0–100 scenario stress score, not a GDP decline percentage. The model derives purchasing power, consumption, interest rates, business survival, public finances, and other bounded indices. Previous-year economic conditions affect later fertility and migration, while population and dependency ratios affect housing pressure, productivity, and public spending.
- **Historical events:** A selected demographic or economic scenario can trigger a citywide event with a start, duration, affected groups, and recovery period. Its direct demographic shock is applied once; recovery flows are bounded, and economic rates return toward their baseline as the event recovers. Economic and demographic events can overlap. Event names and active or recovery status appear in the simulation log. Historical references identify scenario inspiration; all model rates and impacts are illustrative synthetic assumptions, not measured historical observations.
- **City indicators:** Scores start at zero and are built from placed buildings, their capacity, access to nearby amenities, factory pollution, river connections, housing availability and relevant lesson mastery. Generic building impacts are added per placement using the catalog's game-balance scale. Core buildings use dedicated employment, service-capacity and placement formulas; an absent factory gives no free Wellbeing or Happiness. Each indicator is rounded and kept between 0 and 100. Services can become insufficient as population grows.
- **Economic shock:** A new economic scenario starts every five years. Its annual macroeconomic impacts are blended with earlier active or recovering scenarios; there is no second flat Wealth penalty. When a non-baseline economic event starts and Wealth is below 50, Resilience loses 5 points. Month durations influence annual effects, including cumulative business closures.
- **Weather scenario:** Each five-year opportunity has a default **5% chance** of producing a disaster. If no disaster is selected, no weather effect is applied at that opportunity. On a hit, the simulation chooses a non-reference, non-benign `WeatherData` hazard profile; mapped cities draw from their `popular_weather_conditions`, while other cities use the general hazard catalog. Consecutive disaster types differ when more than one type is available. Hybrid severity forecasts are applied when the forecast stage's weather type matches the selected disaster; otherwise the profile's severity is used. City profile sets are representative choices, not local weather probabilities, hazard return periods, or a climate forecast. Over 20 five-year trials, a 5% chance gives about a 64% chance of at least one disaster.
- **Weather effects:** A profile's severity is a game scale, not a physical measurement. Its Wellbeing, Wealth, and Happiness values are illustrative score-point changes for the profile, not percentages or measured real-world impacts. If a hybrid forecast falls between profile tiers, the engine interpolates only between profiles of the selected weather type. Profile impacts already include their severity tier and reference duration, so neither is applied a second time. Relevant placed building capacity and lesson mastery can reduce negative effects, subject to a resilience cap. Positive effects are not reduced by hazard protection. Maps do not define weather footprints, so the engine applies citywide exposure rather than tile-by-tile effects. A neutral reference profile creates no event.
- **Duration and recovery:** Each event is resolved in its actual simulation year. Its duration and recovery period determine the effect remaining at later snapshots; each new occurrence is applied once. The annual history records event years, while the five-year log reports events since the previous checkpoint. A weather-related resilience penalty, when applicable, is carried to the next checkpoint. Short-lived impacts can recover before that checkpoint.
- **Hybrid forecasts:** Hybrid rules forecast weather severity, recession severity, and population growth at every five-year stage using that stage's selected weather, economic, and demographic scenarios. A weather-severity forecast is applied to a disaster only when its type matches the stage's selected weather; otherwise the selected hazard profile's severity is used. The model's horizon input is measured in decades, so a stage maps to `ceil(stage year / 10)`; the 5- and 10-year stages both use horizon 1 but get forecasts from their own scenario inputs. The model is derived from development scenarios, not observed local weather, so it should not be used to predict real-world conditions.
- **Social unrest:** Under the default rule, unrest is checked in year 70 after weather effects. If Happiness is below 55, it loses 15 points and Resilience receives a further 10-point penalty. Otherwise, the city remains calm.

Demographic, economic and weather events start at five-year stages. Weather events use their individual selected profiles; related hazards are not automatically added as independent losses.

### How to interpret the simulation

**Population and households**

- Population is accounted for as **previous population + births − deaths + net domestic migration + net international migration**. People also move between the five age groups as they age; that transition alone does not add or remove residents. For mapped cities, base population and annual rates come from the selected city map.
- Fertility and mortality assumptions are annual rates per 1,000 people in the modeled age group. The game uses aggregate cohorts, not individual families or a complete breakdown by sex or occupation.
- City-map annual growth, birth, death, immigration and emigration fields are proportions per year (`0.01` means 1%). Seeded population, economy and infrastructure values are game-scale synthetic baselines, not city census statistics; birth, death and migration assumptions balance to the configured growth rate.
- The 35 seeded maps use real city names, country codes, regions and approximate city-center geography; their generated grids are still stylized game maps, not real street maps. `popular_weather_conditions` maps season labels to exact `WeatherData.name` profiles. Those profile choices are representative, not measured local hazard probabilities. Seeding adds missing sample IDs and leaves existing map baselines unchanged.
- The growth-per-decade value is a target, not a guarantee. For example, `0.06` means a **6% target over a decade**, not 6% per year. Births, deaths, migration, economic conditions, housing pressure and events determine the realized result.
- Housing demand is estimated from population and average household size, not from building count. When households exceed available units, housing pressure can lower fertility, discourage net migration and reduce productivity. When units exceed demand, vacancy rises and investment signals weaken without generating residents. Regular and recovery migration flows are bounded; a direct event shock is handled separately.

**Economy and public services**

- GDP growth, inflation, unemployment and wage growth are different economic measures. Unemployment is a rate level; recession severity is a game stress index. A higher inflation rate can weaken purchasing power when wages do not keep up.
- The model also tracks synthetic indices for income, consumption, businesses, investment, property values and productive capital. Income or higher property prices are not added directly to one combined measure of city wealth. These indices are illustrative, not currency amounts.
- The selected economic scenario can change GDP growth, prices, employment and other rates for its active period and recovery. Building service capacity, education and infrastructure feed into city metrics and modeled productivity; demographic and economic feedback uses earlier state rather than a simultaneous instant loop.
- A historical scenario name describes its inspiration. The game does not claim that its shock values reproduce that event's historical statistics. Demographic recovery is represented by simplified flows; it is not a reconstruction of actual individual lives.

**Weather, events and the chart**

- Weather opportunities occur in years **5, 10, 15, and so on**. The saved plan records both the five-year opportunities and the disaster years actually selected by the 5% trials. If the city collapses early, later planned years are not reached.
- Neutral reference and benign weather profiles are excluded from disaster selection. The schedule is a game probability, not measured local disaster frequency.
- A weather event is calculated using the city's relevant protective capacity and population at the event year. Negative effects can be reduced by protection; positive effects are not. Repeated events have separate recovery periods, and remaining effects can overlap.
- The annual history records each event's actual year. A short-lived impact can recover before a later five-year checkpoint, so that later checkpoint need not show the full earlier shock.
- At the event year, if a negatively affected indicator is below 50 after the weather effect, **10 Resilience points** are deducted at the next checkpoint. Multiple events and their penalties can be recorded in the same checkpoint period.

**Reading a run**

- Expand the selected-input details to see the demographic, economic and weather profiles, their assumptions, and planned event years. In hybrid mode the panel also shows the reference forecast median used for the selected stage.
- Compare the weakest indicator, population, Resilience and event descriptions at each checkpoint. A historical demographic or economic event can be active or recovering at the same time as a weather event.
- A saved run preserves its own selected inputs and results. The live preview can differ because it uses the rule's configured profiles and the current browser layout, whereas a run uses the last server-saved city and independently selected scenarios.

### Resilience and Victory Conditions

Your city starts with **100 Resilience**. Every five years, Resilience changes according to its weakest indicator, with additional penalties for certain shocks. Under the default rule it rises by 6 when all indicators are at least 70; otherwise it falls by 4, 15, or 30 depending on whether the weakest indicator is at least 50, at least 35, or below 35. Resilience cannot rise above 100. Event penalties can reduce it further.

For example, if the weakest indicator is 64 and Resilience was 90, the stage adjustment reduces it to 86. A 10-point weather penalty at that checkpoint would reduce it further to 76.

If Resilience drops to **0**, your city collapses and the simulation run ends.

To achieve a **Flourishing** result, your city must meet all four conditions at the end of the simulation:

- Wellbeing must be at least **80**.
- Wealth must be at least **80**.
- Happiness must be at least **80**.
- Final Resilience must be **greater than 75** (at least **76** on the game's integer scale).

If your city survives until the end but fails to meet all four conditions, it will be classified as **Fragile**.

Your final score combines the average of your three main indicators, your final resilience, and your average lesson mastery. An early city collapse will reduce your score.

More precisely, before rounding, the score is **50% of the average of Wellbeing, Wealth and Happiness, plus 30% of Resilience, plus up to 20 points for average recorded lesson mastery**. If the city collapses, that total is multiplied by the collapse year divided by 100. Resilience and the outcome are evaluated at five-year checkpoints, not every year.

After a simulation is complete, select **View Results** or **View History** to review your completed runs.

## 5. Strategies Worth Trying

There is no single perfect way to build a city. Experiment with different layouts, observe the results, and adjust your strategy as you play.

1. **Start with the basics.** Check the selected map's existing housing stock, then add housing if demand requires it. Complete lessons to earn energy and unlock additional buildings. Always check construction costs before placing a building.

2. **Think carefully about building placement.** Try placing parks near residential areas and factories farther away. Compare how your indicators change instead of assuming every placement will have a positive effect.

3. **Balance jobs and public services.** Factories, markets, and schools can help create a more diverse economy and improve your city's ability to handle economic downturns. For weather scenarios, consider the relevant systems: green space and healthcare for heat, water and food systems for drought, or flood protection and emergency response for flooding.

4. **Focus on your weakest indicator.** If Wellbeing is low, consider clinics, parks and housing availability. If Wealth is low, look at buildings that support employment and education. If Happiness is low, consider improving local amenities and connections between neighborhoods.

5. **Simulate, review, and improve.** Study the events that occur in each five-year stage to understand why your city becomes weaker. Then focus on the weakest indicator and run another simulation. Remember that as your population grows, services that were sufficient at the beginning may no longer meet demand.

## 6. Save Your Progress and Manage Your Account

Eudapolis automatically saves your progress while you play. Check the save status to make sure your data has been recorded successfully and to identify potential saving errors or conflicts.

Registering converts the current guest profile to a local account and preserves its progress. When signing in to a different existing account, guest progress is copied only when that account has no saved city for the selected map; otherwise the two profiles are not automatically merged. Linking accounts has a separate confirmation step and can preserve conflicting city snapshots in an archive.

To access the leaderboard, you need to register or sign in to an account.

When playing as a guest, your progress and simulation history are tied to the active guest session. Save or register before switching accounts if you want to keep using that profile.