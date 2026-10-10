import argparse
import json
from pathlib import Path
import sys
from .agent import validate_fixture
from .contracts import load, write
from .evaluate import evaluate
from .providers import provider_for
from .store import StateStore

def main(argv=None):
    parser=argparse.ArgumentParser(description='Ostermill reminder agent: synthetic data, real inference, local approval.')
    parser.add_argument('--root',type=Path,default=Path.cwd(),help='Project root containing spec/ and data/. Default: current directory.')
    sub=parser.add_subparsers(dest='command',required=True)
    def inference(p):
        p.add_argument('--provider',choices=['offline','codex','openai'],default='offline')
        p.add_argument('--model',default='gpt-6-luna')
        p.add_argument('--effort',choices=['low','medium','high'],default='low')
    def database(p):
        p.add_argument('--db',type=Path,default=Path('.runtime/ostermill.sqlite'))
    run=sub.add_parser('run');inference(run);database(run)
    run.add_argument('--case',default='C01');run.add_argument('--profile',choices=['launch','post-incident'],default='launch')
    run.add_argument('--output',type=Path)
    ev=sub.add_parser('eval');inference(ev)
    ev.add_argument('--models',nargs='+');ev.add_argument('--suite',default='evals/golden.json')
    ev.add_argument('--repeats',type=int,default=10);ev.add_argument('--jobs',type=int,default=2)
    ev.add_argument('--cases',nargs='+');ev.add_argument('--output',type=Path,required=True)
    queue=sub.add_parser('queue');database(queue)
    show=sub.add_parser('show');database(show);show.add_argument('run_id')
    review=sub.add_parser('review');database(review);review.add_argument('run_id')
    review.add_argument('--action',choices=['approve','edit_and_approve','reject'],required=True)
    review.add_argument('--reviewer',required=True);review.add_argument('--draft-hash',required=True)
    review.add_argument('--reason',default='');review.add_argument('--edited-text-file',type=Path)
    update=sub.add_parser('update-case');database(update);update.add_argument('--fixture',type=Path,required=True)
    stop=sub.add_parser('kill');stop.add_argument('state',choices=['on','off'])
    args=parser.parse_args(argv);root=args.root.resolve();kill_file=root/'.runtime/KILL'
    if not (root/'spec/policies.json').is_file(): parser.error('Set --root to the cloned project, or run from its root.')
    policy=load(root/'spec/policies.json')
    try:
        if args.command=='eval':
            evaluate(root,args.suite,args.provider,args.models or [args.model],args.repeats,args.jobs,args.output,args.effort,args.cases)
            return
        if args.command=='kill':
            kill_file.parent.mkdir(parents=True,exist_ok=True)
            if args.state=='on':kill_file.write_text('Operator disabled agent actions.\n')
            else:kill_file.unlink(missing_ok=True)
            print('Kill switch '+args.state);return
        store=StateStore(args.db)
        try:
            if args.command=='run':
                if '/' in args.case or '\\' in args.case or '..' in args.case: raise ValueError('Invalid case ID')
                fixture=load(root/'data/fixtures'/f'{args.case}.json')
                validate_fixture(fixture)
                value=store.run(fixture,policy,args.profile,provider_for(args.provider,args.model,args.effort),kill_file)
                if args.output:write(args.output,value)
            elif args.command=='queue':value=store.list_queue()
            elif args.command=='show':value=store.get(args.run_id)
            elif args.command=='update-case':
                fixture=load(args.fixture);validate_fixture(fixture);store.update_case(fixture)
                value={'updated_account':fixture['account']['id'],'prior_approvals':'Pending drafts now require a fresh state check'}
            else:
                edited=args.edited_text_file.read_text() if args.edited_text_file else None
                value=store.review(args.run_id,args.action,args.reviewer,args.draft_hash,policy,args.reason,edited,kill_file)
            print(json.dumps(value,indent=2,ensure_ascii=False))
        finally:store.close()
    except (ValueError,RuntimeError,OSError,KeyError) as exc:
        print(str(exc),file=sys.stderr);raise SystemExit(1)
