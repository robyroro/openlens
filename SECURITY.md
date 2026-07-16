# Security policy

## Reporting a vulnerability

Please do not publish exploit details in a public issue. Open a private security advisory in the
repository and include the affected version, reproducible steps, impact, and any suggested fix.

## Deployment guidance

The alpha release is intended for a trusted analyst workstation or private network. Before a
multi-user or internet-facing deployment:

- Put the API behind authenticated TLS termination.
- Restrict CORS origins and network access to the workbench.
- Use PostgreSQL with encrypted backups and a documented retention policy.
- Add authentication and case-level authorization; these are roadmap items, not present in v0.1.
- Review each source's terms and configure a truthful contact-bearing user agent.
- Treat exports and raw observations as sensitive research data.
- Do not add generic URL fetchers. New network adapters should use fixed, reviewed endpoints and
  validate all interpolated identifiers.

Built-in IP RDAP collection rejects non-global addresses. URL seeds are normalized but are never
fetched directly, avoiding a generic SSRF path.
