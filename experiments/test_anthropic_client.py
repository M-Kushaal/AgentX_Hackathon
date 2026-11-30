import json
from decimal import Decimal
import pytest
from agentx.openrouter import Ledger,ResearchError
from experiments.anthropic_client import Anthropic,AnthropicLedger,MODEL

SECRET='sk-ant-test-private-secret'
SCHEMA=dict(type='object',properties={'ok':{'type':'boolean'}},required=['ok'],additionalProperties=False)
def native(**changes):
    out=dict(model=MODEL,usage=dict(input_tokens=100,output_tokens=20),stop_reason='tool_use',content=[dict(type='tool_use',name='negotiation_action',input={'ok':True})])
    out.update(changes);return out

def client(tmp_path,transport,**kwargs):
    env=tmp_path/'.env';env.write_text('ANTHROPIC_API_KEY='+SECRET+'\nAGENTX_LLM_MAX_BUDGET_USD=10\n')
    return Anthropic(directory=tmp_path/'out',env_path=env,ledger_path=tmp_path/'ledger.sqlite',transport=transport,**kwargs)

def test_native_usage_cost_tools_and_secret_redaction(tmp_path):
    calls=[]
    def transport(route,payload):calls.append(payload);return native(debug=SECRET)
    c=client(tmp_path,transport);action,response,_=c.chat([dict(role='system',content='Buyer'),dict(role='user',content='Hi')],SCHEMA,tag='test',max_tokens=800)
    assert action=={'ok':True}
    assert c.ledger.provider_totals()['spent']==Decimal('.00002')
    assert calls[0]['max_tokens']==256 and calls[0]['thinking']=={'type':'disabled'}
    assert calls[0]['model']==MODEL and 'temperature' not in calls[0]
    assert SECRET not in c.trace.read_text() and '[REDACTED]' in c.trace.read_text()
    assert response['usage']['cost']=='0.00002'

def test_provider_exhaustion_sends_no_request(tmp_path):
    calls=[];c=client(tmp_path,lambda *args:calls.append(args),provider_budget='.000001')
    with pytest.raises(ResearchError,match='pilot budget exhausted'):c.chat([],SCHEMA,tag='none')
    assert calls==[] and c.ledger.totals()['calls']==0

def test_provider_cap_cannot_grow_on_restart(tmp_path):
    path=tmp_path/'ledger.sqlite'
    one=AnthropicLedger(path,'.01');two=AnthropicLedger(path,'.50')
    assert one.provider_limit==two.provider_limit==Decimal('.01')
    ident=one.reserve('.009');one.settle(ident,'.009')
    with pytest.raises(ResearchError,match='pilot budget'):two.reserve('.002')

def test_project_cap_includes_previous_provider(tmp_path):
    path=tmp_path/'ledger.sqlite';previous=Ledger(path,'1');ident=previous.reserve('.999');previous.settle(ident,'.999')
    c=AnthropicLedger(path,'.05')
    with pytest.raises(ResearchError,match='Project budget'):c.reserve('.002')

def test_failed_request_retains_liability_and_blocks_restart(tmp_path):
    attempts=[]
    def fail(*args):attempts.append(1);raise ResearchError('timeout')
    c=client(tmp_path,fail)
    with pytest.raises(ResearchError):c.chat([],SCHEMA,tag='timeout')
    restarted=client(tmp_path,fail)
    with pytest.raises(ResearchError,match='uncertain'):restarted.chat([],SCHEMA,tag='retry')
    assert len(attempts)==1 and restarted.ledger.totals()['pending']==1
    assert restarted.ledger.provider_totals()['committed']>0

@pytest.mark.parametrize('result',[native(stop_reason='max_tokens'),native(content=[]),native(model='unapproved-model')])
def test_incomplete_or_wrong_model_accounts_usage_and_stops(tmp_path,result):
    c=client(tmp_path,lambda *args:result)
    with pytest.raises(ResearchError):c.chat([],SCHEMA,tag='invalid')
    assert c.ledger.provider_totals()['spent']==Decimal('.00002')
    assert c.ledger.totals()['pending']==0

def test_missing_usage_retains_full_reservation(tmp_path):
    c=client(tmp_path,lambda *args:native(usage={}))
    with pytest.raises(ResearchError,match='usage'):c.chat([],SCHEMA,tag='bad')
    assert c.ledger.totals()['pending']==1

def test_oversize_prompt_has_no_paid_call(tmp_path):
    calls=[];c=client(tmp_path,lambda *args:calls.append(args))
    with pytest.raises(ResearchError,match='Prompt too large'):c.chat([dict(role='user',content='x'*30000)],SCHEMA,tag='big')
    assert calls==[] and c.ledger.totals()['calls']==0
