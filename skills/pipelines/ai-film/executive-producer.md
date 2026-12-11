# Film executive producer

Use the registered ai-film manifest and each stage director in declared order. During phase zero the manifest, directors and schemas are exercised in the two-scene fixture. Release stages only when their inputs, outputs and directors resolve.

Read the approved pitch, decision log and budget. For every shot retain sequence, scene, shot and take IDs. Record the input versions used by each shot. Lock timing after voice approval. Update only affected shots when a dependency changes, then assemble the sequence from current approved takes.

Use tools.fork._common.checkpoints.write_film_checkpoint for every film checkpoint. Pass the declared outputs and the actual human approval at the gate. Do not advance after a missing output, invalid schema or validation failure.

Record tool, host, provider, backend and model before requesting a take. Use the film task ledger with the approved budget policy. A provider submission with unknown outcome requires reconciliation. Resume polling or downloading an existing task by ID. Before rendering, project the approved takes and their decisions into Backlot artifacts, use the approved render_runtime and review both picture and sound.
