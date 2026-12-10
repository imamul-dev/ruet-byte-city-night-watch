import asyncio
import json
from pathlib import Path

import httpx
import pytest

from nightwatch.engine import feature_value, process_event, start_session
from nightwatch.main import app


def deliveries():
    return json.loads((Path(__file__).parents[1] / "fixtures_night0.json").read_text())["deliveries"]


@pytest.mark.asyncio
async def test_exact_night_over_http():
    items = deliveries()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        async def check(item):
            event = dict(item["event"], session_id="exact-night")
            response = await client.post("/decide", json=event)
            assert response.status_code == item["status"]
            assert response.json() == item["body"]

        for item in items[:2]:
            await check(item)
        pending = asyncio.create_task(check(items[3]))
        await asyncio.sleep(.02)
        await asyncio.gather(check(items[2]), pending)
        for item in items[4:]:
            await check(item)


@pytest.mark.asyncio
async def test_gap_isolation_and_invalid_retry():
    start, login = [item["event"] for item in deliveries()[:2]]
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        async def post(event):
            return await client.post("/decide", json=event)

        for sid in ("gap", "other"):
            event = dict(start, session_id=sid)
            event.pop("config")
            assert (await post(event)).json() == {"error": "MISSING_FIELD"}
            event["config"] = dict(start["config"], gap_timeout_ms=20)
            assert (await post(event)).status_code == 200
        assert (await post(dict(login, session_id="gap", seq=3))).status_code == 200
        late = await post(dict(login, session_id="gap"))
        assert (late.status_code, late.json()) == (409, {"error": "STALE_SEQ"})
        assert (await post(dict(login, session_id="other"))).status_code == 200


def test_transfer_feature_amounts():
    items = deliveries()
    session = start_session(items[0]["event"])
    transfer = items[5]["event"]
    process_event(session, transfer)
    current = dict(transfer, seq=7)
    for name in ("f.out_sum_30m", "f.out_new_sum_90m", "f.tr_max_60m"):
        assert feature_value(session, current, name) == transfer["amount"]
    assert feature_value(session, current, "f.last_memo") == transfer["memo"]


@pytest.mark.asyncio
async def test_event_types_and_internal_hold_capture():
    items = deliveries()
    start = items[0]["event"]
    customer = items[1]["event"]["customer"]
    account = start["config"]["accounts"][0]["account_id"]
    rules = {"version": "test", "default": {"decision": "HOLD", "reason": "NONE"}, "rules": []}
    start["config"].update(rules=rules, hold_capacity_per_hour=1)
    start["config"]["accounts"].append({"account_id": "A-test", "customer_id": "C-test", "balance": 0})
    common = {"customer": customer, "account_id": account, "amount": 10}
    transfer = dict(common, rail="INTERNAL", counterparty={"account_id": "A-test", "bank": "B", "name": "P", "first_seen": None}, geo="Dhaka", device_id="D")
    events = [
        ("DEVICE_CHANGE", dict(customer=customer, old_device_id="A", new_device_id="B")),
        ("PASSWORD_RESET", dict(customer=customer, device_id="D", method="SMS")),
        ("BENEFICIARY_ADD", dict(customer=customer, beneficiary={"account_id": "A-test", "bank": "B", "name": "P"})),
        ("REMITTANCE_IN", dict(common, source_country="PL")),
        ("TRANSFER", transfer),
        ("ANALYST_VERDICT", dict(ref_seq=6, verdict="LEGIT")),
        ("ANALYST_VERDICT", dict(ref_seq=6, verdict="LEGIT")),
        ("CARD_TXN", dict(common, card_id="card", entry_mode="POS", merchant={"id": "m", "country": "BD", "category": "food"})),
        ("MFS_CASHOUT", dict(common, agent_id="agent", geo="Dhaka")),
        ("BILL_PAY", dict(common, customer=dict(customer, id="C-test"), account_id="A-test", biller_category="gas")),
    ]
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        start["session_id"] = "capture"
        assert (await client.post("/decide", json=start)).status_code == 200
        bodies = {}
        for seq, (kind, fields) in enumerate(events, 2):
            stamp = f"2026-12-10T23:00:{seq:02d}+06:00"
            event = dict(fields, type=kind, session_id="capture", seq=seq, ts=stamp, received_at=stamp)
            response = await client.post("/decide", json=event)
            assert response.status_code == 200
            bodies[seq] = response.json()
        for seq in (2, 3, 4, 7, 8):
            assert bodies[seq] == items[0]["body"]
        assert bodies[5]["decision"] == "APPROVE"
        assert bodies[6]["decision"] == "HOLD"
        for seq in (9, 10, 11):
            assert bodies[seq]["reason_codes"] == ["HOLD_CAPACITY_EXCEEDED"]
        assert bodies[11]["balance_after"] == 0


