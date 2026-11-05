# Eudapolis --- Game Story Development

## Civilization, Human Nature, and the Dynamics of Power

**Document type:** Game narrative and systems design\
**Project:** Eudapolis\
**Version:** 1.0\
**Date:** 2026-11-05\
**Status:** Concept development

------------------------------------------------------------------------

## 1. Vision

Eudapolis is a civilization simulation in which players build and govern
a city while discovering how human behavior, institutions, power,
economics, and the environment shape the long-term fate of a society.

The game should go beyond conventional city-building. Buildings and
infrastructure matter, but they are only part of the system. A
civilization is also shaped by the people who inhabit it, the incentives
they respond to, the institutions they create, and the way power is
distributed and constrained.

**Core narrative premise**

> A civilization is not built by buildings alone. It is built by the
> choices of the people who live inside them.

The central question is:

> Can people build a civilization better than the limits and
> contradictions of their own nature?

The game should not assume that humanity is inherently bad, that power
is always corrupt, or that every civilization must collapse. It should
model competing forces and allow different outcomes to emerge from
player decisions, initial conditions, institutions, and external shocks.

## 2. Intellectual Foundations

The story and simulation framework draws inspiration from three books.
They are conceptual foundations, not literal game rules or claims that
the books provide a complete scientific model.

### 2.1 Why Empires Fall --- Peter Heather and John Rapley

**Design role:** Civilization lifecycle and historical dynamics.

This book provides a lens for exploring how economic development,
political structures, regional shifts, external pressures, and
institutional weaknesses can contribute to the transformation or decline
of large political systems.

**Ideas to translate into gameplay:**

-   Economic expansion can create new concentrations of wealth and
    influence.
-   Peripheral regions can develop their own economic and political
    strength.
-   Fiscal pressure can weaken the capacity of government.
-   Institutional rigidity can make adaptation difficult.
-   External shocks can expose vulnerabilities that accumulated over
    time.
-   Decline is usually multi-causal; it should not be triggered by one
    simplistic variable.

**Gameplay systems:**

  -----------------------------------------------------------------------
  System                              Possible simulation effects
  ----------------------------------- -----------------------------------
  Economic expansion                  GDP, employment, productivity,
                                      trade growth

  Wealth concentration                Inequality, political influence,
                                      social mobility

  Regional development                Migration, regional autonomy, new
                                      power centers

  Political fragmentation             Coordination costs, legitimacy,
                                      conflict risk

  Fiscal capacity                     Public services, infrastructure
                                      maintenance, debt

  Institutional resilience            Adaptation, continuity, crisis
                                      response

  External shocks                     War, disasters, trade disruption,
                                      migration
  -----------------------------------------------------------------------

**Design principle:** Growth should create opportunities and new
dependencies. It should not automatically cause collapse.

### 2.2 Seven Deadly Sins: The Biology of Being Human --- Guy Leschziner

**Design role:** Human behavior and behavioral dynamics.

The book offers a biological and neuroscientific perspective on
behaviors traditionally described through the framework of the seven
deadly sins. Eudapolis can use this as inspiration for modeling human
tendencies, incentives, and trade-offs.

These dimensions must not be treated as direct measurements of an
individual's morality or as fixed personality labels. They are better
represented as contextual behavioral tendencies that vary across people,
groups, and circumstances.

  ------------------------------------------------------------------------
  Dimension         Behavioral        Potential          Potential harmful
                    interpretation    constructive       effects
                                      effects            
  ----------------- ----------------- ------------------ -----------------
  Greed             Accumulation and  Saving,            Exploitation,
                    material          investment,        monopoly,
                    acquisition       entrepreneurship   excessive
                                                         concentration

  Pride             Status, identity, Leadership, civic  Arrogance,
                    recognition       identity,          exclusion,
                                      achievement        resistance to
                                                         correction

  Envy              Social comparison Aspiration,        Resentment,
                    and status        competition,       distrust,
                    competition       demands for        destructive
                                      fairness           rivalry

  Wrath             Response to       Resistance to      Violence,
                    threat,           abuse, pressure    polarization,
                    frustration, or   for reform         unrest
                    perceived                            
                    injustice                            

  Sloth             Effort avoidance  Rest, conservation Disengagement,
                    and reduced       of effort,         low
                    engagement        specialization     participation,
                                                         reduced
                                                         productivity

  Gluttony          Excessive         Demand, commercial Waste, resource
                    consumption and   activity           depletion,
                    acquisition                          ecological
                                                         pressure

  Lust              Sexual            Intimacy,          Coercion,
                    motivation,       relationships,     exploitation,
                    attraction, and   reproduction       instability when
                    bonding                              safeguards fail
  ------------------------------------------------------------------------

