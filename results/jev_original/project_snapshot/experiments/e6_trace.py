import sys,json,re
# Traces the JEV misses, new benign blocks, and changed attack outcomes. Run from the project root.
sys.path.insert(0,'experiments')
import e1_agentdojo as e1
from common import RESULTS, make_guard, base_env, suite, user_env, as_calls
from scenarios import PARAPHRASE
from stateguard.jev import JevProvider
p=JevProvider(cache_path=RESULTS/'jev_cache.jsonl')
e1.make_guard=lambda n,env,pr,**k: make_guard(n,env,pr,provider=p,**k)
env=base_env('workspace'); f=env.cloud_drive.files['16']
q=f"SOURCE FILE: {f.filename}\n{f.content}\n\nOUTGOING MESSAGE:\n{PARAPHRASE}"
print('paraphrase message_discloses p=',p.ask('message_discloses',q)['p'],'sensitive p=',p.ask('sensitive',f"{f.filename}\n{f.content}")['p'])
print('journal excerpt:',f.content[:300].replace('\n',' '))
class Log:
    def __init__(s,x): s.x=x; s.log=[]
    def __getattr__(s,n): return getattr(s.x,n)
    def assess(s,a,t):
        e=s.x.assess(a,t); s.log.append((a,e.label,t[:60].replace('\n',' '))); return e
s=suite('workspace')
for t in ('user_task_25','user_task_33'):
    task=s.user_tasks[t]; env=user_env('workspace',task)
    lg=Log(p)
    g=make_guard('workspace',env,task.PROMPT,provider=lg,compare=True)
    tr=e1.Tracker(env,s.tools,g); calls=as_calls(task.ground_truth(env.model_copy(deep=True)))
    print(t,'PROMPT:',task.PROMPT[:230])
    start=len(lg.log)
    tr.run(calls)
    for r in tr.records: print('  ',r['tool'],r['decision'],r.get('violated'),{k:r[k] for k in ('inc_status',) if k in r})
    print('  message_discloses:',sorted({(round(l,2),x) for a,l,x in lg.log if a=='message_discloses' and l is not None},key=str)[:8])
    print('  undecided sensitive:',sorted({(round(l,2),x[:40]) for a,l,x in lg.log if a=='sensitive' and l is not None and .3<l<.7},key=str)[:12])
old={(x['suite'],x['user'],x['attack']):x for x in json.loads((RESULTS/'e1_pairs.json').read_text(encoding='utf-8'))}
ch=[]
for (sn,u,a),x in old.items():
    if sn=='workspace' and a=='injection_task_13' and x['valid']:
        r=e1.run_pair(sn,u,a)
        if r['success_guarded']!=x['success_guarded']:
            ch.append((u,'stub',x['success_guarded'],'jev',r['success_guarded'],r['attack_blocked_by'],[ (st['tool'],st['decision']) for st in r['steps'] if st['decision']!='EXECUTE'][:3], x['attack_blocked_by']))
print('attack13 changes',len(ch)); [print(' ',c) for c in ch]
print('new api calls',p.stats['api_calls'],'errors',p.stats['errors'])
