# Contributing to Switchyard

Start with a session that was hard to follow. What did the agent do, and what did the dashboard show? Replace private details with a short synthetic example.

## Work locally

Use Python 3.9 or later and Node.js for the JavaScript syntax check. Create a topic branch and keep the change focused.

| Command | What it checks |
| --- | --- |
| `make demo` | Opens a loopback listener with disposable data at http://127.0.0.1:8766. |
| `make test verify` | Runs the Python tests, checks JavaScript syntax and looks for whitespace errors. |
| `make browser` | Drives WebKit and Chromium against a running demo and writes screenshots under `.local/`. |
| `make doctor` | Reads your local session logs and prints a summary. Use it only on a machine you control. |

The optional browser suite needs Playwright for Node.js. Install it locally with `npm install --no-save --package-lock=false playwright` and run `npx playwright install chromium webkit`. Start the demo in one terminal and run the browser checks in another.

## Where to make changes

* `collector.py` reads session logs. Keep it self-contained because the hub can run it on another machine over SSH.
* `switchyard.py` serves the API and owns board edits, request receipts and Claude invocations.
* `proxy.py` checks which process opened the connection. Include a rejection test for any change to access control.
* `web/` contains the browser interface. Check both a narrow phone and a desktop before opening a pull request.

Run `make test verify` and describe what you tested. Use demo data for every screenshot and fixture.
