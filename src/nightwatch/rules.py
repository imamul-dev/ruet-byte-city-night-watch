from __future__ import annotations
import re, unicodedata
from typing import Any
from .models import CompiledRule, RuleSet

REASON_PHRASES = {
    'account takeover':'ACCOUNT_TAKEOVER', 'mule activity':'MULE_ACTIVITY',
    'social engineering scam':'SOCIAL_ENGINEERING_SCAM', 'card testing':'CARD_TESTING',
    'dormant reactivation':'DORMANT_REACTIVATION', 'no fraud reason':'NONE'
}
DECISION_RE = [(r'\b(?:approve it|approve)\b','APPROVE'),(r'\b(?:hold it|hold it for the analysts|hold)\b','HOLD'),(r'\b(?:decline it|decline)\b','DECLINE')]

# Phrases are deliberately specific: unknown or ambiguous language must fail compilation,
# never silently become an extra fraud rule.
ALIASES: dict[str,str] = {
 'the customer\'s sim was swapped':'f.mins_since_sim_swap',
 'their sim was swapped':'f.mins_since_sim_swap',
 'the latest sim swap':'f.mins_since_sim_swap',
 "the customer's latest sim swap":'f.mins_since_sim_swap',
 'minutes since the latest sim swap':'f.mins_since_sim_swap',
 'failed to log in':'f.failed_logins_{N}m',
 'the customer has failed to log in':'f.failed_logins_{N}m',
 'the account has already sent':'f.out_count_{N}m',
 'this account already made':'f.out_count_{N}m',
 'failed logins':'f.failed_logins_{N}m',
 'the number of failed logins by this customer':'f.failed_logins_{N}m',
 'the number of failed logins':'f.failed_logins_{N}m',
 'outgoing payments':'f.out_count_{N}m',
 'the number of outgoing payments':'f.out_count_{N}m',
 'the number of outgoing payments from this account':'f.out_count_{N}m',
 'the sum of outgoing payments from this account':'f.out_sum_{N}m',
 'the total amount of outgoing payments from this account':'f.out_sum_{N}m',
 'the account id':'event.account_id',
 'the amount':'event.amount',
 'this transfer amount':'event.amount',
 "it's a transfer to a payee they have never paid before":'counterparty.is_new',
 "it's a transfer to a payee this customer has never paid before":'counterparty.is_new',
 'the payee this customer has never paid before':'counterparty.is_new',
 'a payee they have never paid before':'counterparty.is_new',
 'the payee is new':'counterparty.is_new',
 'the account balance':'account.balance',
 'available balance':'account.balance',
 'the transaction hour':'txn.hour',
 'the hour':'txn.hour',
 'the transaction was made from home':'txn.geo_is_home',
 'the location is the customer\'s home':'txn.geo_is_home',
 'the amount as a percentage of average monthly outgoing':'txn.amount_pct_of_monthly_avg',
 'the customer segment':'event.customer.segment',
 'the customer\'s segment':'event.customer.segment',
 'the customer\'s age band':'event.customer.age_band',
 'the customer\'s account age in days':'event.customer.account_age_days',
 'days since the customer was last active':'event.customer.last_active_days',
 'the customer\'s usual city or district':'event.customer.home_geo',
 'the event memo':'event.memo',
 'the last transfer memo':'f.last_memo',
 'the last outgoing payment memo':'f.last_out_memo',
 'the device used':'event.device_id',
 'the transfer rail':'event.rail',
 'the payee account':'event.counterparty.account_id',
 'the payee\'s bank':'event.counterparty.bank',
 'the payee\'s name':'event.counterparty.name',
 'the merchant category':'event.merchant.category',
 'the merchant country':'event.merchant.country',
 'the card used':'event.card_id',
 'the biller category':'event.biller_category',
 'the password reset method':'event.method',
 'the last password reset method':'f.last_reset_method',
 'the customer\'s latest device':'f.new_device',
 'minutes since the last device change':'f.mins_since_device_change',
 'minutes since the last failed login':'f.mins_since_fail',
 'minutes since the last successful login':'f.mins_since_login',
 'minutes since the last outgoing payment':'f.mins_since_out',
 'minutes since the last password reset':'f.mins_since_reset',
 'minutes since the last beneficiary was added':'counterparty.mins_since_beneficiary_add',
 'the payee has been confirmed as a fraudster':'counterparty.confirmed_fraud',

 "the customer's last active days":'event.customer.last_active_days',
 'days since this customer was last active':'event.customer.last_active_days',
 'the number of days since this account was opened':'event.customer.account_age_days',
 "the customer's home city or district":'event.customer.home_geo',
 'the average monthly outgoing':'event.customer.avg_monthly_out',
 'the payee first seen date':'event.counterparty.first_seen',
 'the first-seen date of the payee':'event.counterparty.first_seen',
 'the login success status':'event.success',
 "the analyst's verdict":'event.verdict',
 'the sequence number of the earlier event':'event.ref_seq',
 'the memo of the latest earlier transfer':'f.last_memo',
 'the memo of the latest earlier transfer or MFS cash-out':'f.last_out_memo',
 'the method of the latest earlier password reset':'f.last_reset_method',
 'the new device id from the latest device change':'f.new_device',
 "the amount as a percentage of the customer's average monthly outgoing":'txn.amount_pct_of_monthly_avg',
 'the amount as a percentage of average monthly outgoing':'txn.amount_pct_of_monthly_avg',
 "whether the transaction location is the customer's home":'txn.geo_is_home',
 "whether the transaction geo is the customer's home":'txn.geo_is_home',
 'how many days ago the customer first paid this payee':'counterparty.first_seen_days',
 'the full minutes since this customer added this payee as a beneficiary':'counterparty.mins_since_beneficiary_add',
 'the number of different agents among earlier MFS cash-outs from the same account':'f.agents_90m',
 'the number of different payers who sent transfers to the same payee':'f.payers_60m',
 'the number of different senders who transferred to the same payee':'f.senders_to_cp_60m',
 'the number of different senders who paid the same payee':'f.cp_senders_30m',
 'the largest amount of an earlier transfer from the same account':'f.tr_max_60m',
 'the largest amount of an earlier card payment on the same card':'f.card_max_30m',
 'the largest amount of a card payment on the same card':'f.card_max_120m',
 'the largest amount of an earlier MFS cash-out from the same account':'f.cash_max_45m',
 'the number of small card payments on the same card':'f.small_card_10m',
 'the sum of amounts from earlier transfers to new payees':'f.out_new_sum_90m',
 'the sum of outgoing transaction amounts from the same account':'f.out_sum_{N}m',
 'the number of earlier outgoing payments from the same account':'f.out_count_{N}m',
 'the number of earlier failed logins by the same customer':'f.failed_logins_{N}m',

 'the number of failed logins':'f.failed_logins_{N}m',
 'the number of outgoing payments':'f.out_count_{N}m',
 'the sum of outgoing payments':'f.out_sum_{N}m',
 'the total outgoing payments amount':'f.out_sum_{N}m',
 'the number of different MFS agents':'f.agents_90m',
 'the number of bill payments':'f.bills_20m',
 'the number of card payments':'f.card_count_10m',
 'the largest card payment':'f.card_max_30m',
 'the number of cash-outs by this customer':'f.cash_count_60m',
 'the largest cash-out amount':'f.cash_max_45m',
 'the number of cash-outs':'f.cashouts_10m',
 'the number of different payers':'f.payers_60m',
 'the total amount of transfers and logins':'f.cust_amt_60m',
 'the number of large transactions from the same device':'f.dev_big_60m',
 'the number of failed logins from the same device':'f.dev_fail_30m',
 'the number of customers using the same device':'f.dev_people_60m',
 'the number of devices used by this customer':'f.devices_60m',
 'the number of small card transactions':'f.small_card_10m',
 'the largest transfer':'f.tr_max_60m',
 'the latest device added':'f.new_device',
 'the last device change':'f.mins_since_device_change',
 'minutes since the last SIM replacement':'f.mins_since_sim_swap',
 'minutes since the customer last changed device':'f.mins_since_device_change',
 'minutes since the customer last failed to log in':'f.mins_since_fail',
 'minutes since the customer last logged in successfully':'f.mins_since_login',
 'minutes since the account last sent money':'f.mins_since_out',
 'minutes since the customer last reset the password':'f.mins_since_reset',
 'this event is a transfer':'event.type', 'this is a transfer':'event.type', "it's a transfer":'event.type',
 'this event is a card payment':'event.type', 'this is a card payment':'event.type', "it's a card payment":'event.type',
 'this event is an MFS cash-out':'event.type', 'this is an MFS cash-out':'event.type', "it's an MFS cash-out":'event.type',
 'this event is a bill payment':'event.type', 'this is a bill payment':'event.type', "it's a bill payment":'event.type',
 'this event is a login':'event.type', 'this is a login':'event.type', "it's a login":'event.type',
 'this is a SIM swap':'event.type', 'this is a device change':'event.type',
 'this is a password reset':'event.type', 'this is a beneficiary add':'event.type',
 'this is a salary credit':'event.type', 'this is an incoming remittance':'event.type',
 'this is an analyst verdict':'event.type',
 'the login result':'event.success', 'the login succeeded':'event.success', 'whether the login failed':'event.success',
 'the device before the change':'event.old_device_id', 'the device after the change':'event.new_device_id',
 'the time of day':'txn.hour', 'the hour of the transaction':'txn.hour',
 "whether the transaction is at the customer's home location":'txn.geo_is_home',
 'whether this transfer is to a new payee':'counterparty.is_new',
 'whether the payee is a confirmed fraudster':'counterparty.confirmed_fraud',
 'the number of days since this customer first paid this payee':'counterparty.first_seen_days',
 'the number of minutes since this payee was added as a beneficiary':'counterparty.mins_since_beneficiary_add',

 'the event type':'event.type', 'this event type':'event.type',
 'the transaction amount':'event.amount', 'the amount of this transaction':'event.amount',
 'the customer identifier':'event.customer.id', 'the customer':'event.customer.id',
 'the customer segment':'event.customer.segment', 'the customer age band':'event.customer.age_band',
 'the age band':'event.customer.age_band', 'the account age in days':'event.customer.account_age_days',
 'the number of days since the account was opened':'event.customer.account_age_days',
 'the customer last active days':'event.customer.last_active_days',
 'the average monthly outgoing amount':'event.customer.avg_monthly_out',
 "the customer's average monthly outgoing amount":'event.customer.avg_monthly_out',
 'the customer home location':'event.customer.home_geo', 'the usual home city or district':'event.customer.home_geo',
 'the transaction location':'event.geo', 'the location where the transaction was made':'event.geo',
 'the device':'event.device_id', 'the device identifier':'event.device_id',
 'the payment rail':'event.rail', 'the transfer method':'event.rail', 'the rail':'event.rail',
 'the customer memo':'event.memo', 'the memo':'event.memo',
 'the counterparty account':'event.counterparty.account_id', 'the beneficiary account':'event.counterparty.account_id',
 'the counterparty bank':'event.counterparty.bank', 'the counterparty name':'event.counterparty.name',
 'the date the customer first paid this payee':'event.counterparty.first_seen',
 'the MFS agent':'event.agent_id', 'the agent':'event.agent_id',
 'the card':'event.card_id', 'the merchant':'event.merchant.id',
 "the merchant's category":'event.merchant.category', "the merchant's country":'event.merchant.country',
 'the card entry mode':'event.entry_mode', 'the entry mode':'event.entry_mode',
 'the bill category':'event.biller_category', 'the biller':'event.biller_category',
 'the salary source':'event.source', 'the remittance source country':'event.source_country',
 'whether the login succeeded':'event.success', 'whether the login was successful':'event.success',
 'the old device':'event.old_device_id', 'the new device':'event.new_device_id',
 'the reset method':'event.method', 'the beneficiary account id':'event.beneficiary.account_id',
 'the beneficiary bank':'event.beneficiary.bank', 'the beneficiary name':'event.beneficiary.name',
 'the earlier event sequence number':'event.ref_seq', 'the analyst verdict':'event.verdict',
 'the number of different MFS agents used by the same account in the last 90 minutes':'f.agents_90m',
 'the number of bill payments from the same account in the last 20 minutes':'f.bills_20m',
 'the number of card payments on the same card in the last 30 minutes':'f.card_30m',
 'the number of card payments on the same card in the last 5 minutes':'f.card_cnt_5m',
 'the number of card payments on the same card in the last 10 minutes':'f.card_count_10m',
 'the largest card payment amount on the same card in the last 120 minutes':'f.card_max_120m',
 'the largest earlier card payment amount on the same card in the last 30 minutes':'f.card_max_30m',
 'the number of card transactions on the same card in the last 15 minutes':'f.card_txn_15m',
 'the number of MFS cash-outs by the same customer in the last 60 minutes':'f.cash_count_60m',
 'the largest MFS cash-out amount from the same account in the last 45 minutes':'f.cash_max_45m',
 'the number of MFS cash-outs from the same account in the last 10 minutes':'f.cashouts_10m',
 'the number of different senders to the same payee in the last 30 minutes':'f.cp_senders_30m',
 'the total amount transferred or logged in by the same customer in the last 60 minutes':'f.cust_amt_60m',
 'the number of large transfers or cash-outs from the same device in the last 60 minutes':'f.dev_big_60m',
 'the number of failed logins on the same device in the last 30 minutes':'f.dev_fail_30m',
 'the number of different customers using the same device in the last 60 minutes':'f.dev_people_60m',
 'the number of different devices used by the same customer in the last 60 minutes':'f.devices_60m',
 'the number of failed logins by the same customer in the last 25 minutes':'f.failed_25m',
 'the last transfer memo from this account':'f.last_memo',
 'the last outgoing payment memo from this account':'f.last_out_memo',
 'the last password reset method used by this customer':'f.last_reset_method',
 'the time since the last device change':'f.mins_since_device_change',
 'the time since the last failed login':'f.mins_since_fail',
 'the time since the last successful login':'f.mins_since_login',
 'the time since the last outgoing payment':'f.mins_since_out',
 'the time since the last password reset':'f.mins_since_reset',
 'the time since the last SIM swap':'f.mins_since_sim_swap',
 'the latest new device for this customer':'f.new_device',
 'the number of outgoing payments from this account in the last 60 minutes':'f.out_cnt_60m',
 'the sum of transfers to new payees from this account in the last 90 minutes':'f.out_new_sum_90m',
 'the total outgoing amount from this account in the last 30 minutes including this event':'f.out_sum_30m_inc',
 'the number of different customers who paid this payee in the last 60 minutes':'f.payers_60m',
 'the number of different senders to this payee in the last 15 minutes':'f.senders_15m',
 'the number of different senders to this counterparty in the last 60 minutes':'f.senders_to_cp_60m',
 'the number of small card payments on this card in the last 10 minutes':'f.small_card_10m',
 'the largest transfer amount from this account in the last 60 minutes':'f.tr_max_60m',
}

