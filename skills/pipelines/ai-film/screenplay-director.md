# Screenplay director

Use the approved pitch and film_beats to write the editable Fountain master. Mark acts with #, sequences with ##, and every scene with a persistent number such as #12#. Add an = synopsis naming the hook. Use a leading dot on Vietnamese headings and @ on character cues. Record V.O., O.S., simultaneous speech and parenthetical acting directions at the cue. The shot list owns the camera plan.

Mark a visible silent character in action with [[char: bao]]. Pin character and dialogue IDs on cues with [[char: linh]] and [[line: greeting]]. Keep these IDs when editing. Link scenes with [[scene: 12]] and keep discarded material in Fountain boneyards.

Run fountain_to_screenplay with fountain and, for revisions, previous_fountain. Fix import diagnostics before writing film_screenplay. Validate the artifact against schemas/artifacts/film_screenplay.schema.json. The tool reports changed_scene_ids including removed scenes. Pass these IDs and revised dialogue IDs to the shot ledger so only dependent timing, audio and takes require review.
