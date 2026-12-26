# CarrierVoice AI

**Platform-agnostic reference implementation — simulated environment, not production.**

CarrierVoice AI is a generic, platform-agnostic reference backend for
conversational agents that need to execute controlled enterprise freight workflows.
It evolved from Natalia Vega's original
[FDE (Forward Deployed Engineer) project](https://github.com/NataliaRVega/fde-carrier-automation),
which remains independently maintained and unchanged.

The core is intentionally independent of any conversational AI vendor. It exposes
typed REST APIs for voice, chat, or custom agent orchestration platforms. ElevenLabs
is the first documented example adapter, not a runtime dependency.

The project uses synthetic carrier, shipment and rate fixtures. It is a technical
portfolio demonstration, not a live freight service. The original implementation
is Natalia's work; this derivative includes AI-assisted engineering improvements.

## Platform integrations

| Platform | Status |
| --- | --- |
| Any agent with authenticated HTTP tools | Generic REST API and OpenAPI contract |
| ElevenLabs Agents | Manual tool mapping, prompt and evaluation scenarios; live integration pending |
| Other voice/chat or custom platforms | Adapt the same REST contract; not independently tested |

No vendor account, SDK, or LLM is required to run or test the backend.

## What it demonstrates

- FastAPI tool endpoints backed by a deterministic state machine.
- Authenticated webhook calls and conversation-bound context.
- Simulated carrier checks, OTP, load search, negotiation and booking.
- SQLite transactions, persistent session audit records and unique simulated reservations.
- Automated regression, adversarial and concurrency tests.

```mermaid
flowchart TD
    A[ElevenLabs Agent - planned] -->|HTTPS authenticated server tools| B[FastAPI]
    B --> C[Deterministic policies and state machine]
    C --> D[(SQLite sessions and reservations)]
    C --> E[Mock carrier registry / OTP / TMS]
    E --> F[Mock human handoff]
```

## Run locally (Python 3.11+)

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e '.[dev]'
export CARRIER_SALES_API_TOKEN="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
export CARRIER_DB_PATH=data/carrier.sqlite3
uvicorn carrier_sales.api.app:app --host 127.0.0.1 --port 8000
```

See the interactive OpenAPI documentation at http://127.0.0.1:8000/docs.
For all POST tools, provide a server-side Authorization Bearer token and
X-Conversation-ID header matching call_id. Use a distinct ID for each conversation.
The optional local-test bypass is disabled by default and must never be used online.

```bash
pytest -q
```

## ElevenLabs

See [integration guide](integrations/elevenlabs/README.md) and the
[agent instructions](integrations/elevenlabs/agent-prompt.md). These are
configuration artifacts, not a provisioned agent. No credentials are stored.

## Security boundaries / known limitations

- Mock-only API; real TMS network calls are intentionally disabled.
- The demo OTP is a fixed fictional fixture; expiry, send-before-verify and
  attempt controls do not make it real identity verification.
- The shared token authorizes trusted webhook callers, not individual human identities.
  A caller with the token could impersonate other conversations. Production requires
  independently issued credentials, identity binding and tenant authorization.
- A spoken confirmation is simulated using a strict boolean. Real bookings require
  independently validated consent, durable remote idempotency and reconciliation.
- SQLite is appropriate for a single shared-volume sandbox, not distributed replicas.
  No retention policy, encrypted storage or global rate limiter is implemented.
- Mock bookings and handoffs are not real shipments or real transfers.
- Negotiation outputs hide the internal ceiling field; repeated probes can still
  infer bounds. No commercial data should be used.
- Original workflow functions and TCP adapter remain as historical reference;
  not the public API path. Full domain refactor, integration testing and CI run pending.
- No actual business impact, live latency, or ElevenLabs conversational success
  metrics have been measured.

See [changes](docs/changes.md) for provenance and status.
