# ElevenLabs sound effects configuration

Core integration should add an empty `ELEVENLABS_SFX_MODEL=` beside the ElevenLabs key in `.env.fork.example`. The operator selected ElevenLabs Sound Effects v3 for this phase and will configure its API model ID in the worktree environment. The audio tool submits to the direct ElevenLabs API using backend `api`. Character voices will be selected during the dialogue phase.

For each cue supply `prompt`, a new MP3 `output_path`, and a positive `quoted_cost_usd` for the current account. Set `budget_usd` to the approved spending cap for the cue. FilmTasks also reserves the quote against the project budget. The synchronous response includes audio and may report billed characters. Use account billing data to reconcile USD when the actual charge is known.

The response completes in the original POST. After an ambiguous timeout, leave the take pending for reconciliation. Reopening the same take through FilmTasks prevents a second paid POST. A completed take reuses the existing MP3.

[ElevenLabs API contract](https://elevenlabs.io/docs/api-reference/text-to-sound-effects/convert)
