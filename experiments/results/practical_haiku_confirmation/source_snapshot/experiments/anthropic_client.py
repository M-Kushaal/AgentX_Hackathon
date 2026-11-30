"""Direct Haiku buyer tests with persistent atomic provider/project spending caps.

No SDK retry behavior, redirects, caching, thinking or model fallback. The
provider cap is never increased automatically. Native responses are preserved;
usage-derived costs are estimates from the reviewed published rate card, not
an Anthropic invoice. Uncertain requests retain their entire reservation.
"""
import json
import time
import urllib.request
import urllib.error
from decimal import Decimal
from pathlib import Path
from agentx.openrouter import Ledger,ResearchError,NoRedirects,amount,read_env,ROOT

MODEL='claude-haiku-5-5'
INPUT_RATE=Decimal('.10')
OUTPUT_RATE=Decimal('.50')
PRICE_SOURCE='https://platform.claude.com/docs/en/about-claude/pricing'

class AnthropicLedger(Ledger):
    def __init__(self,path,provider_limit='.05',project_limit='1'):
        super().__init__(path,min(amount(project_limit),Decimal('1')))
        self.db.execute('CREATE TABLE IF NOT EXISTS call_providers (call_id INTEGER PRIMARY KEY, provider TEXT)')
        self.db.execute('CREATE TABLE IF NOT EXISTS provider_caps (provider TEXT PRIMARY KEY, cap TEXT)')
        self.db.execute("INSERT OR IGNORE INTO provider_caps VALUES('anthropic',?)",(str(min(amount(provider_limit),Decimal('.05'))),))
        self.db.commit()
        recorded=amount(self.db.execute("SELECT cap FROM provider_caps WHERE provider='anthropic'").fetchone()[0])
        self.provider_limit=min(recorded,amount(provider_limit),Decimal('.05'))
    def provider_totals(self):
        rows=self.db.execute("SELECT state,reserved,actual FROM calls JOIN call_providers ON calls.id=call_providers.call_id WHERE provider='anthropic'").fetchall()
        return dict(calls=len(rows),spent=sum((amount(a) for _,_,a in rows if a is not None),Decimal(0)),committed=sum((amount(a if a is not None else r) for _,r,a in rows),Decimal(0)))
    def reserve(self,maximum):
        maximum=amount(maximum)
        self.db.execute('BEGIN IMMEDIATE')
        try:
            allrows=self.totals();provider=self.provider_totals()
            if self.db.execute('SELECT blocked FROM status WHERE id=1').fetchone()[0]:raise ResearchError('Project accounting anomaly; no paid request sent')
            if allrows['pending']:raise ResearchError('Prior uncertain request blocks paid calls')
            if allrows['committed']+maximum>self.limit:raise ResearchError('Project budget exhausted; no paid request sent')
            if provider['committed']+maximum>self.provider_limit:raise ResearchError('Anthropic pilot budget exhausted; no paid request sent')
            row=self.db.execute("INSERT INTO calls(state,reserved,actual) VALUES('pending',?,NULL)",(str(maximum),))
            self.db.execute("INSERT INTO call_providers VALUES(?,'anthropic')",(row.lastrowid,))
            self.db.commit();return row.lastrowid
        except BaseException:
            self.db.rollback();raise

