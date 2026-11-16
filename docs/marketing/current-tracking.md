# Current Eudapolis Tracking

This document inventories tracking that is implemented in the current frontend.
It is a record of actual event calls, not the proposed event taxonomy in
[the tracking specification](01-event-tracking-specification.md). The source of
truth for event names, payloads, consent, and marketing qualification is
[`public/analytics.js`](../../public/analytics.js). The game reports activities
from [`public/app.js`](../../public/app.js) through that analytics API.

## Marketing Flow

This describes the current player journey. It is not a fully instrumented marketing funnel, and it does not imply that automated LEO CDP campaigns are live.

1. **Discovery:** Visitors arrive through search engines, social media, video platforms, or other websites. After analytics consent, Google Analytics records page views, while LEO CDP captures page views with the page title, URL, and available UTM parameters.

2. **Guest Play:** Visitors can explore Eudapolis without creating an account. The app tracks learning activities, city-building actions, and simulation activity, subject to analytics consent.

3. **Account Registration and Saved Progress:** Visitors can sign in or register to link their activity and saved progress to a player account. Successful local and Google account actions emit `account_authenticated`; the event includes the provider, action, and a contact-completeness flag, not contact values. Google actions also emit `google_login_succeeded`. This is an account milestone, not a purchase conversion.

4. **Ongoing Engagement:** Lesson completion, building unlocks, simulation runs, and session activity help measure continued engagement. Events are sent to Google Analytics or LEO CDP only after the required analytics consent. Automated follow-up campaigns are not included in the currently verified implementation.

## Success KPI

**Primary KPI: Activated Player**

A guest player counts as an **Activated Player** when the same player meets all three conditions:

- **Account:** Registers or signs in with all required contact information completed.
- **Learning Progress:** Unlocks at least **5 buildings**.
- **Simulation Engagement:** Runs at least **3 simulations**.

**Activation Rate** = Activated Players ÷ Total Guest Players × 100%

The KPI measures whether visitors move beyond guest exploration to become identifiable players who actively learn, build, and experiment with their cities.

The current tracking does not provide a complete acquisition-to-retention
funnel: it has no dedicated `account_created` event, does not distinguish a
first-time Google registration from sign-in, and does not record first-city
creation or purchases.

## Consent and data flow

Analytics events are created and dispatched by `createAnalytics()` in
[`public/analytics.js`](../../public/analytics.js). `public/app.js` reports
game activities through the analytics event API and supplies profile/progress
context for marketing qualification.
The common event envelope is:

| Field | Meaning |
|---|---|
| `event_name` | Event name from the catalog below. |
| `user_id` | Eudapolis-generated anonymous ID; `null` until analytics consent is granted. |
| `session_id` | Eudapolis-generated ID for the current browser tab. |
| `timestamp` | Event creation time in ISO 8601 format. |
| `attempt_no` | Current quiz or simulation attempt number; starts at 1. |
| `age_group` | Selected age band, or `unknown`. |
| Event properties | Event-specific fields listed below. |

Events are not sent to analytics providers until the player explicitly grants
analytics consent. Consent can be withdrawn from account preferences. The
providers load only after consent; Google Analytics is configured with ad
storage and ad personalization denied.

There are two optional destinations:

1. **Google Analytics and LEO CDP:** receive the event name and filtered event
   properties after analytics consent. The built-in providers do not receive
   `user_id`, `session_id`, `timestamp`, or `age_group`.
2. **Host progress storage:** receives the full event envelope only when both
   analytics consent and host progress-storage consent are enabled. Events are
   buffered in memory, written in batches, and retried after a failed write if
   both consents are still active. The in-memory batch is capped at 500 events;
   adding another event at capacity drops the oldest one.

The internal event recorder may construct an event before consent, but it does
not dispatch it to providers or queue it for host storage. When analytics debug
mode is enabled, the event is also written to the browser console; it is
disabled by the current generated config.

## Implemented event catalog

The tables list the app-side event payloads before provider filtering. Some
properties are stored only in optional host batches, as described below.
All lesson-related events include the stable `lesson_id`, `lesson_title`,
`difficulty`, and `primary_media_url` fields; `primary_media_url` may be null.
`source_lesson` is also a stable lesson ID. `q_index` and `option_index` remain
zero-based client array indexes. No note text or quiz answer text is included
in the events below. Lesson metadata is sent as flat event properties rather
than a nested `event_data` object so the built-in provider filters can forward
the scalar fields.

### Session and learning engagement

| Event | When it is emitted | Event properties |
|---|---|---|
| `session_start` | App session tracking starts. | `device` (`mobile`, `tablet`, or `desktop`); `theme` (`light` or `dark`). |
| `page_hidden` | The document becomes hidden. | None. |
| `page_visible` | The document becomes visible. | None. |
| `session_end` | The page is hidden/unloaded, at most once per app instance. | `duration_s`. |
| `guest_player_started` | A guest profile is active when the game is ready and analytics consent is granted. | None. |
| `lesson_opened` | A lesson is opened, including reopening it after returning to the tab. | `lesson_id`, `subject`, `is_reopen`. |
| `lesson_closed` | The open lesson is closed or the page becomes hidden/unloaded. | `lesson_id`, `dwell_s`. |
| `test_started` | The player starts a lesson quiz. | `lesson_id`, `notes_count`. |
| `question_viewed` | A quiz question is shown as a new question, not on every UI redraw. | `lesson_id`, `q_index`. |
| `answer_selected` | The answer result is received for a submitted choice. | `lesson_id`, `q_index`, `option_index`, `points`, `is_best` (the correctness flag), `time_to_answer_s`. |
| `test_completed` | The final quiz question is completed. | `lesson_id`, `score`, `max_score` (6), `duration_s`. |
| `energy_earned` | Quiz completion awards energy. | `amount`, `source_lesson`. The amount is the improvement over the saved best score, or zero. |
| `building_unlocked` | A qualifying quiz unlocks a building; one event is emitted per building. | `building`, `lesson_id`, `mastery` (score divided by 6). |
| `note_saved` | A lesson note is saved. | `lesson_id`, `char_count`, `note_count`. Note contents are not tracked. |

