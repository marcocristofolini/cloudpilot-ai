# Security policy

CloudPilot AI is a portfolio/MVP project, not a production service. Please report vulnerabilities privately
through GitHub's "Report a vulnerability" (Security tab) rather than a public issue.

Scope notes for reviewers:
- Authentication is **demo identity only** (`Bearer demo:<user>`); it must never be exposed to untrusted networks.
- No AWS credentials are required or stored. Bedrock and GitHub App access are optional and use IAM roles / short-lived
  installation tokens; none of that was exercised against real AWS/GitHub in this build.
- Controls and known limitations are described in [docs/security.md](docs/security.md).