# Explicit keyword windows supported by the published keyword table.
WINDOWS = {
 'f.failed_logins_{N}m': {20,30,45,60},
 'f.out_count_{N}m': {10,15,20,25,30},
 'f.out_sum_{N}m': {15,30,60,90},
}

class CompileError(ValueError): pass

def _norm(s:str)->str:
    return re.sub(r'\s+',' ',s.strip().lower())

def _split_top(s:str, word:str)->list[str]:
    # Split on a connective only outside quotes and nested parentheses/brackets.
    out=[]; start=0; depth=0; quote=False; i=0
    pat=re.compile(r'\b'+re.escape(word)+r'\b',re.I)
    while i<len(s):
        c=s[i]
        if c=='"': quote=not quote
        elif not quote:
            if c in '([': depth+=1
            elif c in ')]': depth=max(0,depth-1)
            elif depth==0:
                m=pat.match(s,i)
                if m:
                    if word.lower()=='or' and re.match(r'\s+(?:more|less)\b',s[m.end():],re.I):
                        i=m.end(); continue
                    out.append(s[start:i].strip(' ,;:')); start=m.end(); i=m.end(); continue
        i+=1
    if not out: return [s.strip()]
    out.append(s[start:].strip(' ,;:'))
    return [x for x in out if x]


