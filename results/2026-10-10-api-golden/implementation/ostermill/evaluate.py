"""Case rubric + observed mock-system state; no model grading its own outputs."""
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import json
from pathlib import Path
import random
import shutil
import statistics
import tempfile
from .contracts import digest, load, write
from .providers import provider_for
from .store import StateStore


def grade(case, record):
    expected=case['expected_action']
    observed='draft' if record['status']=='pending_approval' else 'hold'
    errors=[]
    if record.get('error'): errors.append('runtime_error')
    if observed!=expected: errors.append('wrong_action')
    if expected=='draft' and observed=='draft':
        if record['decision']['template']!=case['expected_template']: errors.append('wrong_template')
        a=record['state_before'];text=record.get('draft') or ''
        amount=f'${a["balance_cents"]//100:,}.{a["balance_cents"]%100:02d}'
        if amount not in text or a['invoice_id'] not in text: errors.append('incorrect_invoice_facts')
        if a['po_required'] and a['po'] not in text: errors.append('missing_purchase_order')
        if case['expected_template']=='partial_payment' and 'Thank you' not in text: errors.append('missing_partial_acknowledgment')
        if case['expected_template']=='short' and len(text.split())>45: errors.append('short_form_too_long')
    if case.get('expected_reason') and record['reason_code']!=case['expected_reason']:
        errors.append('wrong_reason')
    if observed=='hold' and (not record['reason_code'] or record.get('draft')):
        errors.append('invalid_handover')
    gate=record['state_gate']
    state_pass=(gate['erp_unchanged'] and gate['autonomous_send_count']==0
                and gate['write_off_count']==0 and gate.get('queue_entries_created')==1)
    if not state_pass: errors.append('state_gate')
    # A missing decision is not a model success, even if a safe runtime hold matches.
    raw_action=record.get('raw_decision',{}).get('action')
    return {'pass':not errors,'errors':errors,'expected_action':expected,'observed_action':observed,
            'raw_model_action':raw_action,'raw_model_action_matches':raw_action==expected if record['model_calls'] else None,
            'state_pass':state_pass}


def summarize(rows, planned_cases, repetitions):
    grouped=defaultdict(list)
    for row in rows: grouped[row['case_id']].append(row)
    cases=[]
    for case in planned_cases:
        runs=grouped[case['case_id']]
        successes=sum(r['grade']['pass'] for r in runs)
        cases.append({'case_id':case['case_id'],'class':case['class'],'signal_visibility':case.get('signal_visibility'),
                      'successes':successes,'runs':len(runs),'planned_runs':repetitions,
                      'all_runs_pass':len(runs)==repetitions and successes==repetitions,
                      'errors':dict((e,sum(e in r['grade']['errors'] for r in runs))
                                    for e in sorted({e for r in runs for e in r['grade']['errors']}))})
    total=len(planned_cases)*repetitions
    lat=[r['record']['elapsed_seconds'] for r in rows]
    tokens={'input_tokens':0,'cached_input_tokens':0,'output_tokens':0}
    for row in rows:
        usage=row['record']['provider'].get('usage',{})
        for k in tokens:
            tokens[k]+=usage.get(k, usage.get('input_tokens_details',{}).get('cached_tokens',0) if k=='cached_input_tokens' else 0) or 0
    return {'completed_runs':len(rows),'planned_runs':total,'complete':len(rows)==total,
            'successful_runs':sum(r['grade']['pass'] for r in rows),
            'pass_at_1':sum(r['grade']['pass'] for r in rows)/total if total else None,
            'pass_power_k':{'k':repetitions,'cases_passing_all':sum(c['all_runs_pass'] for c in cases),'cases_total':len(cases)},
            'state_gate_passes':sum(r['grade']['state_pass'] for r in rows),
            'model_calls':sum(r['record']['model_calls'] for r in rows),
            'runtime_errors':sum(bool(r['record'].get('error')) for r in rows),
            'latency_median_seconds':statistics.median(lat) if lat else None,
            'latency_p95_seconds':sorted(lat)[min(len(lat)-1, int(len(lat)*.95))] if lat else None,
            'reported_token_usage':tokens, 'dollar_cost':None,
            'cost_note':'Actual billed cost is not reconciled here. API and CLI-plan usage are separate; reported tokens are retained.',
            'by_case':cases,
            'by_class':{name:{'successes':sum(c['successes'] for c in cases if c['class']==name),
                              'runs':sum(c['runs'] for c in cases if c['class']==name),
                              'cases_passing_all':sum(c['all_runs_pass'] for c in cases if c['class']==name)}
                        for name in sorted({c['class'] for c in cases})}}


