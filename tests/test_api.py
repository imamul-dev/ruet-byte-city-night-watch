import asyncio, json
from pathlib import Path
import httpx
import pytest
from nightwatch.main import app, SESSIONS, CONDITIONS

@pytest.fixture(autouse=True)
def reset_state():
    SESSIONS.clear(); CONDITIONS.clear()
    yield
    SESSIONS.clear(); CONDITIONS.clear()

@pytest.mark.asyncio
async def test_health_and_night0_out_of_order():
    data=json.loads(Path(__file__).parents[1].joinpath('fixtures_night0.json').read_text())
    events=[x['event'] for x in data['deliveries']]
    transport=httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport,base_url='http://test') as c:
        h=await c.get('/health'); assert h.status_code==200 and h.json()=={'status':'ok'}
        r=await c.post('/decide',json=events[0]); assert r.status_code==200
        r=await c.post('/decide',json=events[1]); assert r.status_code==200
        # Night 0 wave sends seq 4 before seq 3. The first request waits for the gap.
        t4=asyncio.create_task(c.post('/decide',json=events[3]))
        await asyncio.sleep(.05)
        t3=asyncio.create_task(c.post('/decide',json=events[2]))
        r3,r4=await asyncio.gather(t3,t4)
        assert r3.status_code==200 and r4.status_code==200
        for ev in events[4:]:
            r=await c.post('/decide',json=ev); assert r.status_code==200
        transfer=(await c.post('/decide',json=events[5])).json()
        assert transfer['decision']=='HOLD'
        assert transfer['matched_rules']==['R-ATO-03']
        assert transfer['balance_after']==65000

@pytest.mark.asyncio
async def test_duplicate_and_payload_mismatch():
    data=json.loads(Path(__file__).parents[1].joinpath('fixtures_night0.json').read_text())
    events=[x['event'] for x in data['deliveries']]
    transport=httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport,base_url='http://test') as c:
        await c.post('/decide',json=events[0])
        first=await c.post('/decide',json=events[1])
        duplicate=await c.post('/decide',json=events[1])
        assert duplicate.status_code==first.status_code and duplicate.json()==first.json()
        changed=dict(events[1]); changed['geo']='Sylhet'
        mismatch=await c.post('/decide',json=changed)
        assert mismatch.status_code==409 and mismatch.json()=={'error':'PAYLOAD_MISMATCH'}

@pytest.mark.asyncio
async def test_thirty_concurrent_requests_are_serialized_by_sequence():
    data=json.loads(Path(__file__).parents[1].joinpath('fixtures_night0.json').read_text())
    start=dict(data['deliveries'][0]['event'])
    cfg=start['config']; cfg['accounts']=[{'account_id':'A-1','customer_id':'C-1','balance':1000}]
    cfg['rules']={'version':'empty','default':{'decision':'APPROVE','reason':'NONE'},'rules':[]}
    start['session_id']='LOAD'; start['config']=cfg
    customer={'id':'C-1','segment':'GENERAL','age_band':'26-35','account_age_days':1000,'last_active_days':1,'avg_monthly_out':1000,'home_geo':'Rajshahi'}
    events=[]
    for i in range(2,32):
        events.append({'session_id':'LOAD','seq':i,'type':'BILL_PAY','ts':f'2026-12-10T23:{i:02d}:00+06:00','received_at':f'2026-12-10T23:{i:02d}:00+06:00','customer':customer,'account_id':'A-1','amount':100,'biller_category':'ELECTRICITY'})
    transport=httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport,base_url='http://test') as c:
        assert (await c.post('/decide',json=start)).status_code==200
        results=await asyncio.gather(*(c.post('/decide',json=e) for e in reversed(events)))
        assert all(r.status_code==200 for r in results)
        decisions=[r.json()['decision'] for r in results]
        assert decisions.count('APPROVE')==10
        assert decisions.count('DECLINE')==20
        assert SESSIONS['LOAD'].balances['A-1']==0

@pytest.mark.asyncio
async def test_failed_start_compilation_returns_422_but_creates_session():
    data=json.loads(Path(__file__).parents[1].joinpath('fixtures_night0.json').read_text())
    start=dict(data['deliveries'][0]['event'])
    start['session_id']='BAD-RULES'
    start['config']=dict(start['config'])
    start['config']['rules']=dict(start['config']['rules'])
    start['config']['rules']['rules']=[dict(start['config']['rules']['rules'][0],text='this rule has no complete outcome')]
    transport=httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport,base_url='http://test') as c:
        r=await c.post('/decide',json=start)
        assert r.status_code==422 and r.json()=={'error':'COMPILATION_FAILED'}
        assert 'BAD-RULES' in SESSIONS