def test_published_feature_catalogue():
    from nightwatch.engine import FEATURES

    items = deliveries()
    session = start_session(items[0]["event"])
    transfer = items[5]["event"]
    previous = dict(transfer, ts="2026-12-10T23:19:00+06:00")
    card = dict(previous, type="CARD_TXN", amount=100, card_id="c")
    cash = dict(previous, type="MFS_CASHOUT", amount=300, agent_id="a")
    session.history = [
        previous, card, cash, dict(previous, type="BILL_PAY", amount=200),
        dict(previous, type="LOGIN", success=False), dict(previous, type="LOGIN", success=True),
        dict(previous, type="SIM_SWAP"), dict(previous, type="DEVICE_CHANGE", new_device_id="d"),
        dict(previous, type="PASSWORD_RESET", method="SMS"),
    ]
    for entry in session.history:
        if entry["type"] not in {"TRANSFER", "MFS_CASHOUT", "BILL_PAY", "CARD_TXN"}:
            entry.pop("amount", None)
        if entry["type"] == "MFS_CASHOUT":
            entry.pop("device_id")

    expected = {}
    def check(event, value, names):
        for short_name in names.split():
            name = "f." + short_name
            assert feature_value(session, event, name) == value, name
            expected[name] = value

    check(transfer, 1, "bills_20m cp_senders_30m dev_big_60m dev_fail_30m dev_people_60m devices_60m failed_25m payers_60m senders_15m senders_to_cp_60m")
    check(transfer, 1, "failed_logins_20m failed_logins_30m failed_logins_45m failed_logins_60m")
    check(transfer, 1, "mins_since_device_change mins_since_fail mins_since_login mins_since_out mins_since_reset mins_since_sim_swap")
    check(transfer, 4, "out_cnt_60m out_count_10m out_count_15m out_count_20m out_count_25m out_count_30m")
    check(transfer, 15600, "out_sum_15m out_sum_30m out_sum_60m out_sum_90m")
    check(transfer, 30600, "out_sum_30m_inc")
    check(transfer, 15000, "cust_amt_60m out_new_sum_90m tr_max_60m")
    check(transfer, "d", "new_device")
    check(transfer, "SMS", "last_reset_method")
    check(transfer, transfer["memo"], "last_memo last_out_memo")
    current_card = dict(card, ts=transfer["ts"], amount=200)
    check(current_card, 1, "card_30m card_cnt_5m card_count_10m card_txn_15m small_card_10m")
    check(current_card, 200, "card_max_120m")
    check(current_card, 100, "card_max_30m")
    current_cash = dict(cash, ts=transfer["ts"], agent_id="another")
    check(current_cash, 2, "agents_90m")
    check(current_cash, 1, "cash_count_60m cashouts_10m")
    check(current_cash, 300, "cash_max_45m")
    assert set(expected) == FEATURES.keys()


@pytest.mark.asyncio
async def test_error_contract_and_rule_replacement():
    items = deliveries()
    start = dict(items[0]["event"], session_id="errors")
    transfer = dict(items[5]["event"], session_id="errors", seq=2)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        async def expect(event, status, code):
            response = await client.post("/decide", json=event)
            assert (response.status_code, response.json()) == (status, {"error": code})

        response = await client.post("/decide", content=b"{")
        assert (response.status_code, response.json()) == (400, {"error": "MALFORMED_JSON"})
        await expect(transfer, 400, "UNKNOWN_SESSION")
        assert (await client.post("/decide", json=start)).status_code == 200
        await expect(dict(transfer, account_id="unknown"), 400, "UNKNOWN_ACCOUNT")
        await expect(dict(transfer, type="unknown"), 400, "UNKNOWN_TYPE")
        await expect(dict(transfer, amount=True), 400, "INVALID_FIELD")
        await expect(dict(transfer, ts=transfer["ts"].replace("T", " ")), 400, "INVALID_FIELD")
        rules = start["config"]["rules"]
        invalid = dict(rules, rules=[dict(rules["rules"][0], text="incomplete")])
        update = dict(items[4]["event"], session_id="errors", seq=2, rules=invalid)
        for _ in range(2):
            await expect(update, 422, "COMPILATION_FAILED")
        old = await client.post("/decide", json=dict(transfer, seq=3))
        assert old.json()["decision"] == "APPROVE" and "counterparty.is_new" in old.json()["facts"]
        replacement = dict(rules, rules=[], default={"decision": "DECLINE", "reason": "NONE"})
        assert (await client.post("/decide", json=dict(update, seq=4, rules=replacement))).status_code == 200
        assert (await client.post("/decide", json=dict(transfer, seq=5))).json()["decision"] == "DECLINE"
        assert (await client.post("/decide", json=dict(transfer, seq=3))).json() == old.json()


def test_sorted_rules_stop_and_disabled():
    from nightwatch.rules import compile_ruleset, parse_condition

    items = deliveries()
    start = items[0]["event"]
    rules = start["config"]["rules"]
    template = rules["rules"][0]
    def rule(identifier, priority, stop=False):
        ending = "don't check any further rules" if stop else "keep checking the rest"
        return dict(template, id=identifier, priority=priority,
                    text=f"If the amount is at least 1 Taka, hold it as card testing, and {ending}.")
    configured = [rule("Z", 5), rule("B", 2, True), rule("A", 2), dict(template, enabled=False)]
    start["config"]["rules"] = dict(rules, rules=configured)
    assert [r.id for r in compile_ruleset(start["config"]["rules"]).rules] == ["A", "B", "Z"]
    _, body = process_event(start_session(start), items[5]["event"])
    assert body["matched_rules"] == ["A", "B"]
    assert body["facts"] == {}
    assert parse_condition("the customer age band is aged 60 or more")["value"] == "60+"
