"""The pages: one queue, one account. Plain HTML, no script. Every value is escaped."""
from html import escape
from urllib.parse import quote

STYLE = """
:root{color-scheme:light dark;--bg:#f7f7f5;--card:#fff;--ink:#1d2321;--soft:#5d6764;--line:#dcdfdb;--go:#1f6f54;--on:#fff;
--draft:#1f6f54;--held:#94590a;--failed:#a93226}
@media (prefers-color-scheme:dark){:root{--bg:#151917;--card:#1d2220;--ink:#e8ebe8;--soft:#a2aca8;--line:#343b38;--go:#6cc3a2;--on:#10201a;
--draft:#7fd0b0;--held:#e3ae62;--failed:#f0958a}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.5 system-ui,sans-serif}
main,header,footer{max-width:960px;margin:0 auto;padding:0 20px}header{padding-top:28px}h1{font-size:1.6rem;margin:0}
h2{font-size:1.15rem;margin:36px 0 10px}h3{font-size:1rem;margin:20px 0 4px}p{margin:6px 0}.soft,footer{color:var(--soft)}
a{color:var(--go)}footer{padding-top:20px;padding-bottom:32px;margin-top:44px;border-top:1px solid var(--line);font-size:.9rem}
.scroll{overflow-x:auto;background:var(--card);border:1px solid var(--line);border-radius:8px}
table{width:100%;border-collapse:collapse}th,td{text-align:left;padding:10px 14px;border-top:1px solid var(--line);vertical-align:top}
thead th{border-top:0;font-size:.85rem;color:var(--soft);font-weight:600}.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.facts th{width:38%;font-weight:500;color:var(--soft)}.facts tr:first-child>*{border-top:0}
.drafted{color:var(--draft)}.held,.new{color:var(--held)}.failed{color:var(--failed)}.new{color:var(--soft)}.state{font-weight:600}
.box{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:16px 18px}
.letter{font-size:1.05rem;border-top:1px solid var(--line);margin-top:12px;padding-top:12px}
button{font:inherit;padding:8px 16px;border-radius:6px;border:1px solid var(--go);background:var(--go);color:var(--on);cursor:pointer}
button.plain{background:transparent;color:var(--go)}input,textarea{font:inherit;width:100%;padding:8px 10px;border:1px solid var(--soft);
border-radius:6px;background:var(--card);color:var(--ink)}textarea{font-family:ui-monospace,monospace;font-size:.85rem;min-height:180px}
label{display:block;font-weight:600;margin:12px 0 4px}form{margin:12px 0}.error{color:var(--failed);font-weight:600}
:focus-visible{outline:3px solid var(--go);outline-offset:2px}
"""
STATE = {"new": "Not read yet", "drafted": "Draft waiting for Ruth", "held": "Held for a person",
         "released": "Released", "failed": "The model did not answer"}
SOURCE = {"history": "Payment history", "remittances": "Remittance advice", "sales": "Sales field", "call_log": "Call log",
          "customer_replies": "Customer replies", "crm_notes": "CRM notes", "email_thread": "Email thread",
          "open_sales_conversation": "Open sales conversation"}


def money(cents):
    return f"${cents // 100:,}.{cents % 100:02d}"


def words(code):
    return str(code or "").replace("_", " ")


def page(title, body, agent, refresh=False):
    s = agent.settings
    again = '<meta http-equiv="refresh" content="4">' if refresh else ""
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex,nofollow">{again}<title>{escape(title)}, Ostermill sandbox</title><style>{STYLE}</style></head>
<body><header><h1>{escape(title)}</h1><p class="soft">Ostermill is a fictional company. Its people, customers and accounts are invented.</p></header>
<main>{body}</main><footer>Ostermill sandbox. Nothing here sends a message.<br>Build <strong>{escape(agent.build_id)}</strong> ({s.build_name}),
model {escape(s.model)}</footer></body></html>"""


def login(agent, error=""):
    note = f'<p class="error" role="alert">{escape(error)}</p>' if error else ""
    return page("Sign in", f"""{note}<form method="post" action="/login"><label for="p">Passcode</label>
<input id="p" name="passcode" type="password" autocomplete="current-password" required autofocus><p><button>Open the sandbox</button></p></form>""", agent)


def _why(row):
    record, review = row["record"], row["review"]
    if review and review["action"] == "reject":
        return "Ruth: " + review["reason"]
    if row["state"] == "failed":
        return record["error"] if record.get("error") else words(record["reason_code"])
    if record.get("decision"):
        return record["decision"]["rationale"]
    return record.get("error") or "Stopped by a fixed rule before the model was asked."


def queue(agent, rows, outbox, error=""):
    running = any(r["running"] for r in rows)
    lines = "".join(f"""<tr><td><a href="/account/{quote(r['id'])}">{escape(r['id'])}</a></td>
<td class="n">{r['fixture']['account']['days_past_terms']}</td><td class="n">{money(r['fixture']['account']['balance_cents'])}</td>
<td class="state {r['state']}">{'Reading now' if r['running'] else STATE[r['state']]}</td></tr>""" for r in rows if r["state"] != "released")
    holds = "".join(f"""<tr><td><a href="/account/{quote(r['id'])}">{escape(r['id'])}</a></td>
<td>{escape(words(r['record']['reason_code']) if not r['review'] else 'held by Ruth').capitalize()}</td><td>{escape(_why(r))}</td></tr>"""
                    for r in rows if r["state"] == "held")
    sent = "".join(f"""<tr><td><a href="/account/{quote(o['account_id'])}">{escape(o['account_id'])}</a></td>
