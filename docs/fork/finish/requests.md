# Production stage registration

Register the finish, QC and delivery directors after the fine edit and sound mix stages land. The finish director consumes the approved edit version, its matching approved sound plan and the project asset manifest. It writes a versioned master and a render report. QC records the human review against the report and master digests. Delivery requires a passing review for those exact files.

The stage directors are in `skills/pipelines/ai-film/{finish,qc,deliver}-director.md`. The executable entry points are `compose_master`, `record_review` and `deliver` in `tools/fork/finish/master.py`.
