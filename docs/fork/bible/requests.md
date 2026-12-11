# Register the bible stage

Core should register the bible stage after screenplay and before shotlist, using skills/pipelines/ai-film/bible-director.md. Read film_screenplay and the approved pitch. Publish film_character_bible, film_world_bible and film_look_bible using their matching schemas under schemas/artifacts/. Require human approval of the identity references. The continuity functions are local Python helpers; no paid operation is part of validation.

Board passes character_ids, identity_versions (character ID to approved version), location_id and look_id on each shot. Shoot verifies these pins and the reference files with shot_continuity before sending media to the provider.