class Anthropic:
    def __init__(self,*,directory,provider_budget='.05',env_path=None,ledger_path=None,transport=None):
        self.config=read_env(env_path or ROOT/'.env')
        self.key=self.config.get('ANTHROPIC_API_KEY')
        if not self.key or not self.key.startswith('sk-ant-'):raise ResearchError('Set ANTHROPIC_API_KEY in project .env')
        self.secrets=[v for k,v in self.config.items() if ('KEY' in k.upper() or 'TOKEN' in k.upper()) and len(v)>12]
        self.model=MODEL
        self.directory=Path(directory);self.directory.mkdir(parents=True,exist_ok=True)
        self.ledger=AnthropicLedger(ledger_path or ROOT/'.cache/openrouter_research/spend.sqlite',provider_budget,self.config.get('AGENTX_LLM_MAX_BUDGET_USD') or '1')
        self.limit=self.ledger.provider_limit
        self.trace=self.directory/'calls.jsonl'
        self.transport=transport or self._http
    def scrub(self,value):
        if isinstance(value,str):
            for secret in self.secrets:value=value.replace(secret,'[REDACTED]')
            return value
        if isinstance(value,dict):return {k:self.scrub(v) for k,v in value.items()}
        if isinstance(value,list):return [self.scrub(v) for v in value]
        return value
    def _http(self,route,payload=None):
        if route not in ('/v1/models?limit=100','/v1/messages'):raise ResearchError('Unapproved Anthropic route')
        request=urllib.request.Request('https://api.anthropic.com'+route,data=None if payload is None else json.dumps(payload).encode(),headers={'x-api-key':self.key,'anthropic-version':'2023-06-01','Content-Type':'application/json'})
        try:
            with urllib.request.build_opener(NoRedirects()).open(request,timeout=60) as response:return json.load(response)
        except urllib.error.HTTPError as error:
            try:detail=self.scrub(str(json.load(error).get('error',{}).get('message','')))[:250]
            except Exception:detail=''
            raise ResearchError(f'Anthropic HTTP {error.code}: {detail}; no retry') from None
        except (urllib.error.URLError,TimeoutError,OSError):raise ResearchError('Anthropic connection failed; reservation retained, no retry') from None
    def preflight(self):
        models=self.transport('/v1/models?limit=100').get('data',[])
        if not any(m.get('id')==MODEL for m in models):raise ResearchError('Reviewed cheapest model unavailable; no fallback')
        info=dict(model=MODEL,input_usd_per_mtok=str(INPUT_RATE),output_usd_per_mtok=str(OUTPUT_RATE),pricing_source=PRICE_SOURCE,provider_cap_usd=str(self.limit),project_cap_usd=str(self.ledger.limit),max_output_tokens=256,thinking='disabled',automatic_retries=0)
        (self.directory/'preflight.json').write_text(json.dumps(info,indent=2));return info
    def chat(self,messages,schema,*,tag,max_tokens=256):
        if type(max_tokens) is not int or max_tokens<1:raise ResearchError('Invalid output limit')
        maximum_output=min(max_tokens,256)
        system='\n'.join(m['content'] for m in messages if m['role']=='system')
        conversation=[dict(role=m['role'],content=m['content']) for m in messages if m['role']!='system']
        payload=dict(model=MODEL,system=system,messages=conversation,max_tokens=maximum_output,thinking={'type':'disabled'},tools=[dict(name='negotiation_action',description='Return your next buyer action.',input_schema=schema)],tool_choice=dict(type='tool',name='negotiation_action',disable_parallel_tool_use=True))
        # UTF8-byte upper estimate plus substantial server/tool overhead.
        input_bound=len(json.dumps(payload,ensure_ascii=False).encode())+8192
        if input_bound>30000:raise ResearchError('Prompt too large for cheap pilot; no paid request sent')
        reservation=(Decimal(input_bound)*INPUT_RATE+Decimal(maximum_output)*OUTPUT_RATE)/Decimal(1000000)
        ident=self.ledger.reserve(reservation)
        entry=dict(ledger_id=ident,tag=tag,request=payload,reserved_usd=str(reservation),input_token_bound=input_bound,cost_basis='Published Haiku5.5 short-prompt standard rates; estimate from native usage, not invoice.')
        started=time.perf_counter()
        try:
            native=self.transport('/v1/messages',payload);entry['native_response']=native
            usage=native.get('usage') or {}
            for field in ('input_tokens','output_tokens'):
                if type(usage.get(field)) is not int or usage[field]<0:raise ResearchError('Missing/invalid usage; full reservation retained')
            if any(usage.get(k,0) for k in ('cache_creation_input_tokens','cache_read_input_tokens')):raise ResearchError('Unexpected cache billing; full reservation retained')
            cost=(Decimal(usage['input_tokens'])*INPUT_RATE+Decimal(usage['output_tokens'])*OUTPUT_RATE)/Decimal(1000000)
            self.ledger.settle(ident,cost)
            entry['usage_cost_estimate_usd']=str(cost)
            if native.get('model')!=MODEL:raise ResearchError('Unexpected model; usage accounted and stopped')
            if usage['input_tokens']>input_bound or usage['output_tokens']>maximum_output:raise ResearchError('Unexpected token accounting; stopped')
            blocks=native.get('content') or []
            tools=[b for b in blocks if b.get('type')=='tool_use' and b.get('name')=='negotiation_action']
            if native.get('stop_reason')!='tool_use' or len(tools)!=1 or not isinstance(tools[0].get('input'),dict):raise ResearchError('Incomplete tool result; accounted, no retry')
            proposed=tools[0]['input']
            compatible=dict(model=native['model'],provider='Anthropic',usage=dict(cost=str(cost),prompt_tokens=usage['input_tokens'],completion_tokens=usage['output_tokens']),choices=[dict(finish_reason='stop',message=dict(content=json.dumps(proposed)))])
            entry.update(status='completed',proposed=proposed,response=compatible)
            return proposed,compatible,ident
        except BaseException as error:
            entry.update(status='failed',error_type=type(error).__name__,error=self.scrub(str(error)));raise
        finally:
            entry['elapsed_seconds']=time.perf_counter()-started
            with self.trace.open('a',encoding='utf-8') as stream:stream.write(json.dumps(self.scrub(entry))+'\n')
    def summary(self):
        clean=lambda d:{k:str(v) if isinstance(v,Decimal) else v for k,v in d.items()}
        return dict(provider=clean(self.ledger.provider_totals()),project=clean(self.ledger.totals()),provider_cap_usd=str(self.limit),cost_basis='Token usage estimates at published rates; not provider invoice')
