# Film shot list director

Work one approved sequence at a time. Read its numbered screenplay scenes, character, world and look bibles, and the current retention beats. For each shot record its dramatic purpose in the action or framing description. Retain the screenplay scene number as `scene_id`. Assign a persistent `shot_id` before editing coverage.

## Build coverage

Call the local tool `film_shot_list` with the selected screenplay scenes, approved character bible, ordered `breakdown` and the duration ceiling from the approved video model profile. Each draft needs the IDs of its scene, shot, location and look, its duration in seconds, and the on-camera character IDs. Select location and look IDs from the approved bibles. In `axis`, describe the action line, camera side and screen direction. Review adjacent panels for eyeline and movement continuity. If the line must change, show the crossing or insert a neutral frame.

Write five concrete fields in `aspects`: subject, subject_motion, scene, spatial_framing and camera. Name the lens/framing and camera movement, give one main action per shot, and identify background plates or props in `reference_paths`. Tag all applicable features from the table. When several apply, the tool selects the more demanding route, with transitions handled separately.

| Feature | Difficulty | Coverage |
|---|---|---|
| static_dialogue | D1 | Repeat identity references across reverse angles. Send approved on-screen dialogue and the face reference to Dreamina Canvas M2V. |
| simple_motion | D2 | Plan start and end poses and preserve screen direction. |
| complex_camera | D3 | Block the dolly, crane or tracking move in previs. |
| ensemble_action | D4 | Isolate the interaction, plan alternate takes and a match cut. |
| crowd_vfx | D5 | Separate crowd, character and effects plates for compositing. |
| transition | T | Match outgoing and incoming frame composition or movement. |

Place each screenplay dialogue ID once, using `dialogue` entries with `start_seconds` and `end_seconds` relative to the draft shot. Include V.O. and O.S. IDs for timing. Simultaneous cues may overlap. With no recording yet, estimate timings for the animatic and mark them provisional in the production notes. Voice locks timings from the approved audio. Revise the breakdown if an indivisible cue exceeds the model limit. The planner splits long shots at whole-cue boundaries and emits the source shot ID on every part.

## Review the storyboard

### Plan timed coverage

For production, group the complete dramatic action into one draft shot. A change in gaze, a pause or a planned change of angle can be one beat in that take. Pin the verified model alias, backend, generation mode and supported whole-second durations in the tool input `generation_profile`. Set `max_duration_seconds` to the largest supported duration. Obtain capabilities for the selected route before planning.

For a 12-second station shot, supply the following `beats` in the draft. The times are relative to the start of the draft. Place any dialogue IDs and their windows in the existing `dialogue` field.

```json
[
  {"start_seconds": 0, "end_seconds": 4, "action": "Linh walks down the platform pulling her suitcase.", "camera": "Medium tracking shot, moving backwards."},
  {"start_seconds": 4, "end_seconds": 6, "action": "Her phone rings. She stops as the suitcase rolls to a halt.", "camera": "Hold the same angle."},
  {"start_seconds": 6, "end_seconds": 10, "action": "She answers while watching the train.", "camera": "Cut to a close-up."},
  {"start_seconds": 10, "end_seconds": 12, "action": "She lowers the phone and turns toward the closing door.", "camera": "Hold the close-up through the turn."}
]
```

The first beat begins at zero. Each beat ends where the next begins, and the final beat ends at the shot duration. The planner emits a single shot when the sequence fits. For longer action it splits at the last beat boundary within the ceiling that leaves dialogue intact. Each part uses local times starting at zero. Voice locks actual line timings and shoot selects a supported generation duration for the entire take. If no legal split exists, revise the dramatic action or dialogue before submission.

Read the output in shot order. Each `storyboard` panel contains a frame prompt and reference paths including the on-camera identities. Use these panels directly as the offline rough board. When images are approved for purchase, submit the panel through the APIMart film take workflow with its pinned route, budget, shot ID and references. Attach the chosen image and take in the production ledger. Review the rough sequence for axis reversals, unreadable action, pacing and missing speaker coverage before the executive producer records the checkpoint.