def _split_commas(s:str)->list[str]:
    out=[]; start=0; depth=0; quote=False
    for i,c in enumerate(s):
        if c=='\"': quote=not quote
        elif not quote:
            if c in '([': depth+=1
            elif c in ')]': depth=max(0,depth-1)
            elif c==',' and depth==0:
                out.append(s[start:i].strip(' ,;:')); start=i+1
    out.append(s[start:].strip(' ,;:'))
    return [x for x in out if x]

def _value(s:str, fact:str)->Any:
    s=s.strip().rstrip(' .;')
    s=re.sub(r'^the number\s+','',s,flags=re.I)
    s=re.sub(r'^the string\s+','',s,flags=re.I)
    if s.lower()=='true': return True
    if s.lower()=='false': return False
    if s.lower()=='null': return None
    if re.fullmatch(r'-?\d+',s): return int(s)
    if s.startswith('"') and s.endswith('"'): return s[1:-1]
    enums={'transfer':'TRANSFER','login':'LOGIN','device change':'DEVICE_CHANGE','SIM swap':'SIM_SWAP','password reset':'PASSWORD_RESET','beneficiary add':'BENEFICIARY_ADD','MFS cash-out':'MFS_CASHOUT','card payment':'CARD_TXN','bill payment':'BILL_PAY','salary credit':'SALARY_CREDIT','incoming remittance':'REMITTANCE_IN','analyst verdict':'ANALYST_VERDICT','elderly':'ELDERLY','student':'STUDENT','salaried':'SALARIED','business':'BUSINESS','expat family':'EXPAT_FAMILY','general':'GENERAL','elderly customers':'ELDERLY','students':'STUDENT','salaried customers':'SALARIED',
           'business customers':'BUSINESS','expat families':'EXPAT_FAMILY','general customers':'GENERAL',
           'aged 60 or more':'60+','aged 18 to 25':'18-25','aged 26 to 35':'26-35',
           'aged 36 to 45':'36-45','aged 46 to 59':'46-59',
           'sent by RTGS':'RTGS','sent by NPSB':'NPSB','sent by BEFTN':'BEFTN','sent internally':'INTERNAL','transfer via NPSB':'NPSB','transfer via BEFTN':'BEFTN','transfer via RTGS':'RTGS','internal transfer':'INTERNAL',
           'online':'ONLINE','at a point of sale':'POS','FRAUD':'FRAUD','LEGIT':'LEGIT'}
    return enums.get(s, s)

