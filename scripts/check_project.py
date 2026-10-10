"""Offline integrity checks with positive controls. Run from the project root."""
import hashlib
import json
from pathlib import Path
import re
import sys
sys.path.insert(0,str(Path.cwd()))
from ostermill.agent import validate_fixture
from ostermill.contracts import SCHEMA, digest, load
from ostermill.evaluate import grade, summarize

root=Path.cwd()
required=['README.md','LICENSE','NOTICE','pyproject.toml','uv.lock','.env.example','Dockerfile','compose.yaml',
          'docs/HUMAN-BRIEF.md','spec/EXECUTABLE-BRIEF.md','spec/policies.json','spec/decision.schema.json',
          'evals/golden.json','data/source-manifest.json','results/README.md']
for name in required:
    assert (root/name).is_file(),f'Missing project artifact: {name}'
assert load(root/'spec/decision.schema.json')==SCHEMA
manifest=load(root/'data/source-manifest.json')
for source in manifest['sources']:
    if source.get('file'):
        p=root/source['file'];assert hashlib.sha256(p.read_bytes()).hexdigest()==source['sha256'],p
fixtures=list((root/'data/fixtures').glob('*.json'));assert len(fixtures)>=25
for p in fixtures:validate_fixture(load(p))
for suite in ['golden','regression']:
    d=load(root/f'evals/{suite}.json');assert d['cases']
    assert len({c['case_id'] for c in d['cases']})==len(d['cases'])
    for c in d['cases']:assert (root/c['fixture']).is_file()
assert len(load(root/'evals/golden.json')['cases'])==12
# Local Markdown links, excluding hashes and URLs.
for p in list(root.glob('*.md'))+list((root/'docs').glob('*.md'))+list((root/'data').glob('*.md'))+list((root/'evals').glob('*.md'))+list((root/'results').glob('*.md')):
    text=p.read_text()
    assert '\u2014' not in text,f'Em dash in authored documentation: {p}'
    for target in re.findall(r'\]\(([^)]+)\)',text):
        if '://' in target or target.startswith('#'):continue
        target=target.split('#')[0]
        assert (p.parent/target).exists(),f'Broken link in {p}: {target}'
checked=0
for folder in sorted((root/'results').iterdir()):
    if not folder.is_dir() or not (folder/'manifest.json').is_file():continue
    m=load(folder/'manifest.json')
    if m['status']=='running':continue
    impl=folder/'implementation'
    files=sorted((impl/'ostermill').glob('*.py'));assert files,'Missing implementation snapshot'
    actual=digest({str(p.relative_to(impl)):digest(p.read_text()) for p in files})
    assert actual==m['implementation_hash'],f'Implementation drift: {folder}'
    rows=[json.loads(line) for line in (folder/'runs.jsonl').read_text().splitlines()]
    seen=set()
    suite=load(root/m['suite']);cases=[c for c in suite['cases'] if c['case_id'] in m['fixture_hashes']]
    assert len(cases)==len(m['fixture_hashes'])
    assert digest(suite)==m['dataset_sha256'],f'Rubric drift: {folder}'
    for c in cases:assert digest(load(root/c['fixture']))==m['fixture_hashes'][c['case_id']]
    for row in rows:
        identity=(row['model'],row['case_id'],row['repeat']);assert identity not in seen,'Duplicate evaluated slot';seen.add(identity)
        assert row['model'] in m['models'] and 1<=row['repeat']<=m['repetitions']
        r=row['record'];check=dict(r);check.pop('record_hash');assert digest(check)==r['record_hash'],'Audit hash mismatch'
        case=next(c for c in cases if c['case_id']==row['case_id'])
        assert grade(case,r)==row['grade'],'Saved grade differs from recomputation'
    summary=load(folder/'summary.json')
    for model in m['models']:
        fresh=summarize([r for r in rows if r['model']==model],cases,m['repetitions'])
        # Presentation-only annotation changed after the first CLI experiment.
        for key in fresh:
            if key!='cost_note':assert fresh[key]==summary[model][key],f'Summary mismatch {folder}/{model}/{key}'
    if m['status']=='completed':assert len(rows)==len(cases)*len(m['models'])*m['repetitions']
    checked+=len(rows)
print(f'PASS: {len(required)} required artifacts, {len(fixtures)} fixtures, canonical hashes, local links, {checked} retained run records independently checked.')
