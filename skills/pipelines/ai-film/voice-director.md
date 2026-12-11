# Voice director

Read the approved screenplay, character bible and shot list. Match each dialogue ID to one shot in the same scene. Confirm the character, casting, language and acting notes with the director. For overlapping dialogue keep each voice on its own track. Approve a voice and TTS model for each character before recording.

Use `tools.fork.voice.dialogue.tts_request` to prepare the inputs for the existing `elevenlabs_tts` tool. Estimate the request, approve the route and reserve the production budget before submitting. Record a new take to a fresh project WAV path. Persist the take ID, provider receipt and alignment sidecar together. When resuming, read the selected receipt for each dialogue ID. Reconcile an uncertain provider submission before recording another take.

Run `film_dialogue_timing` with the project directory, screenplay, board, character bible, approved casting and the selected receipts. Its output is the `film_dialogue` artifact. Shot starts use sequence time. Cue starts use time from the start of the shot. Each word is relative to the cue audio. The lock uses the whole WAV duration, including silence. A shot that exceeds the selected model duration returns to the shotlist director for a revised cut.

Listen to each selected recording against the animatic. At approval, lock the timing and keep the recording as the original dialogue track for the edit. Send the on-screen character's approved image and the cue WAV to Dreamina Canvas M2V using Seedance 2.0 Fast. Resolve project-relative paths from the project directory. Review approximate mouth movement at playback speed. Use V.O. and O.S. timing for the edit. A revised spoken line requires a fresh take and a new timing lock before its dependent shots can proceed.