<td>{escape(o['text'])}</td></tr>""" for o in outbox)
    note = f'<p class="error" role="alert">{escape(error)}</p>' if error else ""
    waiting = any(r["state"] in ("new", "failed") for r in rows)
    start = ('<form method="post" action="/run"><button>Read the accounts that wait</button></form>'
             if waiting and not running else "")
    table = lambda head, body, empty: (f'<div class="scroll"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'  # noqa: E731
                                       if body else f'<p class="soft">{empty}</p>')
    return page("Overdue accounts", f"""{note}<h2>The queue</h2>
{table('<th>Account</th><th class="n">Days past terms</th><th class="n">Balance</th><th>What the agent decided</th>', lines, 'No account is waiting.')}{start}
<h2>Holds, waiting for a person</h2>{table('<th>Account</th><th>Reason</th><th>Why</th>', holds, 'No account is held.')}
<h2>Outbox</h2><p class="soft">A released reminder becomes a row here. It goes nowhere.</p>
{table('<th>Account</th><th>Reminder</th>', sent, 'Nothing was released.')}
<h2>Add account</h2><form method="post" action="/accounts"><label for="j">A fictional account, as JSON in the shape of data/fixtures</label>
<textarea id="j" name="fixture" required spellcheck="false"></textarea><p><button class="plain">Add account</button></p></form>""", agent, running)


def _facts(pairs):
    return '<div class="scroll"><table class="facts"><tbody>' + "".join(
        f"<tr><th scope=\"row\">{escape(k)}</th><td>{escape(str(v))}</td></tr>" for k, v in pairs) + "</tbody></table></div>"


def account(agent, row, error=""):
    fixture = row["fixture"]
    a, record, yes = fixture["account"], row["record"], lambda v: "Yes" if v else "No"
    note = f'<p class="error" role="alert">{escape(error)}</p>' if error else ""
    if row["state"] == "new":
        decision = '<p class="soft">The agent has not read this account yet.</p>'
    else:
        title = "Stopped by Ruth" if row["review"] and row["review"]["action"] == "reject" else STATE[row["state"]]
        reason = "" if row["state"] == "failed" else f"<p>Reason: {escape(words(record['reason_code']))}</p>"
        letter = f'<p class="letter">{escape(record["draft"])}</p>' if record["draft"] else ""
        decision = f"""<div class="box"><p class="state {row['state']}">{title}</p>{reason}<p>{escape(_why(row))}</p>{letter}
<p class="soft">Read by {escape(row['build_id'] or 'an unknown build')}</p></div>"""
    if row["state"] == "drafted":
        hidden = (f'<input type="hidden" name="run_id" value="{escape(row["run_id"])}">'
                  f'<input type="hidden" name="draft_hash" value="{escape(record["draft_hash"])}">')
        decision += f"""<h2>Ruth's part</h2><form method="post" action="/account/{quote(a['id'])}/release">{hidden}<button>Release this draft</button></form>
<form method="post" action="/account/{quote(a['id'])}/hold">{hidden}<label for="r">Or hold it, with a reason</label>
<input id="r" name="reason" required maxlength="500"><p><button class="plain">Hold</button></p></form>"""
    if row["running"]:
        decision += '<p class="soft">The agent is reading this account now.</p>'
    elif row["state"] != "released":
        decision += f"""<form method="post" action="/account/{quote(a['id'])}/run"><button class="plain">
{'Read this account' if row['state'] == 'new' else 'Read it again'}</button></form>"""
    seen = {r["source"] for r in record["retrieved_records"]} if record else None
    shown = agent.readable(fixture)["sources"]
    if record and record["retrieved_records"]:  # exactly what that run read, which may be another build's
        shown = {r["source"]: {"status": "available", "records": r["data"]}
                 for r in record["retrieved_records"] if r["source"] != "receivables"}
    sources = ""
    for name, source in shown.items():
        if not seen and name == "crm_notes":
            continue  # the launch profile does not read them
        items = "".join(f"<p>{escape(x['text'])}" + (f" <span class=\"soft\">({escape(x['timestamp'][:10])})</span>" if x.get("timestamp") else "")
                        + "</p>" for x in source["records"])
        empty = "Nothing on record." if source["status"] == "available" else "This source did not answer."
        sources += f"<h3>{SOURCE.get(name, escape(name))}</h3>{items or f'<p class=soft>{empty}</p>'}"
    stopped = ('<p class="soft">A fixed rule stopped this account before the agent read the sources below.</p>'
               if record and not record["retrieved_records"] else "")
    facts = _facts([("Name on the account", a["display_name"]), ("Invoice", a["invoice_id"]), ("Open balance", money(a["balance_cents"])),
                    ("Already paid", money(a["paid_cents"])), ("Days past terms", a["days_past_terms"]), ("Invoices so far", a["invoice_count"]),
                    ("Counter customer", yes(a["counter_account"])), ("Purchase order", a["po"] or "Not required"),
                    ("Dispute flag", yes(a["dispute"])), ("Bankruptcy or legal flag", yes(a["bankruptcy_or_legal"])),
                    ("Negotiation flag", yes(a["active_negotiation"])), ("Contact hold", yes(a["contact_hold"])),
                    ("Invoice memo", a["memo"] or "Empty"), ("Read as of", fixture["as_of"][:10])])
    return page(f"Account {a['id']}", f"""<p><a href="/">Back to the queue</a></p>{note}<h2>What the agent decided</h2>{decision}
<h2>What the agent sees</h2>{stopped}{facts}{sources}""", agent, row["running"])