def _list_values(s:str, fact:str)->list[Any]:
    body=re.sub(r'^\s*(?:these\s*:\s*)?','',s.strip(),flags=re.I)
    parts=_split_commas(body)
    if len(parts)==1:
        parts=_split_top(body,'or')
        if len(parts)==1: parts=_split_top(body,'and')
    values=[]
    for part in parts:
        part=part.strip(' :;,.')
        if part: values.append(_value(part,fact))
    return values

def _leaf(text:str)->dict[str,Any]:
    t=text.strip().rstrip(' .;')
    neg=False
    m=re.match(r'^(?:it is not the case that|it is not true that)\s+(.+)$',t,re.I)
    if m: return {'not':_leaf(m.group(1))}
    # Parse a phrase to exactly one known keyword.
    nt=_norm(t)
    fact=None; rest=''
    for alias,key in sorted(ALIASES.items(),key=lambda x:len(x[0]),reverse=True):
        a=_norm(alias)
        if nt.startswith(a):
            fact=key; rest=t[len(alias):].strip(); break
    if fact is None:
        if re.search(r'is missing or null',t,re.I): return {'fact':'__undefined__','op':'is_missing','value':None}
        # The published language explicitly says undefined keywords are missing facts.
        return {'fact':'__undefined__','op':'eq','value':None}
    if fact=='counterparty.is_new' and not rest: return {'fact':fact,'op':'eq','value':True}
    if fact=='txn.geo_is_home' and not rest: return {'fact':fact,'op':'eq','value':True}
    if fact=='counterparty.confirmed_fraud' and not rest: return {'fact':fact,'op':'eq','value':True}
    if fact=='event.success' and not rest: return {'fact':fact,'op':'eq','value':('failed' not in alias.lower())}
    if fact=='event.type' and not rest:
        event_names={'transfer':'TRANSFER','card payment':'CARD_TXN','MFS cash-out':'MFS_CASHOUT','bill payment':'BILL_PAY','login':'LOGIN','SIM swap':'SIM_SWAP','device change':'DEVICE_CHANGE','password reset':'PASSWORD_RESET','beneficiary add':'BENEFICIARY_ADD','salary credit':'SALARY_CREDIT','incoming remittance':'REMITTANCE_IN','analyst verdict':'ANALYST_VERDICT'}
        value=next((v for phrase,v in event_names.items() if phrase.lower() in alias.lower()),None)
        if value: return {'fact':fact,'op':'eq','value':value}
    # Window number is part of feature identity, not comparison value.
    if '{N}' in fact:
        n=re.search(r'\b(10|15|20|25|30|45|60|90)\s+minutes?\b',rest,re.I)
        if not n:
            n=re.search(r'\b(10|15|20|25|30|45|60|90)\s+minutes?\b',t,re.I)
        if not n: return {'fact':'__undefined__','op':('is_missing' if 'is missing or null' in nt else 'eq'),'value':None}
        template=fact
        if int(n.group(1)) not in WINDOWS.get(template,set()): return {'fact':'__undefined__','op':('is_missing' if 'is missing or null' in nt else 'eq'),'value':None}
        fact=fact.replace('{N}',n.group(1))
    if re.search(r'\b(is missing or null)\b',rest,re.I): return {'fact':fact,'op':'is_missing','value':None}
    if re.search(r'\b(is none of|is none of these)\b',rest,re.I):
        mm=re.search(r'\bis none of(?: these)?\b(.*)$',rest,re.I)
        vals=_list_values(mm.group(1) if mm else rest,fact)
        return {'fact':fact,'op':'not_in','value':vals}
    if re.search(r'\b(is one of|is one of these)\b',rest,re.I):
        mm=re.search(r'\bis one of(?: these)?\b(.*)$',rest,re.I)
        vals=_list_values(mm.group(1) if mm else rest,fact)
        return {'fact':fact,'op':'in','value':vals}
    if re.search(r'\bcontains any of these, ignoring case\b',rest,re.I):
        mm=re.search(r'\bcontains any of these, ignoring case\s*:?\s*(.*)$',rest,re.I)
        vals=_list_values(mm.group(1) if mm else rest,fact)
        return {'fact':fact,'op':'contains_any','value':vals}
    # Relative-time wording: “was swapped 60 minutes ago or less”.
    if fact=='f.mins_since_sim_swap' and re.search(r'\b(\d+)\s+minutes?\s+ago\s+or\s+less',rest,re.I):
        v=int(re.search(r'\b(\d+)\s+minutes?',rest,re.I).group(1))
        return {'fact':fact,'op':'lte','value':v}
    if fact == "event.customer.age_band" and rest.lower() == "is aged 60 or more":
        return {"fact": fact, "op": "eq", "value": "60+"}
    # Numeric bounds can put the number before the boundary phrase (“1 or more”).
    mm=re.search(r'(-?\d+)\s+(?:Taka\s+)?or more\b',rest,re.I)
    if mm: return {'fact':fact,'op':'gte','value':int(mm.group(1))}
    mm=re.search(r'(-?\d+)\s+(?:Taka\s+)?or less\b',rest,re.I)
    if mm: return {'fact':fact,'op':'lte','value':int(mm.group(1))}
    ops=[(r'\bis not equal to\s+(.+)$|\bis something other than\s+(.+)$','neq'),
         (r'\bis equal to\s+(.+)$|\bequals?\s+(.+)$','eq'),
         (r'\bat least\s+(-?\d+)','gte'),(r'\bno more than\s+(-?\d+)','lte'),
         (r'\bmore than\s+(-?\d+)','gt'),(r'\bless than\s+(-?\d+)','lt'),
         (r'\bis\s+(-?\d+)\b','eq'),(r'\bis\s+(true|false|null)\b','eq'),
         (r'\bis\s+("[^"]*")','eq'),(r'\bis\s+(?:a|an )?([A-Za-z][A-Za-z0-9_+ -]*)$','eq')]
    for pat,op in ops:
        mm=re.search(pat,rest,re.I)
        if mm:
            valtxt=next((g for g in mm.groups() if g is not None),None) if mm.lastindex else mm.group(0)
            if op in ('eq','neq') and valtxt and not re.fullmatch(r'-?\d+',valtxt.strip()):
                valtxt=valtxt.strip()
            v=_value(valtxt,fact)
            return {'fact':fact,'op':op,'value':v}
    # Natural language special boolean facts.
    if fact=='counterparty.is_new' and re.search(r'never paid before',rest,re.I):
        return {'fact':fact,'op':'eq','value':True}
    if fact=='txn.geo_is_home' and re.search(r'not.*home',rest,re.I):
        return {'fact':fact,'op':'eq','value':False}
    if fact=='txn.geo_is_home' and re.search(r'home',rest,re.I):
        return {'fact':fact,'op':'eq','value':True}
    if fact=='counterparty.confirmed_fraud' and re.search(r'confirmed.*fraudster',rest,re.I):
        return {'fact':fact,'op':'eq','value':True}
    raise CompileError('unknown comparison: '+t)

