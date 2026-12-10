from nightwatch.rules import compare, eval_condition, parse_condition, CompileError
from nightwatch.rules import MISSING

def test_strict_types_and_missing_semantics():
    assert compare(True,'eq',1) is False
    assert compare(MISSING,'neq',1) is False
    assert compare(MISSING,'is_missing',None) is True
    assert compare(2,'not_in',[1,'2']) is True
    assert compare('CAFÉ','contains_any',['cafe\u0301']) is True

def test_groups_and_unknown_facts():
    tree=parse_condition('both the amount is 50000 Taka or more and either the rail is RTGS or the customer segment is elderly customers')
    assert eval_condition(tree,{'event.amount':50000,'event.rail':'RTGS','event.customer.segment':'ELDERLY'})
    unknown=parse_condition('the customer risk score is 80 or more')
    assert eval_condition(unknown,{}) is False
    assert eval_condition({'not':unknown},{}) is True

def test_windowed_feature_compilation():
    assert parse_condition('the number of failed logins by this customer in the 45 minutes before this event is 2 or more')['fact']=='f.failed_logins_45m'
    assert parse_condition('the number of outgoing payments from this account in the 10 minutes before this one is 1 or more')['fact']=='f.out_count_10m'
    assert parse_condition('the sum of outgoing payments from this account in the 90 minutes before this one is at least 10000')['fact']=='f.out_sum_90m'
    try:
        parse_condition('the number of outgoing payments from this account in the 90 minutes before this one is 1 or more')
    except CompileError:
        pass
    else:
        raise AssertionError('unsupported outgoing-count window should not compile')
