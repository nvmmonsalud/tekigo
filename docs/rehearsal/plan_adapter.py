"""Expose the factory's section-number assumption without editing its lane.
All adapter plan output is rehearsal-only, not a native factory success.
"""
import json
from pathlib import Path
from app import factory
aliases={'認定請求受付':'1.1','認定審査':'1.2','現況届受付':'13.1','現況届処理':'13.2'}
original=factory.section_key
factory.section_key=lambda text: (aliases[text],text) if text in aliases else original(text)
p=factory.build_plan('docs/rehearsal/spec-slice.json',Path('docs/rehearsal/slice.json'))
Path('docs/rehearsal/plan.json').write_text(factory.render(p))
print('ADAPTED sections:',json.dumps(aliases,ensure_ascii=False))
print('Counts:',p['counts'])
for i in p['work_items']:
 print(i['key'],[r['id'] for r in i['ids']])
print('020 oracle registry:',factory.oracle_info('020'))
print('Default params:',p['inputs']['law_params'])
print('Any jidou-kit work destination:', any('jidou-kit' in i['issue']['description'] for i in p['work_items']))
