# Film executive producer

Select the `ai-film` pipeline and start with its research director. Follow `pipeline_defs/ai-film.yaml` in order. Resume at the first unfinished stage and read its required inputs from the latest completed checkpoints. Use the host research tools to verify references during research.

Present Pitch at the `proposal` checkpoint. Use the cinematic proposal director for runtime selection and the film pitch director for the story, sample and budget by act. Present one package for approval and save `film_pitch`, `proposal_packet` and `decision_log` together. Record the same selected runtime in all three. Pass the saved proposal packet to compose.

Read the approved pitch, decision log and budget. For every shot retain sequence, scene, shot and take IDs. Record the input versions used by each shot. Lock timing after voice approval. Update only affected shots when a dependency changes, then assemble the sequence from current approved takes.

Use tools.fork._common.checkpoints.write_film_checkpoint for every film checkpoint. Pass the declared outputs and the actual human approval at the gate. Do not advance after a missing output, invalid schema or validation failure.

Record tool, host, provider, backend and model before requesting a take. Use the film task ledger with the approved budget policy. A provider submission with unknown outcome requires reconciliation. Resume polling or downloading an existing task by ID. Before rendering, project the approved takes and their decisions into Backlot artifacts, use the approved render_runtime and review both picture and sound.

## Pitch and timing

Record the approved runtime and renderer family as separate `render_runtime_selection` and `renderer_family_selection` entries in the project decision log. Preserve these entries throughout production. Use the budget and sample target the producer approved at pitch.

At previs, use the approved shot order and each shot's planned duration to build provisional timing for `film_previs`. Each timing row contains the scene and shot IDs, cumulative start in seconds and planned duration. Record the camera plan and project-relative animatic file references in `scene_plan.metadata`. Scene intervals span their shots. At voice, replace the provisional timing with `film_dialogue.shots` from the selected recordings. Run previs with the locked timing, retain reviewed camera choices and update the scene intervals and animatic references. Obtain approval on the updated picture and dialogue together before keyframes.

## From shoot to picture lock

Shoot records each completed candidate in the asset manifest using its take ID, scene ID, project-relative file and source tool. Track pending provider tasks in the project ledger. At dailies, call `film_dailies` after take approval and use `tools.fork._common.board.board_artifacts` to publish the script, scene plan, selected assets and take decisions. Merge those decisions by decision ID into the cumulative log. The cut director publishes the versioned fine edit and records explicit approval of its edit version. Pass that exact edit to sound and approve the final mix before finish.

## Compose and delivery

Finish prepares the selected media, LUT, grain and upscale choices against the look bible. Record the recipe and the approved edit version in the decision log. A change to edit media requires a newly approved edit and matching mix.

Compose is the single master render. Follow the cinematic runtime instructions through `tools.fork.finish.master.compose_master`, using the approved inputs prepared by the finish director. Supply the approved pitch runtime and renderer family in the composer's proposal inputs, the selected asset manifest, project root, versioned edit, matching sound plan and fresh master directory. Record the returned render report. The technical receipt from rendering and the final human QC decision serve separate checkpoints.

At QC, inspect the encoded master and record the review against its hash and render report. A revise or fail decision returns to the responsible director. Deliver the exact passing version to a new release directory, verify its checksum manifest and write the local export path in the publish log. External publication and each paid derivative require the producer's approval for that destination or expense.
