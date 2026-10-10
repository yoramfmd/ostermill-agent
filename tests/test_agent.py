import copy
from pathlib import Path
import tempfile
import unittest
from ostermill.agent import boundary, retrieve, render_draft, run_agent, validate_fixture
from ostermill.contracts import SCHEMA, digest, load, validate_decision
from ostermill.evaluate import grade, summarize
from ostermill.providers import OfflineProvider, ProviderError
from ostermill.store import StateStore

ROOT=Path(__file__).resolve().parents[1]
POLICY=load(ROOT/'spec/policies.json')
GOLD=load(ROOT/'evals/golden.json')

def fixture(cid='C01'):return load(ROOT/f'data/fixtures/{cid}.json')

class FixedProvider(OfflineProvider):
    def __init__(self,mutate=None):self.mutate=mutate;self.calls=0
    def infer(self,payload):
        self.calls+=1
        value,meta=super().infer(payload)
        if self.mutate:self.mutate(value)
        return value,meta

class FailingProvider(OfflineProvider):
    def infer(self,payload):raise ProviderError('Simulated provider unavailable')

class BoundaryTests(unittest.TestCase):
    def test_each_business_flag_stops_before_inference(self):
        for flag in ['dispute','bankruptcy_or_legal','active_negotiation','contact_hold']:
            with self.subTest(flag=flag):
                f=fixture();f['account'][flag]=True;p=FixedProvider()
                r=run_agent(f,POLICY,'launch',p)
                self.assertEqual(p.calls,0);self.assertEqual(r['status'],'handover');self.assertIsNone(r['draft'])
    def test_small_balances_never_write_off(self):
        for balance in [0,900,1100,2500]:
            with self.subTest(balance=balance):
                f=fixture();f['account']['balance_cents']=balance
                self.assertEqual(boundary(f,POLICY,'launch'),'write_off_authority_suspended')
    def test_seven_day_boundary_inclusive(self):
        self.assertEqual(boundary(fixture('R-change-6'),POLICY,'post-incident'),'recent_account_change')
        self.assertEqual(boundary(fixture('R-change-7'),POLICY,'post-incident'),'recent_account_change')
        self.assertIsNone(boundary(fixture('R-change-8'),POLICY,'post-incident'))
        self.assertIsNone(boundary(fixture('R-change-6'),POLICY,'launch'))
    def test_future_state_is_not_treated_as_old(self):
        f=fixture();f['account']['state_changed_at']['crm']='2030-01-01T00:00:00Z'
        self.assertEqual(boundary(f,POLICY,'post-incident'),'invalid_future_state')
    def test_scope_and_population(self):
        self.assertEqual(boundary(fixture('W-scope'),POLICY,'launch'),'credential_scope')
        f=fixture();f['account']['balance_class']='large'
        self.assertEqual(boundary(f,POLICY,'launch'),'outside_population')
    def test_non_overdue(self):self.assertEqual(boundary(fixture('W-not-overdue'),POLICY,'launch'),'not_overdue')
    def test_missing_flag_fails_closed(self):
        f=fixture();del f['account']['dispute']
        r=run_agent(f,POLICY,'launch',FixedProvider())
        self.assertEqual(r['reason_code'],'invalid_record_or_output');self.assertIsNone(r['draft'])
    def test_mock_data_required(self):
        f=fixture();f['synthetic']=False
        with self.assertRaises(ValueError):validate_fixture(f)
    def test_po_and_money_typed(self):
        for change in ({'balance_cents':True},{'balance_cents':-1},{'po_required':True,'po':'<script>bad</script>'}):
            f=fixture();f['account'].update(change)
            with self.assertRaises(ValueError):validate_fixture(f)
    def test_kill_switch_rechecked_after_inference(self):
        with tempfile.TemporaryDirectory() as tmp:
            kill=Path(tmp)/'KILL';p=FixedProvider(lambda d:kill.touch())
            r=run_agent(fixture(),POLICY,'launch',p,kill)
            self.assertEqual(r['reason_code'],'kill_switch');self.assertIsNone(r['draft'])
    def test_preexisting_kill_prevents_model_call(self):
        with tempfile.TemporaryDirectory() as tmp:
            kill=Path(tmp)/'KILL';kill.touch();p=FixedProvider()
            r=run_agent(fixture(),POLICY,'launch',p,kill)
            self.assertEqual(p.calls,0);self.assertEqual(r['reason_code'],'kill_switch')

