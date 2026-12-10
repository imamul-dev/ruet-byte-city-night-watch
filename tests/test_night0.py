import json
from pathlib import Path
from nightwatch.engine import start_session, process_event

def test_night0_expected_transfer():
    data=json.loads(Path(__file__).parents[1].joinpath('fixtures_night0.json').read_text())
    deliveries=data['deliveries']
    s=start_session(deliveries[0]['event'])
    assert s.ruleset is not None, 'Night 0 rule failed to compile'
    for item in deliveries[1:5]:
        process_event(s,item['event'])
    status,body=process_event(s,deliveries[5]['event'])
    assert status==200
    assert body['decision']=='HOLD'
    assert body['reason_codes']==['ACCOUNT_TAKEOVER']
    assert body['matched_rules']==['R-ATO-03']
    assert body['balance_after']==65000
    assert body['facts']['f.mins_since_sim_swap']==15
    assert body['facts']['f.failed_logins_45m']==2

def test_night0_all_expected_decisions():
    data=json.loads(Path(__file__).parents[1].joinpath('fixtures_night0.json').read_text())
    deliveries=data['deliveries']
    s=start_session(deliveries[0]['event'])
    outputs=[process_event(s,x['event']) for x in deliveries[1:]]
    # The provided practice file is an exact response fixture for every delivery.
    for (status,body),item in zip(outputs,deliveries[1:]):
        assert status==item['status']
        expected=item['body']
        for key,value in expected.items():
            assert body.get(key)==value, (item['event']['seq'],key,body.get(key),value)

def test_hold_release_on_fraud_verdict():
    data=json.loads(Path(__file__).parents[1].joinpath('fixtures_night0.json').read_text())
    deliveries=data['deliveries']; s=start_session(deliveries[0]['event'])
    for item in deliveries[1:6]: process_event(s,item['event'])
    assert s.balances['A-113']==65000
    verdict={'session_id':'S-014','seq':7,'type':'ANALYST_VERDICT','ts':'2026-12-10T23:25:00+06:00','received_at':'2026-12-10T23:25:00+06:00','ref_seq':6,'verdict':'FRAUD'}
    status,body=process_event(s,verdict)
    assert status==200 and body['decision']=='ACK'
    assert s.balances['A-113']==80000
    assert s.holds[6].resolved
    assert 'X-771' in s.confirmed_fraud

def test_freeze_and_incoming_credit_pipeline():
    data=json.loads(Path(__file__).parents[1].joinpath('fixtures_night0.json').read_text())
    start=data['deliveries'][0]['event']; s=start_session(start)
    customer=data['deliveries'][1]['event']['customer']
    swap={'session_id':'S-014','seq':2,'type':'SIM_SWAP','ts':'2026-12-10T22:35:00+06:00','received_at':'2026-12-10T22:35:00+06:00','customer':customer}
    process_event(s,swap)
    transfer={'session_id':'S-014','seq':3,'type':'TRANSFER','ts':'2026-12-10T22:40:00+06:00','received_at':'2026-12-10T22:40:00+06:00','customer':customer,'account_id':'A-113','amount':50000,'rail':'NPSB','device_id':'D1','geo':'Rajshahi','counterparty':{'account_id':'X-999','bank':'Other','name':'New Payee','first_seen':None}}
    _,declined=process_event(s,transfer)
    assert declined['decision']=='DECLINE' and declined['actions']==[{'type':'FREEZE','account_id':'A-113'}]
    transfer2=dict(transfer,seq=4,ts='2026-12-10T22:41:00+06:00',received_at='2026-12-10T22:41:00+06:00',amount=1000)
    _,frozen=process_event(s,transfer2)
    assert frozen['reason_codes']==['ACCOUNT_FROZEN'] and frozen['balance_after']==80000
    credit={'session_id':'S-014','seq':5,'type':'SALARY_CREDIT','ts':'2026-12-10T22:42:00+06:00','received_at':'2026-12-10T22:42:00+06:00','customer':customer,'account_id':'A-113','amount':10000,'source':'Employer'}
    _,credited=process_event(s,credit)
    assert credited['decision']=='APPROVE' and credited['balance_after']==90000
