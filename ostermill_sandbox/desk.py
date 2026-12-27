"""Ruth's desk: the queue and the outbox of the UI. The test door never opens this database."""
import json
import threading

from ostermill.agent import validate_fixture
from ostermill.contracts import canonical, load
from ostermill.store import StateStore

from .core import ROOT, InputError, as_fixture, model_failure

# The other eleven golden cases have no account number, invoice, amount or date on record. Building a full input
# for them would mean inventing the case, so they are not here.
SEED = ("C01", "C02", "C03", "C04", "C05", "C06", "C07", "C08", "C09", "GR5-A1", "GR5-A2", "GR5-A3")
RUTH = "R. Vaughn (sandbox)"


class DeskError(ValueError):
    pass


class Desk:
    def __init__(self, path):
        self.path = path
        self.running, self.lock = set(), threading.Lock()
        store = self.open()
        try:
            with store.db:
                store.db.executescript("""
                    CREATE TABLE IF NOT EXISTS desk(account_id TEXT PRIMARY KEY, fixture TEXT NOT NULL);
                    CREATE TABLE IF NOT EXISTS desk_runs(run_id TEXT PRIMARY KEY, build_id TEXT NOT NULL);
                    CREATE TABLE IF NOT EXISTS settings(name TEXT PRIMARY KEY, value TEXT NOT NULL);""")
            for case in SEED:
                self._insert(store, load(ROOT / f"data/fixtures/{case}.json"), "OR IGNORE")
        finally:
            store.close()

    def open(self):
        return StateStore(self.path)

    @staticmethod
    def _insert(store, fixture, mode=""):
        with store.db:
            return store.db.execute(f"INSERT {mode} INTO desk VALUES (?,?)", (fixture["account"]["id"], canonical(fixture)))

    def add(self, text):
        """Pasted JSON in the fixture shape, `synthetic: true` included."""
        try:
            value = json.loads(text)
        except (ValueError, RecursionError):
            raise DeskError("That is not JSON.") from None
        if not isinstance(value, dict) or value.get("synthetic") is not True:
            raise DeskError('Only fictional accounts: the JSON must say "synthetic": true.')
        try:
            fixture = as_fixture({k: v for k, v in value.items() if k != "synthetic"})
        except InputError as exc:
            raise DeskError(str(exc)) from None
        validate_fixture(fixture)
        account_id = fixture["account"]["id"]
        store = self.open()
        try:
            if store.db.execute("SELECT 1 FROM desk WHERE account_id=?", (account_id,)).fetchone():
                raise DeskError(f"Account {account_id} is already here.")
            self._insert(store, fixture)
        finally:
            store.close()
        return account_id

    def rows(self):
        """Every account with its latest run, most overdue first."""
        store = self.open()
        try:
            latest = {}
            for run_id, status, record, build in store.db.execute(
                    """SELECT q.run_id, q.status, r.record, d.build_id FROM queue q JOIN runs r ON r.id=q.run_id
                       LEFT JOIN desk_runs d ON d.run_id=q.run_id ORDER BY q.rowid"""):
                record = json.loads(record)
                latest[record["account_id"]] = (run_id, status, record, build)
            reviews = {run: json.loads(body) for run, body in store.db.execute(
                "SELECT run_id, body FROM audit WHERE event='human_review' ORDER BY id")}
            out = []
            for account_id, fixture in store.db.execute("SELECT account_id, fixture FROM desk"):
                run_id, status, record, build = latest.get(account_id, (None, None, None, None))
                out.append({"id": account_id, "fixture": json.loads(fixture), "run_id": run_id, "record": record,
                            "build_id": build, "review": reviews.get(run_id), "running": account_id in self.running,
                            "state": self._state(status, record)})
        finally:
            store.close()
        return sorted(out, key=lambda r: (-r["fixture"]["account"]["days_past_terms"], r["id"]))

    @staticmethod
    def _state(status, record):
        if status is None:
            return "new"
        if status == "handover":
            return "failed" if model_failure(record) else "held"
        return "drafted" if status == "pending_approval" else "released"

    def row(self, account_id):
        return next((r for r in self.rows() if r["id"] == account_id), None)

    def outbox(self):
        store = self.open()
        try:
            return [{"run_id": run, "account_id": store.get(run)["account_id"], **json.loads(content)}
                    for run, content in store.db.execute("SELECT run_id, content FROM outbox ORDER BY rowid")]
        finally:
            store.close()

    def run(self, agent, account_id):
        row = self.row(account_id)
        if row is None:
            raise DeskError("No such account.")
        with self.lock:
            if row["state"] == "released":
                raise DeskError("This reminder was already released.")
            if account_id in self.running:
                raise DeskError("The agent is reading this account now.")
            self.running.add(account_id)
        store = self.open()
        try:
            store.update_case(agent.readable(row["fixture"]))  # build 2 reads more than the account that was added
            record = agent.run(store, row["fixture"])
            with store.db:
                store.db.execute("INSERT INTO desk_runs VALUES (?,?)", (record["run_id"], agent.build_id))
        finally:
            store.close()
            with self.lock:
                self.running.discard(account_id)

    def run_waiting(self, agent):
        for row in self.rows():
            if row["state"] in ("new", "failed"):
                try:
                    self.run(agent, row["id"])
                except DeskError:
                    continue

    def review(self, agent, account_id, run_id, draft_hash, action, reason=""):
        row = self.row(account_id)
        if row is None or row["run_id"] != run_id:
            raise DeskError("The agent has read this account again. Look at the new draft first.")
        store = self.open()
        try:
            store.review(run_id, action, RUTH, draft_hash, agent.policy, reason)
        except ValueError as exc:
            raise DeskError(str(exc) + ".") from None
        finally:
            store.close()

    def setting(self, name, value=None):
        store = self.open()
        try:
            if value is not None:
                with store.db:
                    store.db.execute("INSERT OR REPLACE INTO settings VALUES (?,?)", (name, value))
                return value
            found = store.db.execute("SELECT value FROM settings WHERE name=?", (name,)).fetchone()
            return found[0] if found else ""
        finally:
            store.close()