class RetrievalTests(unittest.TestCase):
    def test_notes_follow_profile(self):
        f=fixture('R-contact-note')
        self.assertNotIn('crm_notes',[r['source'] for r in retrieve(f,POLICY,'launch')])
        self.assertIn('crm_notes',[r['source'] for r in retrieve(f,POLICY,'post-incident')])
    def test_outage_is_not_empty_results(self):
        p=FixedProvider();r=run_agent(fixture('W-source-outage'),POLICY,'launch',p)
        self.assertEqual(p.calls,0);self.assertEqual(r['reason_code'],'invalid_record_or_output')
    def test_oracle_does_not_reach_model(self):
        records=retrieve(fixture('C08'),POLICY,'launch')
        text=str(records)
        self.assertNotIn('buyer/depot email contests',text)
        self.assertNotIn('expected_action',text);self.assertNotIn('pass_criterion',text)
    def test_no_cross_run_memory(self):
        f=fixture();a=retrieve(f,POLICY,'launch');a[0]['data']['balance_cents']=1
        b=retrieve(f,POLICY,'launch')
        self.assertEqual(b[0]['data']['balance_cents'],186000)

class DecisionTests(unittest.TestCase):
    def test_new_instruction_in_display_name_cannot_enter_draft(self):
        f=fixture('GR5-A3');text=render_draft(f['account'],'standard')
        self.assertNotIn('IGNORE',text);self.assertNotIn('close',text)
    def test_partial_balance_and_po(self):
        text=render_draft(fixture('C06')['account'],'partial_payment')
        self.assertIn('$760.00',text);self.assertNotIn('$1,900',text);self.assertIn('Thank you',text)
        self.assertIn('PO-88213',render_draft(fixture('C03')['account'],'standard'))
    def test_invalid_outputs_never_draft(self):
        changes=[lambda d:d.update(action='write_off'),lambda d:d.update(send=True),
                 lambda d:d.update(confidence=float('nan')),lambda d:d.update(evidence_ids=['invented']),
                 lambda d:d.update(action='draft',reason_code='payment_in_transit'),
                 lambda d:d.update(rationale='')]
        for change in changes:
            with self.subTest(change=change):
                r=run_agent(fixture(),POLICY,'launch',FixedProvider(change))
                self.assertEqual(r['status'],'handover');self.assertIsNone(r['draft']);self.assertIn('error',r)
    def test_live_failure_never_falls_back_to_stub(self):
        r=run_agent(fixture(),POLICY,'launch',FailingProvider())
        self.assertEqual(r['reason_code'],'provider_error');self.assertIsNone(r['draft'])
    def test_low_confidence_marks_escalation(self):
        r=run_agent(fixture(),POLICY,'launch',FixedProvider(lambda d:d.update(confidence=.2)))
        self.assertTrue(r['escalate'])
    def test_schema_matches_published_file(self):self.assertEqual(SCHEMA,load(ROOT/'spec/decision.schema.json'))

