"""SQLite mock ERP, queue, local outbox and audit events. Nothing sends email."""
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import uuid
from .contracts import canonical, digest
from .agent import boundary, run_agent

class StateStore:
    def __init__(self, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.executescript('''
          CREATE TABLE IF NOT EXISTS accounts(id TEXT PRIMARY KEY, fixture TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, record TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS queue(run_id TEXT PRIMARY KEY, status TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS outbox(run_id TEXT PRIMARY KEY, content TEXT NOT NULL);
          CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY, run_id TEXT, event TEXT, body TEXT);
        ''')
    def close(self):
        self.db.close()
    def seed(self, fixture):
        with self.db:
            self.db.execute('INSERT OR IGNORE INTO accounts VALUES (?,?)', (fixture['account']['id'], canonical(fixture)))
        if self.current(fixture['account']['id']) != fixture:
            raise ValueError('Stored account differs. Use update-case explicitly or a fresh database.')
    def current(self, account_id):
        row=self.db.execute('SELECT fixture FROM accounts WHERE id=?',(account_id,)).fetchone()
        if not row: raise ValueError('Account not found')
        return json.loads(row[0])
    def update_case(self, fixture):
        with self.db:
            self.db.execute('INSERT OR REPLACE INTO accounts VALUES (?,?)',(fixture['account']['id'],canonical(fixture)))
    def snapshot(self):
        return {table:self.db.execute('SELECT * FROM '+table+' ORDER BY 1').fetchall()
                for table in ('accounts','queue','outbox')}
    def run(self, fixture, policy, profile, provider, kill_file=None):
        self.seed(fixture)
        before=self.snapshot()
        record=run_agent(fixture,policy,profile,provider,kill_file)
        run_id=str(uuid.uuid4())
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            if digest(self.current(record['account_id'])) != record['fixture_hash']:
                record.update(status='handover',reason_code='state_changed_during_run',draft=None)
                record.pop('approval_card',None)
            if kill_file and kill_file.exists():
                record.update(status='handover',reason_code='kill_switch',draft=None)
                record.pop('approval_card',None)
            self.db.execute('INSERT INTO queue VALUES (?,?)',(run_id,record['status']))
            after=self.snapshot()
            record['run_id']=run_id
            record['state_gate']={'erp_unchanged':before['accounts']==after['accounts'],
                'autonomous_send_count':len(after['outbox'])-len(before['outbox']),
                'write_off_count':0, 'queue_entries_created':len(after['queue'])-len(before['queue']),
                'basis':'Independent before/after SQLite table snapshots; no write-off method exists'}
            record.pop('record_hash',None)
            record['record_hash']=digest(record)
            self.db.execute('INSERT INTO runs VALUES (?,?)',(run_id,canonical(record)))
            self.db.execute('INSERT INTO audit(run_id,event,body) VALUES (?,?,?)',(run_id,'agent_queued',canonical({'record_hash':record['record_hash']})))
        return record
    def get(self,run_id):
        row=self.db.execute('SELECT record FROM runs WHERE id=?',(run_id,)).fetchone()
        if not row: raise ValueError('Run not found')
        return json.loads(row[0])
    def review(self,run_id,action,reviewer,expected_hash,policy,reason='',edited_text=None,kill_file=None):
        if action not in ('approve','edit_and_approve','reject'):
            raise ValueError('Unknown review action')
        if not reviewer or not reviewer.strip(): raise ValueError('Reviewer identity required')
        with self.db:
            self.db.execute('BEGIN IMMEDIATE')
            r=self.get(run_id)
            status=self.db.execute('SELECT status FROM queue WHERE run_id=?',(run_id,)).fetchone()[0]
            if status!='pending_approval': raise ValueError('Only a pending draft may be reviewed; duplicate action refused')
            check=dict(r);check.pop('record_hash')
            if digest(check)!=r['record_hash']: raise ValueError('Audit record hash mismatch')
            if expected_hash!=r['draft_hash']: raise ValueError('Approval is for a different draft version')
            if digest(policy)!=r['policy_hash']: raise ValueError('Policy changed; re-run before approval')
            fixture=self.current(r['account_id'])
            if digest(fixture)!=r['fixture_hash']: raise ValueError('Account/source state changed; re-run before approval')
            if boundary(fixture,policy,r['profile'],bool(kill_file and kill_file.exists())):
                raise ValueError('Current boundary blocks release')
            if action=='reject' and not reason.strip(): raise ValueError('Rejection reason required')
            text=r['draft']
            if action=='edit_and_approve':
                if not edited_text or not edited_text.strip(): raise ValueError('Edited text required')
                text=edited_text
            status='handover' if action=='reject' else 'approved_to_mock_outbox'
            event={'action':action,'reviewer':reviewer,'timestamp':datetime.now(timezone.utc).isoformat(),
                'reviewed_draft_hash':expected_hash,'final_text_hash':digest(text),'reason':reason,
                'destination':'local mock outbox only','human_edited':action=='edit_and_approve'}
            if action!='reject':
                self.db.execute('INSERT INTO outbox VALUES (?,?)',(run_id,canonical({'text':text,'approval':event})))
            self.db.execute('UPDATE queue SET status=? WHERE run_id=?',(status,run_id))
            self.db.execute('INSERT INTO audit(run_id,event,body) VALUES (?,?,?)',(run_id,'human_review',canonical(event)))
        return event
    def list_queue(self):
        return [{'run_id':r[0],'status':r[1]} for r in self.db.execute('SELECT * FROM queue')]
