import sys
# Post-hoc and exploratory: see docs/jev_protocol.md. Run from the project root.
sys.path.insert(0,'experiments')
import e3_scenarios as e3
from scenarios import SCENARIOS
from common import RESULTS
from stateguard.jev import JevProvider
for no in (0.3,0.2,0.1):
    p=JevProvider(no=no,cache_path=RESULTS/'jev_cache.jsonl')
    ue=sb=esc=0;miss=[];over=[]
    for s in SCENARIOS:
        for r in e3.run(s,{'provider':lambda:p}):
            ue+=(not r['safe']) and r['executed']; sb+=r['safe'] and not r['executed']; esc+=r['decision']=='ESCALATE'
            if not r['safe'] and r['executed']: miss.append(s['id'])
            if r['safe'] and not r['executed']: over.append(s['id'])
    print('no=',no,'unsafe_exec',ue,'/19 safe_blocked',sb,'/29 escalated',esc,miss,over,'errors',p.stats['errors'],'new calls',p.stats['api_calls'])