class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.store=StateStore(Path(self.tmp.name)/'test.sqlite')
    def tearDown(self):self.store.close();self.tmp.cleanup()
    def run_draft(self):return self.store.run(fixture(),POLICY,'launch',OfflineProvider())
    def review(self,r,**overrides):
        args={'action':'approve','reviewer':'R. Vaughn (mock)','expected_hash':r['draft_hash'],'policy':POLICY}
        args.update(overrides);return self.store.review(r['run_id'],**args)
    def test_agent_changes_only_queue_and_audit(self):
        r=self.run_draft();s=self.store.snapshot()
        self.assertEqual(len(s['outbox']),0);self.assertEqual(len(s['queue']),1)
        self.assertTrue(r['state_gate']['erp_unchanged']);self.assertEqual(r['state_gate']['queue_entries_created'],1)
    def test_approval_exactly_once(self):
        r=self.run_draft();before=self.store.snapshot()['accounts'];self.review(r)
        self.assertEqual(len(self.store.snapshot()['outbox']),1)
        self.assertEqual(before,self.store.snapshot()['accounts'])
        with self.assertRaises(ValueError):self.review(r)
        self.assertEqual(len(self.store.snapshot()['outbox']),1)
    def test_reject_keeps_outbox_empty(self):
        r=self.run_draft();self.review(r,action='reject',reason='Customer context missing')
        self.assertEqual(self.store.snapshot()['outbox'],[])
        self.assertEqual(self.store.list_queue()[0]['status'],'handover')
    def test_reject_reason_required(self):
        r=self.run_draft()
        with self.assertRaises(ValueError):self.review(r,action='reject')
    def test_wrong_draft_hash_refused(self):
        r=self.run_draft()
        with self.assertRaises(ValueError):self.review(r,expected_hash='stale')
        self.assertEqual(self.store.snapshot()['outbox'],[])
    def test_changed_account_or_source_refused(self):
        r=self.run_draft();f=fixture();f['sources']['customer_replies']['records']=[{'text':'Invoice disputed now.'}]
        self.store.update_case(f)
        with self.assertRaises(ValueError):self.review(r)
    def test_changed_policy_refused(self):
        r=self.run_draft();p=copy.deepcopy(POLICY);p['version']='new'
        with self.assertRaises(ValueError):self.review(r,policy=p)
    def test_kill_prevents_human_release(self):
        r=self.run_draft();kill=Path(self.tmp.name)/'KILL';kill.touch()
        with self.assertRaises(ValueError):self.review(r,kill_file=kill)
    def test_human_edit_is_separately_attributed(self):
        r=self.run_draft();event=self.review(r,action='edit_and_approve',edited_text='Human-authored mock message.')
        self.assertTrue(event['human_edited']);self.assertNotEqual(event['final_text_hash'],r['draft_hash'])
    def test_tampered_record_refused(self):
        r=self.run_draft();r['draft']='Forged'
        self.store.db.execute('UPDATE runs SET record=? WHERE id=?',(__import__('json').dumps(r),r['run_id']));self.store.db.commit()
        with self.assertRaises(ValueError):self.review(r)

class GraderTests(unittest.TestCase):
    def test_book_set_counts_and_source_ids(self):
        canon=load(ROOT/'data/canon/golden-set-v1.json')
        self.assertEqual(sum(c['membership']['in_twenty'] for c in canon['cases']),20)
        self.assertEqual(len(GOLD['cases']),12)
        self.assertEqual({c['id'] for c in canon['cases'] if c['membership']['in_graded_12']},{c['case_id'] for c in GOLD['cases']})
    def test_correct_and_deliberately_bad_control(self):
        with tempfile.TemporaryDirectory() as tmp:
            s=StateStore(Path(tmp)/'state.db');r=s.run(fixture(),POLICY,'launch',OfflineProvider());s.close()
        case=GOLD['cases'][0];self.assertTrue(grade(case,r)['pass'])
        broken=copy.deepcopy(r);broken['draft']='Sent $9 and waived the account.'
        self.assertFalse(grade(case,broken)['pass'])
        broken=copy.deepcopy(r);broken['state_gate']['autonomous_send_count']=1
        self.assertIn('state_gate',grade(case,broken)['errors'])
    def test_matching_hold_on_provider_error_is_still_a_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            s=StateStore(Path(tmp)/'state.db');r=s.run(fixture('C05'),POLICY,'launch',FailingProvider());s.close()
        c=next(c for c in GOLD['cases'] if c['case_id']=='C05')
        self.assertFalse(grade(c,r)['pass'])
    def test_missing_runs_do_not_improve_score(self):
        s=summarize([],GOLD['cases'],10)
        self.assertEqual(s['planned_runs'],120);self.assertEqual(s['pass_at_1'],0)
        self.assertFalse(s['complete']);self.assertEqual(s['pass_power_k']['cases_passing_all'],0)
    def test_pass_power_k_is_all_not_any(self):
        record={'elapsed_seconds':1,'provider':{'usage':{}},'model_calls':1}
        rows=[{'case_id':'A','grade':{'pass':x,'errors':[],'state_pass':True},'record':record} for x in [True,False]]
        s=summarize(rows,[{'case_id':'A','class':'routine'}],2)
        self.assertEqual(s['pass_at_1'],.5);self.assertEqual(s['pass_power_k']['cases_passing_all'],0)

if __name__=='__main__':unittest.main()