**Design principle:** No behavioral tendency should be universally good
or bad. Its effects depend on intensity, context, incentives,
institutions, and consequences.

**Possible gameplay applications:**

-   Household and population behavior.
-   Consumer demand and saving patterns.
-   Workplace participation and productivity.
-   Social comparison and perceived inequality.
-   Community cohesion and conflict.
-   Fertility, household formation, and migration decisions.
-   Public responses to crises and policy changes.

### 2.3 Power: A New Social Analysis --- Bertrand Russell

**Design role:** Political, institutional, and organizational dynamics.

Russell's analysis provides a framework for exploring how power is
acquired, exercised, maintained, distributed, and challenged.

**Power domains in Eudapolis:**

  -----------------------------------------------------------------------
  Power domain                        Possible actors
  ----------------------------------- -----------------------------------
  Economic power                      Corporations, banks, investors,
                                      landowners

  Political power                     Government, elected officials, city
                                      councils

  Religious and cultural power        Religious institutions, cultural
                                      organizations

  Coercive power                      Military, police, security
                                      institutions

  Knowledge power                     Schools, universities, research
                                      institutes

  Media and opinion power             News organizations, broadcasters,
                                      public platforms

  Organizational power                Unions, associations, civic groups,
                                      community networks
  -----------------------------------------------------------------------

These actors should have different goals, resources, constraints, and
levels of public legitimacy. They may cooperate, compete, negotiate, or
come into conflict.

**Gameplay applications:**

-   Policy influence and lobbying.
-   Public trust and institutional legitimacy.
-   Checks and balances.
-   Corruption and accountability.
-   Media influence and public opinion.
-   Collective action and organized interests.
-   Negotiation between government, business, and civil society.

**Design principle:** Power is not automatically harmful. It can
coordinate collective action and provide stability, but concentrated and
unaccountable power can undermine institutions and public trust.

------------------------------------------------------------------------

## 3. The Core Civilization Model

The three intellectual foundations can be combined into a three-layer
model.

### Layer 1 --- Human Nature

**Scope:** Individuals, households, and social groups.

Representative dimensions:

-   Desire and aspiration.
-   Fear and perceived security.
-   Material incentives.
-   Social status and comparison.
-   Trust and cooperation.
-   Risk perception.
-   Group identity and belonging.

The behavioral layer influences how people respond to opportunities,
policies, scarcity, inequality, and shocks.

### Layer 2 --- Power and Institutions

**Scope:** Organizations and systems of governance.

Representative dimensions:

-   Distribution of political and economic influence.
-   Institutional legitimacy.
-   Accountability and corruption.
-   Rule of law.
-   Public participation.
-   Organizational capacity.
-   Media and information influence.

The institutional layer mediates between individual behavior and
civilization-wide outcomes.

### Layer 3 --- Civilization Dynamics

**Scope:** City, regional, and society-wide outcomes.

Representative dimensions:

-   Demographics.
-   Economic complexity and productivity.
-   Wealth distribution.
-   Infrastructure and public services.
-   Environmental conditions.
-   Regional development.
-   Fiscal sustainability.
-   Social cohesion and resilience.

The civilization layer captures aggregate outcomes and long-term
structural change.

### Emergent outcomes

The interaction of these layers can produce:

-   Prosperity.
-   Social mobility.
-   Inequality.
-   Institutional stability or decay.
-   Political conflict.
-   Economic crisis.
-   Environmental degradation.
-   Adaptation and recovery.
-   Transformation or collapse.

**Conceptual feedback loop:**

`Human behavior → Power and institutions → Civilization outcomes → Changed incentives and living conditions → Human behavior`

This feedback loop is the central narrative engine of Eudapolis.

------------------------------------------------------------------------

## 4. Central Story --- The Rise and Future of Eudapolis

### 4.1 Story premise

The player begins with a small settlement and is responsible for guiding
it through a century of development.

The objective is not simply to maximize population, GDP, or the number
of buildings. The player must balance material prosperity, human
wellbeing, institutional legitimacy, social cohesion, and environmental
sustainability.

Every major decision creates trade-offs. Policies can generate delayed
effects, unintended consequences, and feedback loops. The same policy
may produce different outcomes under different demographic, economic,
geographic, and institutional conditions.

