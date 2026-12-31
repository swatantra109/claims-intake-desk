"""Runs the real infra/workflow.json on the Mac, waiting for a person included."""
import json
import time
from io import BytesIO
from pathlib import Path

import boto3
import pytest
from moto.stepfunctions.parser.asl.component.state.exec.state_task import lambda_eval_utils

from app import handlers


class LocalLambda:
    """Stands in for Lambda: finds our function by name and calls it here."""

    def invoke(self, FunctionName, Payload, **_):
        step = getattr(handlers, FunctionName.removeprefix("claims-"))
        try:
            reply = step(json.loads(Payload), None)
        except Exception as error:  # Lambda reports a crash like this
            body = {"errorType": type(error).__name__, "errorMessage": str(error)}
            return {"StatusCode": 200, "FunctionError": "Unhandled", "Payload": BytesIO(json.dumps(body).encode())}
        return {"StatusCode": 200, "Payload": BytesIO(json.dumps(reply).encode())}


@pytest.fixture
def start(aws, monkeypatch):
    monkeypatch.setattr(lambda_eval_utils, "boto_client_for", lambda **_: LocalLambda())
    states = boto3.client("stepfunctions")
    text = Path("infra/workflow.json").read_text().replace('"IntervalSeconds": 5', '"IntervalSeconds": 1')
    workflow = states.create_state_machine(name="claims", definition=text.replace('"IntervalSeconds": 2', '"IntervalSeconds": 1'),
                                           roleArn="arn:aws:iam::123456789012:role/test")["stateMachineArn"]

    def go(claim_id: str) -> str:
        return states.start_execution(stateMachineArn=workflow, name=claim_id,
                                      input=json.dumps({"claim_id": claim_id}))["executionArn"]
    return go


def wait_for(claim_id: str, store, *statuses: str) -> dict:
    """Look every tenth of a second until the claim reaches one of these."""
    for _ in range(300):
        item = store.get_status(claim_id)
        if item.get("status") in statuses:
            return item
        time.sleep(0.1)
    raise AssertionError(f"{claim_id} is still {item}")


def test_a_good_claim_runs_to_the_end(start, aws, upload):
    start(upload(1))
    assert wait_for("claim-001", aws, "ready")["reasons"] == []


def test_a_doubtful_claim_waits_for_a_person(start, aws, upload):
    run = start(upload(23))
    while not aws.get_status("claim-023").get("token"):
        time.sleep(0.1)
    states = boto3.client("stepfunctions")
    assert states.describe_execution(executionArn=run)["status"] == "RUNNING"
    states.send_task_success(taskToken=aws.get_status("claim-023")["token"],
                             output=json.dumps({"decision": "returned", "by": "asha@example.com"}))
    item = wait_for("claim-023", aws, "returned")
    assert item["by"] == "asha@example.com"


def test_a_broken_step_still_ends_at_a_person(start, aws, upload, monkeypatch):
    def broken(event, context):
        raise ConnectionError("model is down")
    monkeypatch.setattr(handlers, "extract", broken)
    start(upload(1))
    assert "system_error" in wait_for("claim-001", aws, "review")["reasons"]