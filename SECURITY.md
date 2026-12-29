# Reporting a security issue

Report vulnerabilities privately through [GitHub security advisories](https://github.com/gabe-ochoa/Switchyard/security/advisories/new). If that form is unavailable, open an issue asking for a private contact method. Leave out the vulnerability details.

Include the affected commit, macOS version and a reproduction using synthetic data. Remove machine names, private paths, session IDs, prompts, account details and credentials. Fixes target the current main branch.

## Trust boundary

Switchyard runs with the Mac user's file access. It trusts that user, root and devices signed in to Tailscale as the configured owner. It checks the process at the other end of the loopback connection before trusting the proxy's login header. Keep the proxy check enabled. Never expose the demo to a network or use a public tunnel.

Treat transcript text and answers as private, untrusted content. Read the [data coverage and privacy notes](docs/setup.md#data-coverage-and-privacy) before connecting a host or sending context to Claude.