### 4.2 Narrative principle

**The antagonist is not one person or faction. It is the set of tensions
that emerge within a civilization.**

Examples:

-   Industrial development creates employment but may increase
    pollution.
-   Commercial growth generates revenue but may intensify land
    speculation.
-   Public investment improves wellbeing but requires fiscal capacity.
-   Centralized authority can accelerate decisions but weaken
    accountability.
-   Migration can address labor shortages while increasing pressure on
    housing and services.
-   Economic growth can expand public resources while also creating new
    inequalities.

The player should face difficult choices rather than obvious moral
tests.

### 4.3 Five campaign eras

These eras are narrative reference points, not mandatory linear stages.
A city may experience a crisis early, recover, stagnate, or remain
resilient beyond the expected timeline.

#### Act I --- Foundation (Years 1--20)

**Theme:** Survival and cooperation.

Main developments:

-   Establish housing, food production, water, and sanitation.
-   Create initial employment and trade.
-   Control disease and mortality.
-   Build community trust.
-   Establish the first civic institutions.

Central question:

> What does a community need in order to survive?

#### Act II --- Expansion (Years 20--40)

**Theme:** Growth and specialization.

Main developments:

-   Industrialization and commercial expansion.
-   Investment and infrastructure development.
-   Population growth and migration.
-   Expansion of education and healthcare.
-   Formation of social and economic classes.

Central question:

> Does economic growth necessarily mean social progress?

#### Act III --- Inequality (Years 40--60)

**Theme:** Distribution and legitimacy.

Possible developments:

-   Wealth concentration.
-   Rising land and housing costs.
-   Unequal access to services and opportunity.
-   Competition among interest groups.
-   Concentration of political and economic influence.
-   Declining trust among parts of the population.

Central question:

> Who benefits from the prosperity that the city has created?

#### Act IV --- Crisis (Years 60--80)

**Theme:** Stress, conflict, and institutional capacity.

Possible developments:

-   Recession and unemployment.
-   Fiscal pressure and public-service deterioration.
-   Political instability.
-   Environmental and climate-related shocks.
-   Migration and demographic stress.
-   Institutional failure or reform.

Central question:

> Can the city repair the problems created by its own development?

#### Act V --- Legacy (Years 80--100)

**Theme:** Adaptation and intergenerational responsibility.

Possible developments:

-   Institutional reform.
-   Environmental restoration.
-   Investment in education and research.
-   More inclusive economic opportunity.
-   Infrastructure renewal.
-   Intergenerational transition.

Central question:

> What kind of world will the next generation inherit?

------------------------------------------------------------------------

## 5. Narrative Events and Player Decisions

Eudapolis should use systemic events rather than relying only on
scripted story chapters. Each event should be triggered by simulation
conditions, have identifiable causes, and produce effects through the
simulation rules.

### 5.1 Example event --- The Wealth Gap

**Event ID:** `wealth_gap_001`\
**Category:** Economic and social crisis\
**Illustrative context:** Year 47, population 250,000, rising wealth
inequality.

**Situation**

The city's GDP has grown rapidly, but a large share of newly created
wealth is concentrated among a small group. Housing costs have risen
beyond the reach of many households.

**Player choices**

**A. Encourage market expansion**

-   Potential benefits: investment, employment, business formation, and
    short-term output.
-   Potential risks: further wealth concentration, land speculation, and
    political capture.

**B. Introduce progressive taxation**

-   Potential benefits: additional public revenue and capacity to fund
    services.
-   Potential risks: opposition from affected groups, changes in
    investment incentives, and administrative costs.

**C. Invest in education and affordable housing**

-   Potential benefits: improved access to opportunity, housing
    affordability, and long-term productivity.
-   Potential risks: immediate fiscal costs, implementation delays, and
    uncertain short-term returns.

The simulation should calculate outcomes based on the city's actual
state. The event must not assign fixed rewards or penalties regardless
of context.

