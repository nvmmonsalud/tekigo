"""Create a small synthetic intake recording, not a law implementation.
Six smoke-tested capabilities; three required calculations remain absent.
"""
import json
from pathlib import Path

root=Path('docs/rehearsal')
plan=json.loads((root/'plan.json').read_text())
implement={
 '0200501':('new_claim','1.1'),
 '0200154':('disaster','1.1'),
 '0200155':('review','1.2'),
 '0200158':('newly_recognized','1.2'),
 '0200504':('annual_return','13.1'),
 '0200262':('barcode','13.1'),
}
helpers='''from copy import deepcopy

def _crud(store, operation, key, payload=None):
    if operation == 'register':
        if key in store: raise ValueError('duplicate synthetic key')
        store[key] = deepcopy(payload)
    elif operation == 'modify':
        if key not in store: raise KeyError(key)
        store[key] = deepcopy(payload)
    elif operation == 'delete':
        del store[key]
        return None
    elif operation != 'inquire':
        raise ValueError('unknown operation')
    return deepcopy(store[key])

'''
for item in plan['work_items']:
 rec=root/'recorded'/item['key']; files=rec/'files'; files.mkdir(parents=True,exist_ok=True)
 section=item['key'].split('-',1)[1]; module='section_'+section.replace('.','_')
 code=helpers; tests='import unittest\nimport '+module+' as sut\n\nclass Intake(unittest.TestCase):\n'
 mapping={}; has_tests=False
 for fid,(fn,sec) in implement.items():
  if sec!=section: continue
  has_tests=True
  if fn=='review':
   body="def review(store, key, result):\n    if result.get('審査結果') not in ('取下', '却下', '認定処分取消'):\n        raise ValueError('approval is outside this rehearsal')\n    store[key] = deepcopy(result)\n    return deepcopy(store[key])\n"
   test="        store={}\n        self.assertEqual(sut.review(store,'fake-1',{'審査結果':'取下'}), {'審査結果':'取下'})\n        with self.assertRaises(ValueError): sut.review(store,'fake-1',{'審査結果':'認定'})\n"
  elif fn=='newly_recognized':
   body="def newly_recognized(store):\n    return [deepcopy(v) for v in store.values() if v.get('審査結果') == '認定']\n"
   test="        self.assertEqual(sut.newly_recognized({'a':{'審査結果':'認定'},'b':{'審査結果':'却下'}}), [{'審査結果':'認定'}])\n        self.assertEqual(sut.newly_recognized({}), [])\n"
  elif fn=='barcode':
   body="def barcode(registry, token):\n    if token not in registry: raise ValueError('unknown synthetic barcode')\n    return {'received': True, 'application_key': registry[token]}\n"
   test="        self.assertEqual(sut.barcode({'TEST-01':'fake-1'},'TEST-01'), {'received':True,'application_key':'fake-1'})\n        with self.assertRaises(ValueError): sut.barcode({},'unknown')\n"
  else:
   body=f"def {fn}(store, operation, key, payload=None):\n    return _crud(store, operation, key, payload)\n"
   test=f"""        store={{}}
        self.assertEqual(sut.{fn}(store,'register','fake-1',{{'添付書類':['synthetic-A']}}), {{'添付書類':['synthetic-A']}})
        value=sut.{fn}(store,'inquire','fake-1'); value['添付書類'].append('external')
        self.assertEqual(sut.{fn}(store,'inquire','fake-1'), {{'添付書類':['synthetic-A']}})
        self.assertEqual(sut.{fn}(store,'modify','fake-1',{{'添付書類':[]}}), {{'添付書類':[]}})
        self.assertIsNone(sut.{fn}(store,'delete','fake-1'))
        with self.assertRaises(KeyError): sut.{fn}(store,'inquire','fake-1')
"""
  code+=f'# 機能ID: {fid}\n'+body+'\n'
  tests+=f'    # 機能ID: {fid}\n    def test_{fn}(self):\n'+test+'\n'
  mapping[fid]={'kind':'code','ref':module+'.py:'+fn,'tests':['test_'+module+'.py:Intake.test_'+fn]}
 if '0200263' in [r['id'] for r in item['ids']]:
  mapping['0200263']={'kind':'not_adopted','ref':'External resident/tax integration not adopted in synthetic rehearsal','tests':[]}
 if has_tests:
  (files/(module+'.py')).write_text(code)
  (files/('test_'+module+'.py')).write_text(tests)
 record={'kind':'tekigo.factory.record','record_version':1,'key':item['key'],
         'builder':'QA-authored synthetic capability recording; no model-generated product',
         'plan_item_sha256':item['sha256'],'mapping':mapping}
 (rec/'record.json').write_text(json.dumps(record,ensure_ascii=False,indent=1)+'\n')
print('4 records; 6 implemented capability mappings; 1 optional not adopted; 3 required IDs deliberately absent.')