### City and building actions

| Event | When it is emitted | Event properties |
|---|---|---|
| `city_metrics_changed` | The client refreshes metrics after a successful city edit. | `homes`, `pop`, `wellbeing`, `wealth`, `happiness`, `building_counts` (map of building type to count). |
| `city_edited_after_run` | A building is successfully placed or removed after a simulation has completed. | `changes_count` since the last completed run. |
| `natural_area_selected` | A protected natural-area tile is selected. | `type`. |
| `building_selected` | A building is selected as the placement tool. | `type`. |
| `building_placed` | A building is successfully placed. | `type`, `x`, `y`, `cost`, `mastery_multiplier`. |
| `building_removed` | A building is successfully removed. | `type`, `x`, `y`, `refund`. |
| `energy_spent` | Energy is charged for a successful placement. | `amount`, `building`. |
| `energy_refunded` | Energy is refunded for a successful removal. | `amount`, `building`. |
| `energy_insufficient` | The selected building costs more than the available energy. | `building`, `balance`. |
| `placement_rejected` | A placement fails a city or terrain rule. | `reason`; `building` is present for some reasons. Reasons: `footprint_out_of_bounds`, `tile_taken`, `protected_nature`, `street_lighting_requires_road`, `road_reserved`, `footprint_crosses_road`, `footprint_crosses_river`, `waterfront_requires_riverbank`, `wrong_terrain`, `no_energy`. |

### Simulation

| Event | When it is emitted | Event properties |
|---|---|---|
| `simulation_started` | The simulation returns a valid timeline. | `city_snapshot` (same shape as `city_metrics_changed`), `energy_left`, `lessons_completed`, `rule_id`. |
| `simulation_event_triggered` | A simulation timeline stage contains an event. | `event`, `outcome`. |
| `simulation_stage_completed` | Each displayed timeline stage completes. | `year`, `wellbeing`, `wealth`, `happiness`, `resilience`. |
| `simulation_completed` | The final timeline stage is reached. | `outcome`, `collapse_year` (or `null`), `weakest_index`, `final_scores` (`wellbeing`, `wealth`, `happiness`, `resilience`), `score`. |
| `simulation_rerun` | A simulation completes after the first successful attempt. | `attempt_no`, `score_delta` from the previous completed run. |

### Authentication

| Event | When it is emitted | Event properties |
|---|---|---|
| `account_authenticated` | Local or Google authentication or account linking succeeds. | `provider` (`local` or `google`), `action` (`register`, `sign_in`, or `link`), `contact_info_complete`. Google registration and returning sign-in are not distinguished. |
| `google_login_succeeded` | Google sign-in or account linking succeeds. | `provider` (`google`). |

Authentication failures do not emit analytics events. Contact values and
account identifiers are not included in provider event properties.

### Marketing activation

| Event | When it is emitted | Event properties |
|---|---|---|
| `player_activated` | A consented guest visitor authenticates with a name and email, unlocks at least five distinct building types, and has at least three simulation runs. | `contact_info_complete`, `unlocked_building_count`, `simulation_run_count`. |

## Provider-generated tracking

Provider page views are separate from the application event catalog above:

- **Google Analytics** sends its configured page view when the tag is initialized
  after consent (`send_page_view: true`).
- **LEO CDP** calls `LeoObserver.recordEventPageView()` when its proxy becomes
  ready after consent. It receives the page title and URL plus the standard
  `utm_source`, `utm_medium`, `utm_campaign`, `utm_term`, and `utm_content`
  query parameters when present (each UTM value is limited to 100 characters).
  LEO may also append its anonymous visitor ID as `leosyn` on outbound links
  while consent is active; the client restores the original links when consent
  is withdrawn.

## Third-party event property filtering

Google Analytics and LEO share the same property filter in
[`public/analytics-providers.js`](../../public/analytics-providers.js):

- Property names are converted from camelCase to snake_case and must start
  with a letter; names are limited to 40 characters.
- Only strings, finite numbers, and booleans are allowed. Strings are truncated
  to 100 characters; booleans are converted to `0` or `1`.
- Nested objects and arrays are dropped. For example, `city_snapshot`,
  `building_counts`, and `final_scores` are present in the app-side events and
  optional host batches, but are not forwarded to Google Analytics or LEO CDP.
- At most 25 distinct properties are sent per event.
- Identity, contact, credential, and timing fields are excluded, including
  account/user/session IDs, names, email, age group, address, phone, IP address,
  tokens, `timestamp`, and `event_name`. The event name is sent separately.

## Source of truth

- [`public/app.js`](../../public/app.js): game interactions and progress values reported to analytics.
- [`public/analytics.js`](../../public/analytics.js): event names and payloads, consent, session/lesson lifecycle, marketing qualification, batching, and provider dispatch.
- [`public/analytics-consent.js`](../../public/analytics-consent.js): consent prompt and account-preference UI binding.
- [`public/analytics-providers.js`](../../public/analytics-providers.js): Google Analytics and LEO CDP payload filtering and page-view behavior.
- [`public/index.html`](../../public/index.html): player-facing consent and data-sharing explanation.
- [`01-event-tracking-specification.md`](01-event-tracking-specification.md): planned/marketing event specification; it is not the inventory of currently implemented events.