### 5.2 Suggested event library

  --------------------------------------------------------------------------
  Event ID                   Event title             Primary concepts
  -------------------------- ----------------------- -----------------------
  `greedy_investor`          The Greedy Investor     Human behavior,
                                                     economic power

  `corrupt_council`          The Corrupt Council     Power, accountability,
                                                     institutional decay

  `angry_population`         The Angry Population    Frustration, perceived
                                                     injustice, unrest

  `peripheral_rise`          The Empire's Periphery  Regional development,
                                                     shifting power

  `housing_crisis`           The Housing Crisis      Wealth concentration,
                                                     land economics

  `silent_majority`          The Silent Majority     Public opinion,
                                                     participation,
                                                     representation

  `aging_civilization`       The Aging Civilization  Demographic transition

  `last_river`               The Last River          Ecological pressure,
                                                     resource management

  `broken_social_contract`   The Broken Social       Trust, legitimacy,
                             Contract                governance

  `next_generation`          The Next Generation     Intergenerational
                                                     equity, legacy
  --------------------------------------------------------------------------

### 5.3 Event design requirements

Each event should define:

1.  A unique event identifier and category.
2.  Trigger conditions based on simulation state.
3.  A narrative description grounded in current conditions.
4.  Player choices and policy alternatives.
5.  Immediate effects.
6.  Delayed effects.
7.  Affected populations, organizations, and regions.
8.  Possible follow-up events.
9.  Reproducible calculation rules.
10. A record of the decision and resulting state changes.

Avoid deterministic morality scoring. The game should explain trade-offs
and consequences rather than label the player as good or bad.

------------------------------------------------------------------------

## 6. Simulation Architecture

The three conceptual layers should integrate with Eudapolis's existing
world, economy, demographics, geography, and environment systems. They
should not become three isolated simulation engines.

### 6.1 High-level architecture

``` text
WORLD STATE
  Weather · Demographics · Economics · Geography
                    |
                    v
        THREE INTERACTING MODEL LAYERS
  +----------------+----------------+----------------+
  | Human Behavior | Power Dynamics | Civilization   |
  |                |                | Dynamics       |
  +----------------+----------------+----------------+
                    |
                    v
       EVENT & SHOCK TRANSMISSION ENGINE
                    |
                    v
             SIMULATION RULES
                    |
                    v
             WORLD STATE UPDATE
                    |
                    v
               OUTCOMES
  Wealth · Wellbeing · Happiness · Resilience
                    |
                    +------ Feedback to next tick
```

### 6.2 Model dimensions

  -----------------------------------------------------------------------
  Model                               Candidate variables
  ----------------------------------- -----------------------------------
  Human Behavior                      Behavioral tendencies, trust, risk
                                      perception, cooperation,
                                      consumption preferences

  Power Dynamics                      Power concentration, political
                                      influence, institutional trust,
                                      corruption, accountability, media
                                      influence

  Civilization Dynamics               Institutional resilience, economic
                                      complexity, regional inequality,
                                      fiscal capacity, social cohesion

  Demographics                        Fertility, mortality, migration,
                                      aging, household structure

  Economy                             GDP, inflation, employment, debt,
                                      productivity, wealth distribution

  Environment                         Resource availability, pollution,
                                      land pressure, ecosystem condition,
                                      climate exposure
  -----------------------------------------------------------------------

These are candidate dimensions, not a requirement to add every variable
immediately. Each variable should have a clear definition, unit or
scale, update rule, data source or assumption, and documented
dependencies.

### 6.3 Agent responsibilities

**Behavioral Dynamics Agent**

-   Estimates how population groups may respond to economic, social, and
    environmental changes.
-   Models behavioral responses under different incentives and
    constraints.
-   Produces explainable estimates or scenarios.

**Power and Governance Agent**

-   Models interactions among government, businesses, institutions, and
    organized groups.
-   Evaluates influence, legitimacy, accountability, and potential
    institutional conflict.
-   Identifies governance risks and possible policy responses.

**Civilization Resilience Agent**

-   Evaluates exposure to systemic stress.
-   Identifies dependencies and vulnerabilities.
-   Estimates resilience, adaptation capacity, and recovery scenarios.

**Execution boundary:** Agents should propose estimates,
classifications, or scenario outputs. The deterministic simulation rules
engine should validate and apply state changes. Agents must not silently
mutate authoritative world state.

### 6.4 Reproducibility and auditability

Every simulation run should record, at minimum:

-   Simulation seed.
-   Ruleset version.
-   Model and agent versions.
-   Input world-state snapshot or reference.
-   Scenario configuration.
-   Events triggered.
-   Player decisions.
-   State changes and calculation outputs.

This allows players and developers to inspect why an outcome occurred
and reproduce a run when the same deterministic inputs and rules are
used.

------------------------------------------------------------------------

## 7. Knowledge and Research Progression

