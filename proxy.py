"""Authenticate the transport before trusting reverse proxy identity headers."""

import re
import subprocess


def from_serve(peer, local):
    if peer[0] != "127.0.0.1" or local[0] != "127.0.0.1":
        return False

    def addr(pair):
        return f"{pair[0]}.{pair[1]}"

    try:
        rows = subprocess.check_output(
            ["/usr/sbin/netstat", "-anvW", "-p", "tcp"], text=True, timeout=2
        )
        for line in rows.splitlines():
            fields = line.split()
            if fields[3:6] != [addr(peer), addr(local), "ESTABLISHED"]:
                continue
            hit = re.search(r"\btailscaled:(\d+)\s", line)
            if not hit:
                return False
            proc = subprocess.check_output(
                ["/bin/ps", "-p", hit[1], "-o", "uid=,comm="], text=True, timeout=2
            )
            return proc.split() == ["0", "/opt/homebrew/opt/tailscale/bin/tailscaled"]
    except (OSError, subprocess.SubprocessError):
        pass
    return False
