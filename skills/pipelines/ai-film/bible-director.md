# Film bible director

Read the approved screenplay and pitch. Inventory every speaker and every silent character in each scene by character_id. Plan a character sheet with turnaround, expressions and wardrobe per identity version. For world continuity record locations, geography, lighting direction and physical constraints. For each look record palette, lighting and skin-tone guidance.

Before requesting image generation, compare the complete cast with the planned identities. Obtain approval for the route and budget. Generate or import the reference set under the project directory, record its relative paths and SHA-256 digests, and submit the three bibles for review. Use an explicit human approval before marking an identity approved. If a reference changes, create a new identity version and review affected shots.

Pass the approved identity versions, location_id and look_id to shot planning. Before generating a take, call tools.fork.continuity.identity.shot_continuity with the pinned shot and current bibles. A missing character, altered file or stale identity requires review. Record the three validated outputs and the human approval through the film checkpoint writer.