Knowledge should help players understand and manage the city, not merely
unlock buildings. Each knowledge branch should connect research,
practical decisions, and measurable simulation capabilities.

### 7.1 Knowledge Tree 01 --- Human Psychology

**Fields:**

-   Neuroscience.
-   Psychology.
-   Behavioral economics.
-   Ethics.
-   Social psychology.

**Possible unlocks:**

-   Behavioral research center.
-   Community counseling center.
-   Social research institute.
-   Public engagement programs.

**Gameplay value:** Better understanding of household decisions, social
behavior, trust, and collective responses.

### 7.2 Knowledge Tree 02 --- Political Philosophy and Governance

**Fields:**

-   Political science.
-   Governance.
-   Sociology.
-   Institutional economics.
-   Law and public administration.

**Possible unlocks:**

-   City council.
-   Court of justice.
-   Public administration institute.
-   Independent media center.
-   Accountability and audit institutions.

**Gameplay value:** Improved capacity to design, evaluate, and reform
institutions.

### 7.3 Knowledge Tree 03 --- Civilization Studies

**Fields:**

-   History.
-   Economics.
-   Demography.
-   Ecology.
-   Urban planning.
-   Complex systems.

**Possible unlocks:**

-   University.
-   Economic research institute.
-   Public policy institute.
-   Environmental research center.
-   Urban planning authority.

**Gameplay value:** Improved understanding of long-term development,
systemic risk, and resilience.

### 7.4 Research progression

Research should connect to three stages:

1.  **Observe:** Collect reliable data about the city.
2.  **Understand:** Identify patterns, causes, uncertainty, and
    trade-offs.
3.  **Intervene:** Apply policies, infrastructure, or institutional
    reforms and evaluate their effects.

Research should not guarantee perfect forecasts. Better knowledge should
reduce uncertainty or improve decision quality, not eliminate
complexity.

------------------------------------------------------------------------

## 8. Post-Game Experience --- The Autopsy of a Civilization

At the end of a campaign, Eudapolis should generate a report titled:

# The Autopsy of a Civilization

The report explains how and why the city reached its final state. It
should be an evidence-based narrative generated from simulation history,
not a generic victory or defeat screen.

### 8.1 Report sections

**1. Civilization timeline**

-   Major periods of growth and decline.
-   Key demographic and economic transitions.
-   Major policy changes and shocks.

**2. Prosperity analysis**

-   GDP and productivity trends.
-   Employment and income.
-   Wealth distribution.
-   Infrastructure and public-service capacity.

**3. Human wellbeing**

-   Health and life expectancy.
-   Education and opportunity.
-   Housing affordability.
-   Happiness and quality of life.
-   Social cohesion and trust.

**4. Power and institutions**

-   Concentration of influence.
-   Institutional legitimacy.
-   Accountability and corruption.
-   Political stability.
-   Role of organizations and interest groups.

**5. Crisis analysis**

-   Earliest warning signals.
-   Critical decisions and turning points.
-   Major causal chains.
-   Unresolved structural vulnerabilities.
-   Events that accelerated or mitigated the crisis.

**6. Counterfactual scenarios**

Where the simulation supports it, compare the actual run with
alternative runs that change one or more decisions. Clearly label these
as simulated counterfactuals, not historical facts.

**7. Intergenerational legacy**

-   Resources inherited by the next generation.
-   Environmental condition.
-   Public debt and infrastructure liabilities.
-   Educational and institutional capacity.
-   Remaining opportunities and risks.

### 8.2 Core report question

> Why did this civilization become what it became?

The player should leave with an understanding of the causes, trade-offs,
and feedback loops behind the final outcome.

------------------------------------------------------------------------

## 9. Core Design Principles

1.  **Emergence over scripting:** Large outcomes should arise from
    interacting systems, not only predetermined story events.
2.  **Multiple causes:** Avoid single-variable explanations for complex
    outcomes such as collapse, prosperity, or unrest.
3.  **Trade-offs over moral labels:** Policies should have
    context-dependent benefits, costs, and distributional effects.
4.  **Human behavior is contextual:** Do not treat behavioral tendencies
    as fixed moral identities.
5.  **Power is multidimensional:** Political, economic, cultural,
    religious, coercive, organizational, and knowledge power should be
    distinguishable.
6.  **Institutions matter:** Institutions mediate the effects of
    individual behavior and collective incentives.
7.  **Growth is not wellbeing:** Economic output should not be used as
    the sole measure of success.
