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

Read the output in shot order. Each `storyboard` panel contains a frame prompt and reference paths including the on-camera identities. Use these panels directly as the offline rough board. When images are approved for purchase, submit the panel through the APIMart film take workflow with its pinned route, budget, shot ID and references. Attach the chosen image and take in the production ledger. Review the rough sequence for axis reversals, unreadable action, pacing and missing speaker coverage before the executive producer records the checkpoint.
