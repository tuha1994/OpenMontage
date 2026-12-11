# Register the shotlist stage

Core should add the shotlist stage after bible using `skills/pipelines/ai-film/shotlist-director.md`. Supply the selected screenplay scenes, approved character identities, world/look bibles and verified model duration limit. Call `film_shot_list` with the director's ordered breakdown. Its output is `film_shot_list`, validated by `schemas/artifacts/film_shot_list.schema.json`. Pass shots in order to voice, previs and frames. Each shot carries stable scene and shot IDs, versioned cast, location, look, character and dialogue IDs. Match dialogue windows by ID. Voice rechecks duration limits after recording.

Include the shot list in the two-scene contract test once the stage is registered. Check registry discovery, director and schema resolution, continuity references against the bibles and downstream consumption of the same IDs. Require storyboard review before spending the image budget.
