from __future__ import annotations
from datetime import datetime, date
from typing import Any
from .models import Session, Hold, RuleSet
from .rules import compile_ruleset, eval_condition, get_path, MISSING, CompileError

MONEY_IN={'SALARY_CREDIT','REMITTANCE_IN'}
MONEY_OUT={'TRANSFER','MFS_CASHOUT','CARD_TXN','BILL_PAY'}
MONEY=MONEY_IN|MONEY_OUT
OUT_TYPES=MONEY_OUT


def dt(s:str)->datetime: return datetime.fromisoformat(s)
def mins(a:str,b:str)->int: return int((dt(b)-dt(a)).total_seconds()//60)
def hour_key(ts:str)->str: return dt(ts).strftime('%Y-%m-%d-%H')
def _get(e:dict,path:str,default=None):
    v=get_path(e,path)
    return default if v is MISSING else v

def start_session(e:dict)->Session:
    cfg=e['config']; balances={a['account_id']:a['balance'] for a in cfg['accounts']}
    cust={a['customer_id']:a['account_id'] for a in cfg['accounts']}
    failed=False
    try: rs=compile_ruleset(cfg['rules'])
    except CompileError:
        failed=True
        d=cfg['rules'].get('default',{'decision':'APPROVE','reason':'NONE'})
        rs=RuleSet(str(cfg['rules'].get('version','')),d['decision'],d['reason'],[])
    import asyncio
    s=Session(e['session_id'],cfg,balances,cust,rs)
    s.gap_timeout_ms=cfg['gap_timeout_ms']; s.hold_capacity_per_hour=cfg['hold_capacity_per_hour']; s.lock=asyncio.Lock(); s.compile_failed=failed
    return s

def _event_fact(e:dict,key:str):
    if key.startswith('event.'): return get_path(e,key[6:])
    return MISSING

def _all_feature_names(ruleset:RuleSet|None)->list[str]:
    out=[]; seen=set()
    def walk(n):
        if 'fact' in n and n['fact'] not in seen:
            seen.add(n['fact']); out.append(n['fact'])
        for k in ('all','any'):
            for x in n.get(k,[]): walk(x)
        if 'not' in n: walk(n['not'])
    if ruleset:
        for r in ruleset.rules: walk(r.when)
    return out

# Feature specifications: (event types, key path on past/current, window minutes, aggregation, include-current)
OUT={'TRANSFER','MFS_CASHOUT','CARD_TXN','BILL_PAY'}
FEATURES={
 'f.agents_90m':({'MFS_CASHOUT'},'event.account_id',90,'distinct','event.agent_id',True),
 'f.bills_20m':({'BILL_PAY'},'event.account_id',20,'count',None,False),
 'f.card_30m':({'CARD_TXN'},'event.card_id',30,'count',None,False),
 'f.card_cnt_5m':({'CARD_TXN'},'event.card_id',5,'count',None,False),
 'f.card_count_10m':({'CARD_TXN'},'event.card_id',10,'count',None,False),
 'f.card_max_120m':({'CARD_TXN'},'event.card_id',120,'max','event.amount',True),
 'f.card_max_30m':({'CARD_TXN'},'event.card_id',30,'max','event.amount',False),
 'f.card_txn_15m':({'CARD_TXN'},'event.card_id',15,'count',None,False),
 'f.cash_count_60m':({'MFS_CASHOUT'},'event.customer.id',60,'count',None,False),
 'f.cash_max_45m':({'MFS_CASHOUT'},'event.account_id',45,'max','event.amount',False),
 'f.cashouts_10m':({'MFS_CASHOUT'},'event.account_id',10,'count',None,False),
 'f.cp_senders_30m':({'TRANSFER'},'event.counterparty.account_id',30,'distinct','event.account_id',True),
 'f.cust_amt_60m':({'TRANSFER','LOGIN'},'event.customer.id',60,'sum','event.amount',False),
 'f.dev_big_60m':({'TRANSFER','MFS_CASHOUT'},'event.device_id',60,'count_ge','event.amount',False,10000),
 'f.dev_fail_30m':({'LOGIN'},'event.device_id',30,'count_false','event.success',False),
 'f.dev_people_60m':({'LOGIN','TRANSFER'},'event.device_id',60,'distinct','event.customer.id',False),
 'f.devices_60m':({'LOGIN'},'event.customer.id',60,'distinct','event.device_id',False),
 'f.failed_25m':({'LOGIN'},'event.customer.id',25,'count_false','event.success',False),
 'f.last_memo':({'TRANSFER'},'event.account_id',None,'last','event.memo',False),
 'f.last_out_memo':({'TRANSFER','MFS_CASHOUT'},'event.account_id',None,'last','event.memo',False),
 'f.last_reset_method':({'PASSWORD_RESET'},'event.customer.id',None,'last','event.method',False),
 'f.mins_since_device_change':({'DEVICE_CHANGE'},'event.customer.id',None,'since',None,False),
 'f.mins_since_fail':({'LOGIN'},'event.customer.id',None,'since_false',None,False),
 'f.mins_since_login':({'LOGIN'},'event.customer.id',None,'since_true',None,False),
 'f.mins_since_out':(OUT,'event.account_id',None,'since',None,False),
 'f.mins_since_reset':({'PASSWORD_RESET'},'event.customer.id',None,'since',None,False),
 'f.mins_since_sim_swap':({'SIM_SWAP'},'event.customer.id',None,'since',None,False),
 'f.new_device':({'DEVICE_CHANGE'},'event.customer.id',None,'last','event.new_device_id',False),
 'f.out_cnt_60m':(OUT,'event.account_id',60,'count',None,False),
 'f.out_new_sum_90m':({'TRANSFER'},'event.account_id',90,'sum_new_transfer','event.amount',False),
 'f.out_sum_30m_inc':(OUT,'event.account_id',30,'sum','event.amount',True),
 'f.payers_60m':({'TRANSFER'},'event.counterparty.account_id',60,'distinct','event.account_id',False),
 'f.senders_15m':({'TRANSFER'},'event.counterparty.account_id',15,'distinct','event.account_id',True),
 'f.senders_to_cp_60m':({'TRANSFER'},'event.counterparty.account_id',60,'distinct','event.account_id',True),
 'f.small_card_10m':({'CARD_TXN'},'event.card_id',10,'count_le','event.amount',False,100),
 'f.tr_max_60m':({'TRANSFER'},'event.account_id',60,'max','event.amount',False),
}
for n in (10,15,20,25,30): FEATURES[f'f.out_count_{n}m']=(OUT,'event.account_id',n,'count',None,False)
for n in (15,30,60,90): FEATURES[f'f.out_sum_{n}m']=(OUT,'event.account_id',n,'sum','event.amount',False)
for n in (20,30,45,60): FEATURES[f'f.failed_logins_{n}m']=({'LOGIN'},'event.customer.id',n,'count_false','event.success',False)


def _key(e,path): return get_path(e,path[6:]) if path.startswith('event.') else MISSING

def feature_value(s:Session,e:dict,name:str):
    spec=FEATURES.get(name)
    if not spec: return MISSING
    types,keypath,window,agg,valpath,inc,*extra=spec
    key=_key(e,keypath)
    if key is MISSING or key is None: return MISSING
    now=dt(e['ts'])
    candidates=[]
    for p in s.history:
        if p.get('type') not in types: continue
        pk=_key(p,keypath)
        if pk is MISSING or type(pk)!=type(key) or pk!=key: continue
        pt=dt(p['ts'])
        if pt>now: continue
        if window is not None and pt < now.replace() - __import__('datetime').timedelta(minutes=window): continue
        if agg=='count_false' and p.get('success') is not False: continue
        if agg=='count_ge' and (type(_key(p,valpath)) is not int or _key(p,valpath)<extra[0]): continue
        if agg=='count_le' and (type(_key(p,valpath)) is not int or _key(p,valpath)>extra[0]): continue
        if agg=='sum_new_transfer' and not (_get(p,'counterparty.first_seen') is MISSING or _get(p,'counterparty.first_seen') is None): continue
        candidates.append(p)
    if inc and e.get('type') in types:
        # For current-inclusive definitions, include current event if it meets the same key/window/filter.
        if agg=='count_ge' and (type(_key(e,valpath)) is not int or _key(e,valpath)<extra[0]): pass
        elif agg=='count_le' and (type(_key(e,valpath)) is not int or _key(e,valpath)>extra[0]): pass
        elif agg=='sum_new_transfer' and not (_get(e,'counterparty.first_seen') is MISSING or _get(e,'counterparty.first_seen') is None): pass
        else: candidates.append(e)
    if agg=='last':
        if not candidates: return MISSING
        return _key(max(candidates,key=lambda x:(dt(x['ts']), x['seq'])),valpath)
    if agg in ('since','since_false','since_true'):
        if agg=='since_false': candidates=[x for x in candidates if x.get('success') is False]
        if agg=='since_true': candidates=[x for x in candidates if x.get('success') is True]
        if not candidates: return MISSING
        return int((now-dt(max(candidates,key=lambda x:dt(x['ts']))['ts'])).total_seconds()//60)
    if agg=='distinct':
        vals=[]
        for x in candidates:
            v=_key(x,valpath)
            if v is not MISSING and not any(type(v)==type(y) and v==y for y in vals): vals.append(v)
        return len(vals)
    if agg in ('count','count_false','count_ge','count_le'): return len(candidates)
    vals=[_key(x,valpath) for x in candidates]
    vals=[v for v in vals if type(v) is int]
    if agg in ('sum', 'sum_new_transfer'): return sum(vals)
    if agg=='max': return max(vals) if vals else MISSING
    return MISSING


def build_facts(s:Session,e:dict,rs:RuleSet):
    names=_all_feature_names(rs); facts={}
    for name in names:
        if name.startswith('event.'):
            v=get_path(e,name[6:])
        elif name.startswith('f.'):
            v=feature_value(s,e,name)
        elif name=='account.balance':
            v=s.balances.get(e.get('account_id'),MISSING) if e['type'] in MONEY_OUT else MISSING
        elif name=='txn.hour': v=dt(e['ts']).hour if e['type'] in MONEY_OUT else MISSING
        elif name=='txn.geo_is_home':
            v=(e.get('geo')==_get(e,'customer.home_geo')) if e['type'] in {'TRANSFER','MFS_CASHOUT'} else MISSING
        elif name=='txn.amount_pct_of_monthly_avg':
            v=(e['amount']*100//max(1,_get(e,'customer.avg_monthly_out',0))) if e['type'] in MONEY_OUT else MISSING
        elif name=='counterparty.is_new': v=(e['counterparty'].get('first_seen') is None) if e['type']=='TRANSFER' else MISSING
        elif name=='counterparty.first_seen_days':
            fs=_get(e,'counterparty.first_seen')
            v=(date.fromisoformat(e['ts'][:10])-date.fromisoformat(fs)).days if e['type']=='TRANSFER' and fs else MISSING
        elif name=='counterparty.confirmed_fraud':
            v=(e['counterparty']['account_id'] in s.confirmed_fraud) if e['type']=='TRANSFER' else MISSING
        elif name=='counterparty.mins_since_beneficiary_add':
            if e['type']!='TRANSFER': v=MISSING
            else:
                match=[x for x in s.beneficiary_adds if _get(x,'customer.id')==_get(e,'customer.id') and _get(x,'beneficiary.account_id')==_get(e,'counterparty.account_id') and dt(x['ts'])<=dt(e['ts'])]
                v=int((dt(e['ts'])-dt(max(match,key=lambda x:dt(x['ts']))['ts'])).total_seconds()//60) if match else MISSING
        else: v=MISSING
        facts[name]=None if v is MISSING else v
    return facts


def _eval_rules(s:Session,e:dict):
    rs=s.ruleset
    if rs is None: return 'APPROVE','NONE',[],['NONE'],{},False
    facts=build_facts(s,e,rs)
    decision,reason=rs.default_decision,rs.default_reason
    matched=[]; reasons=[]; freeze=False
    for r in rs.rules:
        if eval_condition(r.when,{k:(MISSING if v is None else v) for k,v in facts.items()}):
            matched.append(r.id); reasons.append(r.reason); decision,reason=r.decision,r.reason
            freeze=freeze or (r.decision=='DECLINE' and r.freeze)
            if r.stop: break
    response_facts={k:v for k,v in facts.items() if not k.startswith('event.')}
    return decision,reason,matched,(reasons if reasons else [rs.default_reason]),response_facts,freeze


def process_event(s:Session,e:dict)->tuple[int,dict]:
    typ=e['type']; seq=e['seq']
    ack={'decision':'ACK','reason_codes':['NONE'],'matched_rules':[],'actions':[]}
    if typ=='SESSION_START': return 200,ack
    if typ=='RULES_UPDATE':
        try: s.ruleset=compile_ruleset(e['rules'])
        except CompileError: return 422,{'error':'COMPILATION_FAILED'}
        return 200,ack
    if typ=='SESSION_END': s.ended=True; return 200,ack
    if typ=='BENEFICIARY_ADD': s.beneficiary_adds.append(e); s.history.append(e); return 200,ack
    if typ=='ANALYST_VERDICT':
        h=s.holds.get(e['ref_seq'])
        if h and not h.resolved:
            if e['verdict']=='FRAUD': s.balances[h.account_id]+=h.amount
            else:
                if h.event['type']=='TRANSFER' and h.event.get('rail')=='INTERNAL':
                    cp=h.event['counterparty']['account_id']; s.balances[cp]+=h.amount
            h.resolved=True
        if e['verdict']=='FRAUD':
            ev=next((x for x in s.history if x['seq']==e['ref_seq']),None)
            if ev and ev['type']=='TRANSFER': s.confirmed_fraud.add(ev['counterparty']['account_id'])
        s.history.append(e); return 200,ack
    if typ in MONEY:
        account=e['account_id']; amount=e['amount']
        if typ in MONEY_IN:
            s.balances[account]+=amount
            resp={**ack,'decision':'APPROVE','balance_after':s.balances[account],'explanation':'APPROVE: incoming funds credited; no fraud rules were evaluated.'}
            s.history.append(e); return 200,resp
        if account in s.frozen:
            resp={'decision':'DECLINE','reason_codes':['ACCOUNT_FROZEN'],'matched_rules':[],'actions':[],'balance_after':s.balances[account],'explanation':'DECLINE: account is frozen.'}
        elif s.balances[account]<amount:
            resp={'decision':'DECLINE','reason_codes':['INSUFFICIENT_FUNDS'],'matched_rules':[],'actions':[],'balance_after':s.balances[account],'explanation':'DECLINE: insufficient available balance.'}
        else:
            decision,reason,matched,codes,facts,freeze=_eval_rules(s,e)
            final=decision
            hk=hour_key(e['ts'])
            if final=='HOLD' and s.hold_usage.get(hk,0)>=s.hold_capacity_per_hour:
                final='APPROVE'; codes=['HOLD_CAPACITY_EXCEEDED']
            if final=='HOLD': s.hold_usage[hk]=s.hold_usage.get(hk,0)+1
            if final=='DECLINE' and freeze:
                actions=[{'type':'FREEZE','account_id':account}]; s.frozen.add(account)
            else: actions=[]
            if final=='APPROVE':
                s.balances[account]-=amount
                if typ=='TRANSFER' and e.get('rail')=='INTERNAL': s.balances[e['counterparty']['account_id']]+=amount
            elif final=='HOLD':
                s.balances[account]-=amount
                s.holds[seq]=Hold(seq,account,amount,e,{})
            # DECLINE leaves balance untouched.
            def fmt(v):
                if v is True: return 'true'
                if v is False: return 'false'
                if v is None: return 'null'
                return str(v)
            rule_label=', '.join(matched) if matched else 'default'
            fact_text=', '.join(f'{k}={fmt(v)}' for k,v in facts.items())
            resp={'decision':final,'reason_codes':codes,'matched_rules':matched,'actions':actions,'balance_after':s.balances[account],'facts':facts,
                  'explanation':f"{final} by {rule_label} ({reason}); facts: {fact_text}."}
            if seq in s.holds: s.holds[seq].response=resp
        s.history.append(e); return 200,resp
    s.history.append(e); return 200,ack
