# Sound stage integration

Core should wire the sound stage after fine edit and before finish, with sound-director.md as its director and film_sound_plan as its output. The director needs edit_decisions, film_dialogue, project-relative selected SFX/score assets, and an output path for the mix. FilmTasks handles budget reservation, submission and reconciliation for paid requests. Local mastering uses film_sound_mix.

Persist film_sound_plan.json at the project root. Finish must check the approved status and review, edit_version, edit_sha256, duration_seconds, and mix.sha256 before consuming the release mix. The edit digest uses SHA-256 of UTF-8 JSON with sorted keys, no extra whitespace, and unescaped Unicode. Changing the cut, its audio windows or selected assets requires a fresh mix and review.