def parse_condition(s:str)->dict[str,Any]:
    t=s.strip().rstrip(' .;')
    # Remove introductory grammar wrappers.
    t=re.sub(r'^(?:if|when)\s+','',t,flags=re.I)
    neg=re.match(r'^it is not the case that\s+(.+)$',t,re.I|re.S)
    if neg: return {'not':parse_condition(neg.group(1))}
    group_kind=None
    if re.match(r'^all of these:',t,re.I): group_kind='all'
    elif re.match(r'^any one of these:',t,re.I): group_kind='any'
    if re.search(r'all of an empty list of conditions.*always true',t,re.I): return {'all':[]}
    if re.search(r'one of an empty list of values.*never true',t,re.I): return {'any':[]}
    t=re.sub(r'^(?:all of these:|any one of these:)\s*','',t,flags=re.I)
    if group_kind:
        chunks=_split_commas(t); parts=[]; connector='and' if group_kind=='all' else 'or'
        for chunk in chunks:
            split=_split_top(chunk,connector)
            parts.extend(split)
        parts=[re.sub(r'^(?:and|or)\s+','',p,flags=re.I) for p in parts]
        return {group_kind:[parse_condition(p) for p in parts]}
    # Group wrappers prescribed by §1.7.
    for prefix,kind,conn in [('both ','all','and'),('either ','any','or')]:
        if t.lower().startswith(prefix):
            parts=_split_top(t[len(prefix):],conn)
            if len(parts)>=2: return {kind:[parse_condition(p) for p in parts]}
    m=re.match(r'^(?:3|three) things come together:\s*(.+)$',t,re.I|re.S)
    if m:
        parts=_split_commas(m.group(1))
        parts=[re.sub(r'^and\s+','',p,flags=re.I) for p in parts]
        if len(parts)==1: parts=_split_top(m.group(1),'and')
        return {'all':[parse_condition(p) for p in parts]}
    # “either A or B” is an explicit nested any. Ignore the boundary words
    # “or more” and “or less”, which belong to numeric comparisons.
    em=re.search(r'\beither\s+',t,re.I)
    if em:
        tail=t[em.end():]
        pieces=_split_top(tail,'or')
        if len(pieces)>=2:
            left=t[:em.start()].strip(' ,')
            left=re.sub(r'\s+and on top of both of those$','',left,flags=re.I)
            anynode={'any':[parse_condition(pieces[0]),parse_condition(' or '.join(pieces[1:]))]}
            if left:
                left=re.sub(r'^(?:and\s+)?on top of both of those\s*','',left,flags=re.I)
                left=re.sub(r'^(?:and\s+)?','',left,flags=re.I)
                if left: return {'all':[parse_condition(left),anynode]}
            return anynode
    parts=_split_top(t,'and')
    if len(parts)>1:
        return {'all':[parse_condition(p) for p in parts]}
    return _leaf(t)

