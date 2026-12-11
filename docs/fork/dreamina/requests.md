# Dreamina video adapter

The approved route uses Dreamina Canvas CLI and Seedance 2.0 Fast. The public alias and exact backend identifiers are in `config/fork/dreamina_models.yaml`. Omit the model to use the configured default. For a newly released model, pass an explicit `model_id`. When routing through VideoSelector or FilmTasks, use `model="raw"` alongside that ID. Changing either value requires a new take. A missing mapping stops the request.

Pin `preferred_tool=dreamina_video`, provider and hosting provider `dreamina`, and the chosen backend when constructing a Route. Supply an account-specific per-take `quoted_cost_usd` and remaining `budget_usd`. FilmTasks also reserves the cost against the persistent project budget. For Canvas, supply the existing `canvas_project_id` and an approved integer `credit_ceiling`. Canvas enforces this ceiling when running the node. The USD quote and the credit ceiling are separate inputs.

Use FilmTasks.submit for new production takes. After receiving a provider ID, call the same backend and model with `task_id` and a new MP4 `output_path` to download. For Canvas, keep the same project. A failed download can be retried with the same task. When the actual USD charge is known, call FilmTasks.finish for that task and file. After an ambiguous submit, reconcile the pending take before trying again. Canvas submit IDs are derived from the project and take request ID.

Use first/last image inputs for keyframes or ordered image/video/audio lists for references. HTTP backends require hosted references. The Canvas runner accepts typed node/resource references and uploads local reference files. Canvas authentication and live smoke tests belong to the operator.

## Requested core configuration update

Set `DREAMINA_CLI_PATH=dreamina-canvas` in the fork environment example. The adapter resolves that executable when the variable is absent. For existing local environments, change the variable to the installed executable before using this backend. Canvas catalog verification returned the model ID `seedance_2.0_fast` for the approved route.

## Provider contracts

Canvas flags and return fields were checked with the installed CLI's local command schemas for node creation, operation wait, resource upload and resource download.

[BytePlus Seedance 2.0](https://docs.byteplus.com/en/docs/ModelArk/seedance-2-0) and [BytePlus Seedance 2.5](https://docs.byteplus.com/en/docs/ModelArk/seedance-2-5) document the ModelArk mappings.

[APIMart Seedance 2.0](https://docs.apimart.ai/en/api-reference/videos/doubao-seedance-2-0/generation) and the [APIMart video API](https://apimart.ai/model/video) document the async route and model identifiers.
