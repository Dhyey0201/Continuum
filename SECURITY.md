# Security

Continuum is a hackathon prototype that stores **synthetic demo data only**.

- Secrets come from environment variables; `.env` is git-ignored. Never commit tokens or AWS credentials.
- Every data query is scoped by the authenticated owner; client-supplied owner IDs are never trusted.
- `DEMO_MODE` and demo reset endpoints are refused in production configuration.
- Conversation text, calendar events and evidence are treated as untrusted data, never as instructions.

To report a vulnerability, open a private GitHub security advisory on this repository rather than a
public issue.
