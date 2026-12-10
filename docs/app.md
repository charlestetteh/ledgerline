# The local app

A browser-based entry program that runs only on the preparer's own computer.

## Running it

On a Mac, double-click `run.command` in the repository folder (or run `./run.command` in Terminal).
The first run sets up what it needs in a `.venv` folder beside it, then starts the app and opens
the browser. It needs Python 3.12 or newer (`python3 --version`). By hand, the same thing is:

    python3 -m pip install cryptography starlette uvicorn jinja2
    python3 -m ledgerline.app --vault ~/Ledgerline/clients.vault

Then open http://127.0.0.1:8765 in a browser. Stop it with Ctrl-C in the terminal.

The first run asks for a passphrase (12 characters or more) and creates the client file. **The
passphrase cannot be recovered.** If it is lost, the returns in the file are lost with it. Write it
down and keep it somewhere other than the computer.

Keep the client file out of iCloud, Dropbox and similar synced folders. `~/Ledgerline/` is the
default because it is not synced. Back the file up to an encrypted drive.

## What it does

- A list of returns, each stored encrypted (see `ledgerline/vault.py`).
- Entry screens grouped by subject. Each field is checked as it is entered and saved at once.
  A refused entry says why and is not stored.
- A results panel beside every screen: federal AGI, taxable income, tax, payments, refund or amount
  owed, and the Ohio and school district figures. A figure shows "needs answers" until every
  question behind it is answered.
- "Forms, line by line": every line of the 1040, its schedules, Form 8879 and the Ohio returns, with
  a print layout. It is a worksheet for review and for copying onto official forms, not a form to mail.
- Where a figure comes from: select any line in the forms view, or any figure in the results panel,
  to see the facts it was worked out from, and select those to go deeper.
- "Questions still needed": the next answers the return is waiting on, in interview order. An answer can bring up follow-ups, so the list is reloaded after answering.
- Warnings when a return uses something the rules do not yet cover (see `docs/ty2026.md`).

## What it does not do yet

- It does not file anything. Nothing leaves the computer.
- It does not fill in official forms, and the e-file output (docs/mef.md) is not usable for filing yet.
- Field names come straight from the rule dictionary and some read awkwardly. "More entries" lists
  hold rarely used fields that have not been sorted into screens.
- One preparer, one browser at a time.

## Safety choices

- The server listens on 127.0.0.1 only and refuses requests addressed to any other host name.
- Every request needs the session cookie; every change also needs a token carried by the page.
- The file locks after 15 minutes without activity, and on "Lock".
- Pages load nothing from the internet and are not cached by the browser.
- Decrypted returns exist only in the running program's memory.

## Tests

`tests/test_app.py` drives the app in-process: access rules, a worked return checked against
hand-computed figures, refused entries, add/remove, delete, and a check that no client text is
readable in the file on disk. A browser walk-through (Chromium via Playwright) was run by hand on
2026-12-09; it is not part of the automated suite.

## Look and layout

The interface follows what current finance and professional tax tools have in common:

- The bottom line comes first: federal and Ohio refund or amount owed sit at the top of the results
  panel on every screen, each a link to where the number comes from.
- The menu is grouped in the order a return is worked (client, income, deductions and credits,
  state, finish). Each section shows how many items it holds or how many answers it is waiting on.
- Numbers are right-aligned in tabular figures with thousands separators; rules are hairlines.
- Status is always said in words ("Needed", "Needs answers", "amount owed"), never by colour alone.
- Keyboard first: Enter moves to the next entry, every control has a visible focus ring.
- Compact and roomy row heights (the button in the top bar; remembered on this computer),
  a dark theme that follows the system setting, and a layout that folds for narrow windows.
- No outside fonts, scripts or images, so it works with the network off and nothing leaves the machine.
