# Cut director

Call `film_cut` with `project_dir`, the current `film_takes` export, `film_pitch`, `decision_log`, the stage and ordered selections. The latest approved render_runtime_selection must match the pitch. Include the approved renderer_family_selection in decision_log for compose. For upstream proposal-based projects, pass the approved `proposal_packet`. If supplying both, their runtimes must agree.

Start an assembly with every approved shot. A selection requires `shot_id` and a pacing group (`action`, `dialogue` or `suspense`). Add unique `cut_id` values when reusing a take. The tool probes the local source. Use `in_seconds` and `out_seconds` to select an interval from the longer generated shot. Omit them for the full source. An atelier production also supplies the approved `bespoke` composition entry.

Screen the assembly, then pass it as `previous` for the rough cut. Refine order and timing, then pass the rough cut as `previous` for the fine cut. Use an incoming `join` such as `{"type":"J","duration_seconds":0.4}` to hear incoming dialogue early, `{"type":"L","duration_seconds":0.4}` to carry outgoing dialogue across the picture change, or `{"type":"match","reason":"matching hand movement"}`. Audition both sides for clipped words. A changed selection or revision from dailies needs a fresh assembly.

Mark changes in action, sound or information within a take using ordered source-local `change_points_seconds`. Record an intentional sustained beat in `hold_reason`. Inspect mean screen duration by scene and pacing group against action 1.5–3.5 s, dialogue 3–7 s and suspense 4–10 s. Inspect unexplained intervals over 8 s. These warnings guide human review of emotion, continuity and retention. Keep full take generation lengths and internal story beats independent of editorial pacing.

Save the fine edit as `edit_decisions`. Record the director's decision against `metadata.edit_version` before publishing it for sound and finish. Each cut references project-relative media. Source in/out and timeline start/end are seconds. Use timeline audio in/out and start/end for split edits. A revised picture lock requires a new mix for its edit version.
