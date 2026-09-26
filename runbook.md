# Runbook: SUP-171, release SDK 0.2.2 and redeploy stax-module-split-document

Why: on a 429 from `/job/start/` the Cloud Functions wrapper called `exit()`, so Pub/Sub never acked the message and redelivered it, and the whole split ran again after the 55-minute lock. SDK 0.2.2 returns instead, which acks the message.

Order matters. Deploy the stax-api `/job/start` claim fix (SUP-171 child A) first, so a redelivered message meets the corrected lock.

1. Merge the `stax-module-sdk-py` PR into `staging`. Build and publish **0.2.2** from `staging` (not `master`, which has no `def_gcp_module`), as in the SDK Readme: `rm -rf dist && python setup.py sdist bdist_wheel && twine upload dist/*`. Check that https://pypi.org/project/stax-ai-module-sdk/0.2.2/ exists. Note: 0.2.1 was never published, so 0.2.2 also ships the `staging`-only changes since 0.2.0 (`def_cloud_run_service`, and the removed SIGINT handler in `def_gcp_module`).
2. Merge the `stax-module-split-document` PR (pins `stax-ai-module-sdk==0.2.2`).
3. Staging: from the split module's working directory, `gcloud config set project project-ta-staging`, then run the Readme's command: `gcloud functions deploy stax-module-split-document --gen2 --region=us-central1 --runtime=python310 --source . --entry-point=start_module --trigger-topic=stax-module-split-document`.
4. Verify one split in staging: upload a multi-statement PDF to a stack with the split step, and check it produces one set of split documents and the function log shows `Completed job:`. If a message is redelivered, the log shows `Job not found or job is running / completed` and the function returns without an error.
5. Production: `gcloud config set project project-ta-449523` and run the same deploy command. Verify one split the same way.

Rollback: redeploy the function from the previous split-module commit (pin 0.2.0).

Out of scope, but worth a look while you're in GCP: the Pub/Sub subscription's ack deadline and retry policy for this trigger, and the function's `--timeout`. A split that runs longer than the ack deadline can still be redelivered while it is running.
