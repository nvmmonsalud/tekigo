"""Rehearsal-only adapter; no production lane edits. See REHEARSAL.md R1.
Execute tools/extract_spec.py's extraction implementation after literal layout
substitutions. Every requirement keeps its original text, path and source row.
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
source = (ROOT / 'tools/extract_spec.py').read_text()
changes = {
    '("機能要件", "児童手当")': '("機能要件", "児童手当", "児童扶養手当システム")',
    '("政令", "designated_city")': '("指定", "designated_city")',
    'if not r[ci]:': 'if not r[ci] or not re.fullmatch(r"[0-9]{7}", str(r[ci]).strip()):',
    '"business": "児童手当", "business_id": "027"': '"business": "児童扶養手当", "business_id": "020"',
}
for old, new in changes.items():
    assert source.count(old) == 1, old
    source = source.replace(old, new)
namespace = {'__name__': 'rehearsal_extractor'}
exec(compile(source, str(ROOT / 'tools/extract_spec.py'), 'exec'), namespace)
spec = namespace['extract'](ROOT / 'data/raw/rehearsal/jidoufuyouteate_kinou_v4.0.xlsx', 'rehearsal-v4.0')
# Continuation rows share IDs. Preserve every fragment and date; never drop the tail.
merged = {}
for row in spec['requirements']:
    fid = row['id']
    if fid not in merged:
        row['source_rows'] = [row['source_row']]
        row['source_fragments'] = [{'row': row['source_row'], 'text': row['text'], 'conformance_date': row['conformance_date']}]
        merged[fid] = row
    else:
        first = merged[fid]
        assert first['class'] == row['class'] and first['path'] == row['path'], fid
        first['source_rows'].append(row['source_row'])
        first['source_fragments'].append({'row': row['source_row'], 'text': row['text'], 'conformance_date': row['conformance_date']})
        first['text'] += '\n' + row['text']
        if first['conformance_date'] != row['conformance_date']:
            first['conformance_date'] = None  # conflicting fragment dates preserved above; not adjudicated
spec['requirements'] = list(merged.values())
spec['count'] = len(merged)
from app.contracts import validate_spec
validate_spec(spec)
print('Continuation groups:', {r['id']: r['source_rows'] for r in merged.values() if len(r['source_rows']) > 1})
path = ROOT / 'data/spec/rehearsal-v4.0.json'
path.write_text(json.dumps(spec, ensure_ascii=False, indent=1) + '\n')
print('ADAPTED, not native extraction:', spec['count'], 'IDs ->', path.name)
print('Changes:', json.dumps(changes, ensure_ascii=False))
print('Extra municipality 福祉事務所未設置町村 not representable in the four-type contract.')
# Independently check extraction against the source cells, including excluded labels.
wb = namespace['load_workbook'](ROOT / 'data/raw/rehearsal/jidoufuyouteate_kinou_v4.0.xlsx', data_only=True, read_only=True)
raw = list(wb['児童扶養手当システム'].values)
active = {n: row for n,row in enumerate(raw,1) if row[6] and re.fullmatch(r'[0-9]{7}', str(row[6]).strip())}
seen = set()
for r in spec['requirements']:
    fragments = [active[n] for n in r['source_rows']]
    assert r['text'] == '\n'.join(str(f[7] or '').strip() for f in fragments)
    for n,f in zip(r['source_rows'],fragments):
        assert str(f[6]).strip() == r['id']
        assert r['class']['general'] == namespace['norm_mark'](f[11])
        assert r['class']['designated_city'] == namespace['norm_mark'](f[9])
        assert n not in seen
        seen.add(n)
assert seen == set(active)
tombstones = [{'row':n,'label':str(row[6]),'text':str(row[7])} for n,row in enumerate(raw,1) if row[6] and '欠番' in str(row[6])]
audit = {'unique_ids':spec['count'],'active_source_rows':len(active),'continuation_groups':{r['id']:r['source_rows'] for r in spec['requirements'] if len(r['source_rows'])>1},
         'tombstones_excluded':tombstones,'source_cell_crosscheck':'pass',
         'extra_municipality_by_row':{str(n):f[12] for n,f in active.items()},
         'conflicting_date_ids':[r['id'] for r in spec['requirements'] if len({f['conformance_date'] for f in r['source_fragments']})>1]}
(ROOT/'docs/rehearsal/evidence/layout-audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=1)+'\n')
print('Source-cell crosscheck passed:',len(active),'active rows;',len(tombstones),'tombstone rows excluded; conflicting dates:',audit['conflicting_date_ids'])