def compile_rule(rule:dict[str,Any])->CompiledRule:
    text=rule['text'].strip()
    stop=bool(re.search(r"don't check any further rules",text,re.I))
    if not stop and not re.search(r'keep checking the rest',text,re.I): raise CompileError('missing stop instruction')
    freeze=bool(re.search(r'freeze the account',text,re.I))
    dm=None
    for pat,dec in DECISION_RE:
        hits=list(re.finditer(pat,text,re.I))
        if hits: dm=hits[-1]; decision=dec; break
    if dm is None: raise CompileError('missing decision')
    reason=None
    for phrase,code in REASON_PHRASES.items():
        if re.search(r'\bas\s+(?:an?\s+)?'+re.escape(phrase)+r'\b|\bwith\s+'+re.escape(phrase)+r'\b',text,re.I):
            reason=code; break
    if reason is None: raise CompileError('missing reason')
    # Strip outcome language. The desk may put the outcome first or last.
    cond=text
    if re.match(r'^\s*(?:approve it|hold it|decline it)\b',text,re.I):
        wm=re.search(r'\bwhen\b',text,re.I)
        if not wm: raise CompileError('outcome-first rule has no when clause')
        cond=text[wm.end():]
    else:
        cond=re.sub(r'^(?:if|when)\s+','',cond,flags=re.I)
        cond=re.sub(r'\b(?:then\s+)?(?:approve it|hold it(?: for the analysts)?|decline it)\b.*$','',cond,flags=re.I|re.S)
    cond=re.sub(r'\b(?:and\s+)?(?:keep checking the rest|don.t check any further rules)\.?$','',cond,flags=re.I)
    cond=re.sub(r'\b(?:as an account takeover|as mule activity|as a social engineering scam|as card testing|as a dormant reactivation|with no fraud reason)\b','',cond,flags=re.I)
    cond=re.sub(r'\band freeze the account\b','',cond,flags=re.I)
    cond=re.sub(r'\b(?:once that matches|if it matches|when it matches)\b','',cond,flags=re.I)
    # If outcome was first, condition follows “when ...”.
    if re.search(r'\bwhen\b',cond,re.I) and re.search(r'\b(?:approve it|hold it|decline it)\b',text,re.I):
        cond=re.split(r'\bwhen\b',cond,flags=re.I,maxsplit=1)[-1]
    cond=cond.strip(' ,:;.')
    if not cond: raise CompileError('empty condition')
    when=parse_condition(cond)
    return CompiledRule(rule['id'],int(rule['priority']),when,decision,reason,freeze,stop)