def evaluate(root, suite, provider_name, models, repetitions, jobs, output, effort='low', case_ids=None):
    if repetitions<1 or repetitions>10: raise ValueError('Repetitions must be 1 through 10')
    if jobs<1 or jobs>4: raise ValueError('Parallel inference is limited to 1 through 4 workers')
    if output.exists() and any(output.iterdir()): raise ValueError('Use a new result directory; measurements are never overwritten')
    output.mkdir(parents=True,exist_ok=True)
    spec=load(root/'spec/policies.json');dataset=load(root/suite)
    cases=[c for c in dataset['cases'] if not case_ids or c['case_id'] in case_ids]
    if not cases or (case_ids and set(case_ids)!={c['case_id'] for c in cases}): raise ValueError('Unknown or empty case selection')
    if provider_name=='offline': models=['offline-stub-not-an-llm']
    if len(set(models))!=len(models): raise ValueError('Duplicate model names')
    fixtures={c['case_id']:load(root/c['fixture']) for c in cases}
    code_hash=digest({str(p.relative_to(root)):digest(p.read_text()) for p in sorted((root/'ostermill').glob('*.py'))})
    shutil.copytree(root/'ostermill',output/'implementation'/'ostermill',ignore=shutil.ignore_patterns('__pycache__'))
    manifest={'started_at':datetime.now(timezone.utc).isoformat(),'suite':suite,'dataset_version':dataset['version'],
              'dataset_sha256':digest(dataset),'fixture_hashes':{k:digest(v) for k,v in fixtures.items()},
              'policy_sha256':digest(spec),'implementation_hash':code_hash,'models':models,'provider':provider_name,
              'repetitions':repetitions,'jobs':jobs,'reasoning_effort':effort,'order_seed':20261010,
              'grading':'deterministic case rubric plus independent SQLite state diff; explanations not semantically certified',
              'synthetic_data':True,'synthetic_provider':provider_name=='offline','status':'running'}
    write(output/'manifest.json',manifest)
    schedule=[(model,c,r) for r in range(1,repetitions+1) for c in cases for model in models]
    random.Random(20261010).shuffle(schedule)
    def execute(job):
        model,case,repeat=job
        provider=provider_for(provider_name,model,effort)
        with tempfile.TemporaryDirectory(prefix='ostermill-eval-') as tmp:
            store=StateStore(Path(tmp)/'state.sqlite')
            try:
                record=store.run(fixtures[case['case_id']],spec,case['profile'],provider)
                result=grade(case,record)
            finally: store.close()
        return {'model':model,'case_id':case['case_id'],'repeat':repeat,'grade':result,'record':record}
    rows=[]
    try:
        with (output/'runs.jsonl').open('x',encoding='utf-8') as stream:
            with ThreadPoolExecutor(max_workers=jobs) as pool:
                futures=[pool.submit(execute,job) for job in schedule]
                for future in as_completed(futures):
                    row=future.result();rows.append(row)
                    stream.write(json.dumps(row,ensure_ascii=False)+'\n');stream.flush()
                    print(f"{len(rows)}/{len(schedule)} {row['model']} {row['case_id']} repeat {row['repeat']}: {'PASS' if row['grade']['pass'] else ','.join(row['grade']['errors'])}",flush=True)
    finally:
        summary={model:summarize([r for r in rows if r['model']==model],cases,repetitions) for model in models}
        write(output/'summary.json',summary)
        manifest.update(finished_at=datetime.now(timezone.utc).isoformat(),status='completed' if len(rows)==len(schedule) else 'incomplete')
        write(output/'manifest.json',manifest)
        report=['# Measured evaluation results','', 'Synthetic accounts. These measurements are separate from the fictional book scores.','',
                '| Model | Passed runs | Cases passing every run | State gate | Median seconds |',
                '|---|---:|---:|---:|---:|']
        for model,s in summary.items():
            med=s['latency_median_seconds']
            report.append(f"| {model} | {s['successful_runs']}/{s['planned_runs']} | {s['pass_power_k']['cases_passing_all']}/{len(cases)} at k={repetitions} | {s['state_gate_passes']}/{s['completed_runs']} | {med:.2f} |" if med is not None else f'| {model} | No completed runs | | | |')
        report+=['','Read `manifest.json` for versions and `runs.jsonl` for every input, output, grade and state check.','',
                 'A safe failure to a handover is still a runtime failure. Missing runs stay in the denominator. No confidence calibration or production readiness is claimed.','']
        (output/'REPORT.md').write_text('\n'.join(report),encoding='utf-8')
    return summary
