<p align="center"><img src="web/mark.svg" width="80" alt=""></p>
<h1 align="center">Switchyard</h1>
<p align="center">
  <a href="#try-it">Try it</a> · <a href="docs/setup.md">Connect your Mac</a> · <a href="CONTRIBUTING.md">Contribute</a>
</p>

You left a coding agent running on your Mac. Is it still working or has it spent the last hour waiting for you? Open Switchyard on your phone to see the latest exchange in Codex, Claude Code or Gemini.

<p align="center">
  <img src="docs/images/sessions.png" width="31%" alt="Session list with one agent waiting for input">
  <img src="docs/images/conversation.png" width="31%" alt="Claude asking whether to keep the old search index for rollback">
  <img src="docs/images/work.png" width="31%" alt="Work board with sessions grouped by lane">
</p>

## Try it

The demo runs on Python 3.9 or later with the standard library. It uses sample conversations and simulated answers, so your own session files stay private.

```sh
git clone https://github.com/gabe-ochoa/Switchyard.git
cd Switchyard
make demo
```

Open [the demo](http://127.0.0.1:8766) on the same computer. Pick **Needs input**, open the search migration and move it to **Review**. Check the **Work** tab to see the card. Stop the demo with Control-C.

## Connect your phone

[Set up private access](docs/setup.md) on a Mac running Tailscale. The service runs under your login. It reads recent local transcripts and checks for changes every six seconds. The phone refreshes every eight seconds while the page is visible.

On a small screen, tap **Filters** to choose an agent or host. Open a session and unfold your iPhone Duo to [see the list beside the conversation](docs/images/duo.png). **Ask list** uses the filtered sessions. **Ask AI** in the conversation uses that session alone.

| Question | Where to look |
| --- | --- |
| Which agent needs me? | **Sessions** shows recent work. Filter by machine or agent, search a branch, or include automated jobs. |
| Where did I leave off? | Open the conversation and tap **Latest message**. Copy the resume command to continue in the original project on the Mac. |
| What needs review? | Choose a lane in the session. **Work** keeps the board on the Mac across restarts. |
| Which PR was that? | **Pulls** collects GitHub links mentioned in sessions. A mention alone tells you nothing about authorship or merge status. |
| What did the runs cost? | **Usage** shows token counts and cost estimates where the agent recorded them. Each card shows how many sessions reported data. |

Open [**Ask AI**](docs/images/models.png) and pick Codex, Claude or Gemini. Choose the model and check the excerpts before sending them to the selected provider. You can ask Codex about a Claude session or Gemini about a Codex session. If a request fails, Switchyard never redirects it to another provider. **Fork in Claude** uses the full saved history of an eligible local Claude session. Live terminal input and approvals stay in the original client.

Switchyard infers agent states from log events. A question can look like a request for input. A working session with no log updates for 15 minutes becomes uncertain. See [data coverage and privacy](docs/setup.md#data-coverage-and-privacy) before connecting real histories.

## License

[Apache License 2.0](LICENSE) · [Notice](NOTICE)
