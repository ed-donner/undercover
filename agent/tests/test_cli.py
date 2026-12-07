from agent import __main__ as cli


def test_works_every_waiting_claim_in_queue_order(client, monkeypatch, capsys):
    client.post("/api/claims/CLM-1002/start")
    worked = []
    monkeypatch.setattr(cli, "run", lambda claim_id, thread_id: worked.append(claim_id))
    cli.main([])
    assert worked == [f"CLM-{n}" for n in range(1001, 1026) if n != 1002]
    assert "CLM-1001: None no payout (waiting)" in capsys.readouterr().out


def test_works_one_claim(client, monkeypatch, capsys):
    def decide(claim_id, thread_id):
        client.post(f"/api/claims/{claim_id}/start")
        client.post(
            f"/api/claims/{claim_id}/decision",
            json={
                "decision": "approve",
                "payout": 1500,
                "reason": "Covered.",
                "policy_section": "Section 7, Emergency Medical",
            },
        )

    monkeypatch.setattr(cli, "run", decide)
    cli.main(["CLM-1003"])
    out = capsys.readouterr().out
    assert out.splitlines() == [
        "CLM-1003: working",
        "CLM-1003: approve $1,500.00 (waiting_for_sign_off)",
    ]


def test_says_when_no_claims_are_waiting(client, monkeypatch, capsys):
    monkeypatch.setattr(cli, "waiting_claims", list)
    cli.main([])
    assert capsys.readouterr().out == "No claims are waiting.\n"
