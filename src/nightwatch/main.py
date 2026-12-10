from __future__ import annotations
import asyncio, json, re
from typing import Any
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from .engine import start_session, process_event
from .models import Session

app=FastAPI(title='Night Watch',version='0.1.0')
SESSIONS:dict[str,Session]={}
CONDITIONS:dict[str,asyncio.Condition]={}

EVENT_REQUIRED={
 'SESSION_START':['config'], 'SESSION_END':[], 'RULES_UPDATE':['rules'],
 'LOGIN':['customer','device_id','geo','success'], 'SIM_SWAP':['customer'],
 'DEVICE_CHANGE':['customer','old_device_id','new_device_id'],
 'PASSWORD_RESET':['customer','device_id','method'],
 'BENEFICIARY_ADD':['customer','beneficiary'],
 'TRANSFER':['customer','account_id','amount','rail','device_id','geo','counterparty'],
 'MFS_CASHOUT':['customer','account_id','amount','agent_id','geo'],
 'CARD_TXN':['customer','account_id','amount','card_id','merchant','entry_mode'],
 'BILL_PAY':['customer','account_id','amount','biller_category'],
 'SALARY_CREDIT':['customer','account_id','amount','source'],
 'REMITTANCE_IN':['customer','account_id','amount','source_country'],
 'ANALYST_VERDICT':['ref_seq','verdict']}
TIMESTAMP = r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\+06:00'
ENVELOPE=['session_id','seq','type','ts','received_at']
CUSTOMER=['id','segment','age_band','account_age_days','last_active_days','avg_monthly_out','home_geo']