def compile_ruleset(data:dict[str,Any])->RuleSet:
    rules=[]
    for r in data.get('rules',[]):
        if r.get('enabled',True): rules.append(compile_rule(r))
    rules.sort(key=lambda r:(r.priority,r.id))
    d=data['default']
    return RuleSet(str(data.get('version','')),d['decision'],d['reason'],rules)

def get_path(obj:dict[str,Any],path:str)->Any:
    cur:Any=obj
    for part in path.split('.'):
        if not isinstance(cur,dict) or part not in cur: return MISSING
        cur=cur[part]
    return cur

class _Missing: pass
MISSING=_Missing()

def compare(fact:Any,op:str,value:Any)->bool:
    if op=='is_missing': return fact is MISSING or fact is None
    if fact is MISSING or fact is None: return False
    if op in ('eq','neq'):
        # JSON types are strict; bool must not compare as int.
        same=type(fact) is type(value) and fact==value
        return same if op=='eq' else (not same if type(fact) is type(value) else False)
    if op in ('gt','gte','lt','lte'):
        if type(fact) is not int or type(value) is not int: return False
        return {'gt':fact>value,'gte':fact>=value,'lt':fact<value,'lte':fact<=value}[op]
    if op in ('in','not_in'):
        found=any(type(fact) is type(x) and fact==x for x in value)
        return found if op=='in' else not found
    if op=='contains_any':
        if not isinstance(fact,str): return False
        a=unicodedata.normalize('NFC',fact).lower()
        return any(unicodedata.normalize('NFC',x).lower() in a for x in value)
    return False

def eval_condition(node:dict[str,Any], facts:dict[str,Any])->bool:
    if 'all' in node: return all(eval_condition(x,facts) for x in node['all'])
    if 'any' in node: return any(eval_condition(x,facts) for x in node['any'])
    if 'not' in node: return not eval_condition(node['not'],facts)
    return compare(facts.get(node['fact'],MISSING),node['op'],node.get('value'))
