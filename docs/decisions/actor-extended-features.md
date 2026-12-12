# The actor lane's extended features

- **Date:** 2026-12-12.
- **Design ref:** p.13 (passive signals on the extended schema), p.14 (fairness guardrails), p.32 (exact feature list left to the builder).
- **Decided by:** the builder, within PLAN 3.1. Model B (PLAN 3.2) will train on `BASE_FEATURES + EXTENDED_FEATURES`.
- **Code:** `engine/actor_features.py` (`EXTENDED_FEATURES`, `extended_features`, `extended_events`, `grid_click_alignment`, `feature_vector(..., EXTENDED_FEATURES)`); tests `engine/tests/test_actor_features.py`.

## What goes in

Only behavioural slices of `page_view`, `api_call` (method only, to detect `POST` page reloads), `click`, `mouse_move`, `scroll`, `input_change` (source and length only, never `value`), and `keystroke` (`extended_events`). Every identity, session, customer, payee, mandate, device-hash, network-hash, `prefill`, and `input_change.value` field is stripped before feature extraction (invariant 7).

Each event is tagged with a `load_id` that increments on `page_view` and `POST api_call` so page reloads reset the visible viewport and never connect separate pointer paths. Base-only logs (`to_base()`) return `None` for all 11 extended features (invariant 3).

## The 11 extended features

| Group (design p.13) | Features | Definitions and design choices |
|---|---|---|
| Published strong pair | `mouse_samples_per_s`; `teleport_click_share` | `mouse_samples_per_s`: total pointer samples over session duration (`max(span_ms, 1000) / 1000`), whenever extended browser telemetry exists (`None` for plain HTTP or base-only logs). `teleport_click_share`: share of pointer clicks (excluding keyboard `Enter`/`Space` clicks where `x == 0` and target `x > 0`) that jumped `>= 100 px` or landed from a single synthetic `mousemove` at the click spot with no prior gradual approach. |
| Pointer kinematics & target aim | `mouse_path_curvature_rad_per_px`; `mouse_jerk_median_px_s3`; `fitts_movement_ms_per_bit`; `click_offset_from_center` | Curvature and jerk are computed inside continuous strokes (points separated by `<= 500 ms` within a page load) using aligned midpoint velocity and acceleration timestamps. Fitts speed is computed only on non-teleport pointer clicks with a continuous approach stroke, using the chord width `min(W/\|cos\|, H/\|sin\|)` along the approach vector. Click offset excludes keyboard `Enter`/`Space` clicks. |
| Values with no keystrokes vs autofill | `input_without_keystrokes_share`; `autofill_input_share`; `programmatic_input_share`; `pasted_input_share` | Computed **per field** (`(load_id, page, element_id)` with `length > 0`, ignoring `length == 0` field clears), combining `input_change`, `keystroke`, and `click` events. Fields with `keystrokes > 0` and `"typed"` matching final length count as typed (preventing `browser-use`'s blur `programmatic` events from misreporting). Clicked `<select>` changes (`source == "typed"`, 0 keystrokes) are excluded. Unflagged click-triggered bursts (`>= 2` fields within `50 ms` inside `500 ms` of clicking one of them) count as `autofill`; bot `programmatic` fills without clicks stay `programmatic`. `input_without_keystrokes_share` excludes `autofill` (matching `VALUES_WITHOUT_TYPING`). |
| Unscrolled targets | `unscrolled_target_click_share` | `telemetry.js` attaches `client.viewport_height` to the first browser event on a page load, never to `page_view`. Initial `[0, vh]` is therefore seeded per `load_id` from any event carrying `viewport_height` (or `scroll.viewport_height`), merged with subsequent `scroll` intervals, and checked against pointer clicks with a valid target box. |

## The grid-click hypothesis

- **Non-vision train + validation check:** On the 299 real train/validation sessions with pointer clicks (excluding keyboard `(0, scrollY)` `Enter` submits, which previously inflated human 10 px alignment to 15.1%), 10 px CSS grid alignment was 1.51% for humans (near 1% uniform chance) and 0.00% for both scripted bots and non-vision LLM agents (AUC 0.433).
- **Why not a Model B feature yet:** Vision agents (`midscene` + `qwen3-vl`, which maps `[0, 1000]` normalized bounding boxes via `normalizedBy: 1000`) are held out in the test split. Training a tree feature on non-vision data where humans sit at 1.5% and non-vision bots sit at 0.0% would risk learning the inverse direction.
- **Reserved for Gate 3:** `grid_click_alignment()` in `engine/actor_features.py` computes both `css_grid_10_share` and `norm1000_grid_10_share` (using active scroll offset and viewport dimensions) on pointer clicks so the hypothesis can be tested once on the held-out test split at Gate 3 (PLAN 4.5–4.6) without inspecting test data early.
