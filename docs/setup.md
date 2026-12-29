# Private access from a phone

Start with the [demo](../README.md#try-it). Live mode reads private conversations. Use a Mac and Tailscale account you control. Anyone with access to a device signed in as the configured owner may be able to read the dashboard and submit questions.

## Install on macOS

The current installer expects an Apple Silicon Mac with Command Line Tools, Python at `/usr/bin/python3` and the root-owned Homebrew daemon at `/opt/homebrew/opt/tailscale/bin/tailscaled`. The App Store version and other daemon paths are unsupported. The proxy check rejects connections when it cannot verify the process. Keep the Mac awake and sign in again after a reboot.

1. Check `tailscale status` and `tailscale serve status`. Find the login used by the phone and the full DNS name for the Mac. Confirm HTTPS port 8443 is free. Tailscale HTTPS certificates can put the device DNS name in public certificate transparency records.
2. Run `make doctor` in a clean Git checkout. It scans local histories and prints counts and CLI availability. The optional Claude features use the existing login and expect `~/.local/bin/claude`.
3. Replace the example login and hostname below with yours. Install as the signed-in user.

```sh
/usr/bin/python3 install.py --owner 'you@example.com' --authority 'your-mac.example.ts.net:8443'
curl -i http://127.0.0.1:18765/api/sessions
```

The direct request should return **403**. If the request succeeds, stop and check which process owns the port. Once you have confirmed the denial, add the private route.

```sh
tailscale serve --bg --https=8443 http://127.0.0.1:18765
tailscale serve status
```

4. Check that the mapping is tailnet only. Never expose the demo or use Funnel. Connect your phone to Tailscale and open `https://your-mac.example.ts.net:8443/` with the actual hostname. In Safari, use **Add to Home Screen** for quick access.
5. Check `/healthz` from a second device on the tailnet. It exposes only readiness and the installed Git revision. A different login should get 403 for the dashboard and API.

Optional SSH peers require an existing, verified SSH alias and a compatible Python 3 interpreter. Add `--host ALIAS` for each trusted peer during installation. The collector runs over SSH without installing a service on the peer. Failed polls leave the last snapshot read-only until the next successful scan.

## Data coverage and privacy

Switchyard reads up to 60 recent JSONL files per provider. It supports Claude Code and Codex. Cursor support has only been tested with fixtures. Large files use a bounded head and tail. A session shows up to 24 messages of 4,000 characters each. Tool payloads, reasoning and sidechain messages are excluded. Redaction catches some credential formats and can miss secrets. Check the preview before sharing text with Claude.

Questions can include up to eight sessions. A fork includes the full saved Claude context, including tool history outside the preview. The app disables tools and session persistence for its Claude turn. The provider may still retain data under your account terms.

The service keeps recent conversations in memory. The board, request hashes and answer receipts live in SQLite under `~/.local/share/switchyard`. Answers remain on disk. The browser stores the latest request ID in the tab. Reopen the last answer from the host menu if you lose a response. The hub never automatically retries a request with an uncertain outcome.

Usage groups whole-session totals by the day of last activity. Prices come from recorded estimates and may differ from billed amounts.

## Stop or upgrade

Verify that port 8443 still maps to Switchyard before removing it. These commands leave the board and receipts intact.

```sh
tailscale serve status
tailscale serve --https=8443 off
launchctl bootout "gui/$(id -u)/com.gabeochoa.switchyard"
```

Move `~/Library/LaunchAgents/com.gabeochoa.switchyard.plist` to a private backup location to prevent a restart on login. Keep the old revision directory with it for recovery. For an upgrade, install from a new commit and repeat the checks above.

## Verification and troubleshooting

The source preview passed the Python tests on macOS with system Python 3.9.6. The demo passed browser tests in mobile WebKit and desktop Chromium. A second machine reached the private health endpoint and was denied access to session data. A signed-in phone has yet to be tested.

If an owner device gets 403, check that the phone uses the exact login passed to the installer, the address includes port 8443 and the Mac runs the supported daemon. Tagged devices can lack a user identity. Keep the access checks in place while diagnosing the problem.

The tested account could run the Serve commands without sudo. If the daemon refuses your account, stop and ask your tailnet administrator. Stop before installing if any existing service uses 8443.

## Remove local data

Follow the stop procedure first. The installer keeps each revision under `~/.local/share/switchyard/<git-commit>`. For a full uninstall, remove the private Switchyard directory and any copies of the launch plist and revision backups you made. This permanently deletes board state and stored answers. Keep any backups private because the plist contains the owner login and device address. Removing Switchyard leaves the original coding agent histories in place.
