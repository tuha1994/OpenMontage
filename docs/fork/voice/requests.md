# Voice stage integration

Core should register stage `voice` after the approved board and before the timing-dependent keyframes and shoot stages. Use `pipelines/ai-film/voice-director`, enable `elevenlabs_tts` and `film_dialogue_timing`, consume `film_screenplay`, `film_character_bible`, and `film_shot_list`, and produce `film_dialogue` with human approval of cast, performance and animatic timing. The EP persists the artifact with the shared film checkpoint after review.

Pass the three artifacts as `screenplay`, `bible` and `board`. Supply `project_dir`, a `casting` map keyed by character ID with `voice_id` and `model_id`, and a `recordings` map keyed by dialogue ID containing the approved upstream TTS result's `data`. Use project-contained WAV files with their original alignment sidecars. The timing tool makes local reads only. On-screen cue `m2v` fields map directly to Dreamina's multimodal image/audio path lists after resolving them against the project directory.
