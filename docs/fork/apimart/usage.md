# APIMART film image takes

Select APIMART as the provider, API host and backend in the film route. Use the tool `apimart_gpt_image`. Set `APIMART_IMAGE_MODEL` in the worktree environment to the main GPT Image 2 model ID documented in the example request, using the standard channel chosen for this production. Set `APIMART_BASE_URL` from `.env.fork.example` and supply `APIMART_API_KEY` privately. [Image API reference](https://docs.apimart.ai/en/api-reference/images/gpt-image-2/generation)

1. Obtain the USD quote for one image at the selected resolution and reference settings. Pass it as `quoted_cost_usd` and set `budget_usd` to the approved ceiling for the take. Both are required for submission, including calls through the selector. Run `dry_run(inputs)` to inspect it.
2. Register the shot in `FilmProgress`. Call `FilmTasks.submit` with the approved project budget, tool route, image selector and take ID. The ledger reserves the estimate before the selector submits the request and records the returned task ID.
3. To collect the image, call the tool with that `task_id` and an `output_path`. A poll timeout or interrupted download can be retried with the same task ID. A submit with an uncertain outcome requires account-side reconciliation before another submission.
4. Inspect `result.data["cost"]` and `result.data["credits_cost"]` when present. Set `billing_currency="USD"` only after verifying the monetary denomination for the account. Call `FilmTasks.finish` with the take ID, task ID, project-relative image path and verified USD amount. Keep the reservation open if the amount is unknown. [Task status and billing fields](https://docs.apimart.ai/en/api-reference/tasks/status)

An edit can use HTTPS references or local PNG, JPEG and WebP files. Each take requests a single output. The same reference and pricing inputs must be reused when recovering an existing take.
