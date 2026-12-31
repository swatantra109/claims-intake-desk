"""The API behind the review screen, against the pretend AWS."""
import json
from pathlib import Path

import pytest

from app import handlers


@pytest.fixture
def call(aws, monkeypatch):
    """Call the API the way API Gateway does, signed in as handler1."""
    from app import api
    sent = []
    monkeypatch.setattr(api.states, "send_task_success", lambda **k: sent.append(k))

    def go(route: str, claim_id: str = "", body: dict | None = None):
        reply = api.handler({
            "routeKey": route, "pathParameters": {"id": claim_id}, "body": json.dumps(body),
            "requestContext": {"authorizer": {"jwt": {"claims": {"username": "handler1"}}}}}, None)
        return reply["statusCode"], json.loads(reply["body"])
    go.sent = sent
    return go


def ready(upload, n: int) -> str:
    """Take a sample pack through the steps up to its route."""
    event = {"claim_id": upload(n)}
    for step in (handlers.read, handlers.mask, handlers.extract, handlers.check):
        event = step(event, None)
    return event["claim_id"]


def test_the_list_shows_status_and_reasons_but_no_name(call, upload):
    ready(upload, 23)
    code, body = call("GET /claims")
    assert code == 200
    assert body["claims"][0]["reasons"] == ["total_mismatch"]
    assert "Okafor" not in json.dumps(body)


def test_a_correction_is_saved_as_a_new_answer_key(call, upload, aws):
    claim_id = ready(upload, 23)
    aws.set_status(claim_id, "review", token="t-1")
    fields = call("GET /claims/{id}", claim_id)[1]["found"]
    fields["total"] = "1044.79"
    code, _ = call("POST /claims/{id}/decision", claim_id, {"decision": "approved", "fields": fields})
    assert code == 200
    assert json.loads(call.sent[0]["output"]) == {"decision": "approved", "by": "handler1"}
    saved = json.loads(aws.s3.get_object(Bucket="claims-test", Key=f"corrections/{claim_id}.json")["Body"].read())
    assert saved["claim"]["total"] == "1044.79"
    assert "policyholder" not in saved["claim"]


def test_a_claim_with_an_empty_field_cannot_be_approved(call, upload, aws):
    claim_id = ready(upload, 3)
    aws.set_status(claim_id, "review", token="t-1")
    fields = call("GET /claims/{id}", claim_id)[1]["found"]
    code, body = call("POST /claims/{id}/decision", claim_id, {"decision": "approved", "fields": fields})
    assert code == 400
    assert "check_total" in body["fields"]
    fields["lines"] = "none"  # the wrong kind of value altogether
    code, body = call("POST /claims/{id}/decision", claim_id, {"decision": "approved", "fields": fields})
    assert (code, body["fields"]) == (400, ["check_lines"])


def test_a_person_can_only_pick_a_path_that_the_tree_allows(call, upload, aws):
    claim_id = ready(upload, 4)  # the patterns found no damage path here
    aws.set_status(claim_id, "review", token="t-1")
    claim = call("GET /claims/{id}", claim_id)[1]
    assert list(claim["tree"]["property"]) == ["building", "contents"]
    fields = claim["found"]
    fields["damage"] = ["vehicle", "own_vehicle", "water"]
    decision = {"decision": "approved", "fields": fields}
    assert call("POST /claims/{id}/decision", claim_id, decision)[1]["fields"] == ["check_damage"]
    fields["damage"] = ["property", "building", "fire"]
    assert call("POST /claims/{id}/decision", claim_id, decision)[0] == 200


def test_a_person_may_choose_the_damage_without_a_quote(call, upload, aws):
    claim_id = ready(upload, 22)  # the story is too vague for any model
    aws.set_status(claim_id, "review", token="t-1")
    fields = call("GET /claims/{id}", claim_id)[1]["found"]
    assert fields["damage_evidence"] is None
    fields["damage"] = ["property", "building", "water", "pipe"]
    assert call("POST /claims/{id}/decision", claim_id, {"decision": "approved", "fields": fields})[0] == 200
    saved = json.loads(aws.s3.get_object(Bucket="claims-test", Key=f"corrections/{claim_id}.json")["Body"].read())
    assert saved["claim"]["damage"] == fields["damage"] and "damage_evidence" not in saved["claim"]


def test_a_decided_claim_cannot_be_decided_again(call, upload):
    claim_id = ready(upload, 1)
    fields = call("GET /claims/{id}", claim_id)[1]["found"]
    decision = {"decision": "approved", "fields": fields}
    assert call("POST /claims/{id}/decision", claim_id, decision)[0] == 200
    assert call("POST /claims/{id}/decision", claim_id, decision)[0] == 409


def test_a_claim_without_its_token_has_to_wait_a_moment(call, upload):
    claim_id = ready(upload, 23)
    assert call("POST /claims/{id}/decision", claim_id, {"decision": "returned"})[0] == 409


def test_a_new_claim_is_saved_uploaded_and_then_announced(call, aws, sent):
    details = json.loads(Path("packs/claim-005/form.json").read_text())
    claim_id = call("POST /claims", body=details)[1]["id"]
    assert sent == []
    assert call("POST /claims/{id}/submit", claim_id)[0] == 400  # no invoice yet
    aws.s3.upload_file("packs/claim-005/invoice.pdf", "claims-test", f"uploads/{claim_id}/invoice.pdf")
    assert call("POST /claims/{id}/submit", claim_id)[0] == 200
    assert json.loads(sent[0]["Detail"]) == {"claim_id": claim_id}
    assert call("POST /claims/{id}/submit", claim_id)[0] == 409  # a second press does nothing


def test_an_incomplete_form_is_refused_by_field(call):
    details = json.loads(Path("packs/claim-005/form.json").read_text())
    del details["policyholder"]["email"]
    code, body = call("POST /claims", body=details)
    assert (code, body["fields"]) == (400, ["check_policyholder"])


def test_a_strange_claim_number_is_refused(call):
    assert call("GET /claims/{id}", "../secrets")[0] == 400