def err(status:int,code:str): return JSONResponse({'error':code},status_code=status)
def canonical(o): return json.dumps(o,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def validate(e:Any):
    if not isinstance(e,dict): return (400,'MALFORMED_JSON')
    if any(k not in e or e[k] is None for k in ENVELOPE): return (400,'MISSING_FIELD')
    if not isinstance(e['session_id'],str) or not e['session_id'] or type(e['seq']) is not int or e['seq']<1 or not isinstance(e['type'],str): return (400,'INVALID_FIELD')
    from datetime import datetime, date, timezone, timedelta
    try:
        for k in ('ts','received_at'):
            if not isinstance(e[k],str) or not re.fullmatch(TIMESTAMP, e[k]): return (400,'INVALID_FIELD')
            d=datetime.fromisoformat(e[k])
            if d.microsecond: return (400,'INVALID_FIELD')
        if datetime.fromisoformat(e['received_at']) < datetime.fromisoformat(e['ts']): return (400,'INVALID_FIELD')
    except Exception: return (400,'INVALID_FIELD')
    typ=e['type']
    if typ not in EVENT_REQUIRED: return (400,'UNKNOWN_TYPE')
    if typ=='SESSION_START' and e['seq']!=1: return (400,'INVALID_FIELD')
    for k in EVENT_REQUIRED[typ]:
        if k not in e or e[k] is None: return (400,'MISSING_FIELD')
    if typ in {'LOGIN','SIM_SWAP','DEVICE_CHANGE','PASSWORD_RESET','BENEFICIARY_ADD','TRANSFER','MFS_CASHOUT','CARD_TXN','BILL_PAY','SALARY_CREDIT','REMITTANCE_IN'}:
        c=e.get('customer')
        if not isinstance(c,dict): return (400,'INVALID_FIELD')
        for k in CUSTOMER:
            if k not in c or c[k] is None: return (400,'MISSING_FIELD')
        if not isinstance(c['id'],str) or not isinstance(c['segment'], str) or not isinstance(c['age_band'], str) or c['segment'] not in {'STUDENT','SALARIED','BUSINESS','ELDERLY','EXPAT_FAMILY','GENERAL'} or c['age_band'] not in {'18-25','26-35','36-45','46-59','60+'}: return (400,'INVALID_FIELD')
        for k in ('account_age_days','last_active_days','avg_monthly_out'):
            if type(c[k]) is not int or c[k]<0: return (400,'INVALID_FIELD')
        if not isinstance(c['home_geo'],str): return (400,'INVALID_FIELD')
    if typ in {'TRANSFER','MFS_CASHOUT','CARD_TXN','BILL_PAY','SALARY_CREDIT','REMITTANCE_IN'}:
        if not isinstance(e.get('account_id'),str): return (400,'INVALID_FIELD')
        if type(e.get('amount')) is not int or e['amount']<=0: return (400,'INVALID_FIELD')
    string_fields={
      'LOGIN':['device_id','geo'],'DEVICE_CHANGE':['old_device_id','new_device_id'],
      'PASSWORD_RESET':['device_id','method'],'TRANSFER':['rail','device_id','geo'],
      'MFS_CASHOUT':['agent_id','geo'],'CARD_TXN':['card_id','entry_mode'],
      'BILL_PAY':['biller_category'],'SALARY_CREDIT':['source'],'REMITTANCE_IN':['source_country']}
    for k in string_fields.get(typ,[]):
        if not isinstance(e.get(k),str): return (400,'INVALID_FIELD')
    if typ=='LOGIN' and type(e['success']) is not bool: return (400,'INVALID_FIELD')
    if typ=='TRANSFER':
        if e['rail'] not in {'NPSB','BEFTN','RTGS','INTERNAL'}: return (400,'INVALID_FIELD')
        cp=e['counterparty']
        if not isinstance(cp,dict): return (400,'INVALID_FIELD')
        for k in ('account_id','bank','name','first_seen'):
            if k not in cp: return (400,'MISSING_FIELD')
        if not all(isinstance(cp[k],str) for k in ('account_id','bank','name')): return (400,'INVALID_FIELD')
        if cp['first_seen'] is not None:
            try:
                if not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', cp['first_seen']): return (400,'INVALID_FIELD')
                date.fromisoformat(cp['first_seen'])
            except Exception: return (400,'INVALID_FIELD')
    if typ=='MFS_CASHOUT' and 'memo' in e and e['memo'] is not None and not isinstance(e['memo'],str): return (400,'INVALID_FIELD')
    if typ=='TRANSFER' and 'memo' in e and e['memo'] is not None and not isinstance(e['memo'],str): return (400,'INVALID_FIELD')
    if typ=='CARD_TXN':
        if e['entry_mode'] not in {'ONLINE','POS'}: return (400,'INVALID_FIELD')
        m=e['merchant']
        if not isinstance(m,dict): return (400,'INVALID_FIELD')
        if any(k not in m for k in ('id','category','country')): return (400,'MISSING_FIELD')
        if not all(isinstance(m[k],str) for k in ('id','category','country')): return (400,'INVALID_FIELD')
    if typ=='BENEFICIARY_ADD':
        b=e['beneficiary']
        if not isinstance(b,dict): return (400,'INVALID_FIELD')
        if any(k not in b or b[k] is None for k in ('account_id','bank','name')): return (400,'MISSING_FIELD')
        if not all(isinstance(b[k],str) for k in ('account_id','bank','name')): return (400,'INVALID_FIELD')
    if typ=='ANALYST_VERDICT':
        if type(e['ref_seq']) is not int or e['ref_seq']<1 or e['ref_seq']>=e['seq'] or not isinstance(e['verdict'], str) or e['verdict'] not in {'FRAUD','LEGIT'}: return (400,'INVALID_FIELD')
    if typ=='SESSION_START':
        cfg=e['config']
        if not isinstance(cfg,dict): return (400,'INVALID_FIELD')
        for k in ('night_start','night_end','hold_capacity_per_hour','gap_timeout_ms','accounts','rules'):
            if k not in cfg or cfg[k] is None: return (400,'MISSING_FIELD')
        if type(cfg['hold_capacity_per_hour']) is not int or cfg['hold_capacity_per_hour']<0 or type(cfg['gap_timeout_ms']) is not int or cfg['gap_timeout_ms']<0: return (400,'INVALID_FIELD')
        if not isinstance(cfg['accounts'],list) or not cfg['accounts']: return (400,'INVALID_FIELD')
        try:
            for k in ('night_start','night_end'):
                if not isinstance(cfg[k],str) or not re.fullmatch(TIMESTAMP, cfg[k]): return (400,'INVALID_FIELD')
                datetime.fromisoformat(cfg[k])
        except Exception: return (400,'INVALID_FIELD')
        ids=set(); customer_ids=set()
        for a in cfg['accounts']:
            if not isinstance(a,dict) or any(k not in a for k in ('account_id','customer_id','balance')): return (400,'MISSING_FIELD')
            if not isinstance(a['account_id'],str) or not isinstance(a['customer_id'],str) or type(a['balance']) is not int or a['balance']<0: return (400,'INVALID_FIELD')
            if a['account_id'] in ids or a['customer_id'] in customer_ids: return (400,'INVALID_FIELD')
            ids.add(a['account_id']); customer_ids.add(a['customer_id'])
        if not isinstance(cfg['rules'],dict): return (400,'INVALID_FIELD')
    if typ=='RULES_UPDATE' and not isinstance(e['rules'],dict): return (400,'INVALID_FIELD')
    return None

@app.get('/health')
async def health(): return {'status':'ok'}

@app.post('/decide')
async def decide(request:Request):
    try: e=await request.json()
    except Exception: return err(400,'MALFORMED_JSON')
    bad=validate(e)
    if bad: return err(*bad)
    typ=e['type']; sid=e['session_id']; seq=e['seq']; raw=canonical(e)
    if typ=='SESSION_START':
        if sid in SESSIONS:
            s=SESSIONS[sid]
            old=s.raw_payloads.get(seq)
            if old==raw: return JSONResponse(s.responses[seq][2],status_code=s.responses[seq][1])
            return err(409,'PAYLOAD_MISMATCH')
        try: s=start_session(e)
        except Exception: return err(400,'INVALID_FIELD')
        SESSIONS[sid]=s; CONDITIONS[sid]=asyncio.Condition(s.lock)
        body={'decision':'ACK','reason_codes':['NONE'],'matched_rules':[],'actions':[]}
        status=422 if s.compile_failed else 200
        if s.compile_failed: body={'error':'COMPILATION_FAILED'}
        s.raw_payloads[1]=raw; s.responses[1]=(raw,status,body); s.next_seq=2
        return JSONResponse(body,status_code=status)
    s=SESSIONS.get(sid)
    if s is None: return err(400,'UNKNOWN_SESSION')
    # Account checks happen before the event takes a sequence turn.
    if typ in {'TRANSFER','MFS_CASHOUT','CARD_TXN','BILL_PAY','SALARY_CREDIT','REMITTANCE_IN'}:
        if e['account_id'] not in s.balances: return err(400,'UNKNOWN_ACCOUNT')
        if s.customer_accounts.get(e['customer']['id']) != e['account_id']: return err(400,'INVALID_FIELD')
        if typ=='TRANSFER' and e['rail']=='INTERNAL':
            if e['counterparty'].get('account_id') not in s.balances: return err(400,'UNKNOWN_ACCOUNT')
            if e['counterparty'].get('account_id') == e['account_id']: return err(400,'INVALID_FIELD')
    cond=CONDITIONS[sid]
    async with cond:
        if seq < s.next_seq:
            cached=s.responses.get(seq)
            if cached and cached[0]==raw: return JSONResponse(cached[2],status_code=cached[1])
            if cached: return err(409,'PAYLOAD_MISMATCH')
            return err(409,'STALE_SEQ')
        if seq in s.raw_payloads:
            if s.raw_payloads[seq]!=raw: return err(409,'PAYLOAD_MISMATCH')
            cached=s.responses.get(seq)
            if cached: return JSONResponse(cached[2],status_code=cached[1])
        if seq in s.pending:
            entry=s.pending[seq]
            if entry[0]!=raw: return err(409,'PAYLOAD_MISMATCH')
        else:
            future=asyncio.get_running_loop().create_future()
            entry=(raw,future)
            s.pending[seq]=entry
        target=entry[1]
    # Drive contiguous sequence. If a gap remains, wait exactly configured timeout before giving it up.
    while not target.done():
        async with cond:
            while s.next_seq in s.pending:
                current=s.pending.pop(s.next_seq)
                cur_raw,cur_fut=current
                cur_event=json.loads(cur_raw)
                status,body=process_event(s,cur_event)
                s.raw_payloads[s.next_seq]=cur_raw
                s.responses[s.next_seq]=(cur_raw,status,body)
                s.next_seq+=1
                if not cur_fut.done(): cur_fut.set_result((status,body))
                cond.notify_all()
            if target.done(): break
            if s.pending and min(s.pending)>s.next_seq:
                try: await asyncio.wait_for(cond.wait(),timeout=s.gap_timeout_ms/1000)
                except asyncio.TimeoutError:
                    if s.pending and min(s.pending) > s.next_seq:
                        s.next_seq=min(s.pending)
                    continue
            else:
                try: await asyncio.wait_for(cond.wait(),timeout=7.0)
                except asyncio.TimeoutError: break
    if target.done():
        status,body=target.result(); return JSONResponse(body,status_code=status)
    return err(409,'STALE_SEQ')