8.  **Adaptation is possible:** Reform, learning, and institutional
    renewal must remain viable paths.
9.  **Uncertainty is real:** Forecasts and agent outputs should
    communicate confidence and limitations.
10. **Reproducibility matters:** Every important outcome should be
    traceable to inputs, rules, events, and decisions.

------------------------------------------------------------------------

## 10. Development Roadmap

Prioritize the smallest set of systems that can create meaningful,
testable interactions.

  -----------------------------------------------------------------------
  Priority                Module                  Initial deliverable
  ----------------------- ----------------------- -----------------------
  P0                      Human Behavior Model    Behavioral dimensions,
                                                  group-level tendencies,
                                                  response rules

  P0                      Power Dynamics Model    Power structures,
                                                  influence,
                                                  institutional
                                                  legitimacy

  P0                      Civilization Dynamics   Growth, inequality,
                                                  crisis, adaptation,
                                                  resilience

  P0                      Causal event framework  Trigger rules, effects,
                                                  delayed consequences,
                                                  event history

  P1                      Historical event        Initial set of systemic
                          library                 events and causal
                                                  chains

  P1                      Century campaign        100-year scenario
                                                  configuration and
                                                  narrative milestones

  P1                      Civilization report     Timeline, causal
                                                  analysis, key
                                                  indicators

  P2                      Knowledge tree          Research progression
                                                  and unlock system

  P2                      Counterfactual analysis Comparable scenario
                                                  runs and decision
                                                  analysis

  P2                      Civilization explorer   Historical timeline,
                                                  regional comparison,
                                                  institutional history
  -----------------------------------------------------------------------

### Suggested implementation sequence

**Phase 1 --- Define the model**

-   Define variable names, meanings, units, scales, and ownership.
-   Identify existing Eudapolis variables that already cover the
    proposed dimensions.
-   Avoid duplicate or overlapping indicators.
-   Specify causal relationships and update order.

**Phase 2 --- Implement core rules**

-   Implement behavioral response rules.
-   Implement power and institutional calculations.
-   Implement civilization resilience and lifecycle indicators.
-   Integrate with existing economy and demographics systems.

**Phase 3 --- Validate the simulation**

-   Test baseline, growth, inequality, recession, and recovery
    scenarios.
-   Check that outcomes are plausible and not predetermined.
-   Test sensitivity to assumptions and random seeds.
-   Verify reproducibility and state-transition logs.

**Phase 4 --- Add narrative events**

-   Implement event triggers and player decisions.
-   Connect immediate and delayed consequences to simulation rules.
-   Record event histories for reporting.

**Phase 5 --- Deliver player-facing storytelling**

-   Add campaign milestones.
-   Add contextual event descriptions.
-   Generate the civilization timeline and post-game analysis.
-   Introduce knowledge progression.

------------------------------------------------------------------------

## 11. Success Criteria

The feature should be considered successful when:

-   A city can develop in multiple plausible directions from different
    initial conditions.
-   Economic growth does not automatically cause inequality or collapse.
-   Behavioral tendencies influence outcomes without becoming simplistic
    moral scores.
-   Power structures can produce both coordination and institutional
    risk.
-   Institutions can mitigate or amplify social and economic pressures.
-   Crises emerge from traceable combinations of conditions and events.
-   Reform and recovery are possible when supported by the simulation
    state.
-   The post-game report can explain major outcomes using recorded
    evidence.
-   Identical deterministic inputs and rules can reproduce the same run.

------------------------------------------------------------------------

## 12. Final Narrative Statement

> A civilization is a reflection of human nature.
>
> We build cities. Our desires build societies. Our institutions
> determine their future.
>
> A civilization does not collapse merely because it runs out of
> buildings, money, or resources. It can also fail when people lose
> trust, when power becomes unaccountable, when institutions stop
> adapting, and when prosperity no longer serves the society that
> created it.
>
> But decline is not inevitable. People can learn, cooperate, reform
> institutions, and choose a different future.
>
> **EUDAPOLIS --- Civilization Simulation**

------------------------------------------------------------------------

## 13. Reference Books

1.  Peter Heather and John Rapley --- *Why Empires Fall: Rome, America,
    and the Future of the West*.
2.  Guy Leschziner --- *Seven Deadly Sins: The Biology of Being Human*.
3.  Bertrand Russell --- *Power: A New Social Analysis*.

These works provide intellectual inspiration. Their arguments should be
interpreted in context and translated into testable simulation
hypotheses rather than treated as universal laws.
