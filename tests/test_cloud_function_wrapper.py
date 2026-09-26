import json
from base64 import b64encode

import pytest
import requests
from cloudevents.http import CloudEvent

from stax_module_sdk import def_gcp_module, Stax


REQ = {
    "jobId": "job-1",
    "teamId": "team-1",
    "documentId": "doc-1",
    "stackId": "stack-1",
    "stepId": "step-1",
    "step": 0,
    "config": [],
}


def pubsub_event(req=REQ):
    data = b64encode(json.dumps(req).encode()).decode()
    return CloudEvent(
        {"type": "google.cloud.pubsub.topic.v1.messagePublished", "source": "//pubsub.googleapis.com/test"},
        {"message": {"data": data}},
    )


def http_error(status):
    # Same exception the SDK's RSession raises (raise_for_status) for a non-2xx response
    res = requests.Response()
    res.status_code = status
    res.url = "https://api.stax.ai/job/start/"
    try:
        res.raise_for_status()
    except requests.HTTPError as e:
        return e


@pytest.fixture
def api(monkeypatch, tmp_path):
    '''
    Stub Stax.post. Set api.start_error to make /job/start/ raise, and
    api.complete_error to make /job/complete/ raise.
    '''
    monkeypatch.chdir(tmp_path)

    class Api:
        calls = []
        start_error = None
        complete_error = None

    def post(self, endpoint, data={}, raw=False):
        Api.calls.append((endpoint, data))
        if endpoint == '/job/start/' and Api.start_error:
            raise Api.start_error
        if endpoint.startswith('/job/complete/') and Api.complete_error:
            raise Api.complete_error
        return {"success": True}

    monkeypatch.setattr(Stax, "post", post)
    return Api


@pytest.fixture
def module():
    runs = []

    @def_gcp_module("module-id", "module-key")
    def start_module(stax, job, team, document, stack, step, stepN, config):
        runs.append(job)
        return 3

    start_module.runs = runs
    return start_module


def endpoints(api):
    return [endpoint for endpoint, _ in api.calls]


def test_job_start_429_returns_without_running_module(api, module):
    api.start_error = http_error(429)

    # Returning normally (no SystemExit) lets Pub/Sub ack the message
    assert module(pubsub_event()) is None

    assert module.runs == []
    assert endpoints(api) == ['/job/start/']


def test_job_start_ok_runs_module_and_completes_job(api, module):
    module(pubsub_event())

    assert module.runs == ["job-1"]
    assert endpoints(api) == ['/job/start/', '/job/complete/job-1']
    assert api.calls[1][1] == {"step": 0, "stepId": "step-1", "stack": "stack-1", "count": 3}


@pytest.mark.parametrize("error", [
    http_error(500),
    requests.ConnectionError("connection refused"),
    Exception('API Error:{"success": false, "error": "Job not found"}'),
])
def test_job_start_error_reports_error_without_running_module(api, module, error):
    api.start_error = error

    assert module(pubsub_event()) is None

    assert module.runs == []
    assert endpoints(api) == ['/job/start/', '/job/complete/job-1']
    assert api.calls[1][1]["error"] == str(error)


def test_failed_error_report_still_returns(api, module):
    # If the API is down, reporting the error fails too. Raising would get the
    # message redelivered and the module run again, so the function still returns.
    api.start_error = http_error(503)
    api.complete_error = requests.ConnectionError("connection refused")

    assert module(pubsub_event()) is None

    assert module.runs == []
