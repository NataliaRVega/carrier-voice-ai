# CarrierVoice AI

**Platform-agnostic reference implementation — simulated environment, not production.**

CarrierVoice AI is a generic backend for conversational agents that execute controlled enterprise freight workflows. It evolved from Natalia Vega's original [Forward Deployed Engineer (FDE) project](https://github.com/NataliaRVega/fde-carrier-automation), which remains unchanged. The original implementation is Natalia's work; this derivative includes AI-assisted engineering improvements.

The core is independent of any conversational AI vendor. It exposes typed REST APIs for voice, chat, or custom agent orchestration platforms. ElevenLabs is the first documented example adapter, not a runtime dependency.

## Source and quick start

Clone this repository and run the commands below from the project directory.

```bash
git clone https://github.com/NataliaRVega/carrier-voice-ai.git
cd carrier-voice-ai
```

Browse the [backend](src/carrier_sales/), [tests](tests/), [documentation](docs/) and [integration templates](integrations/). The [original source archive](carrier-voice-ai-source.zip) is retained as a publication snapshot.

## Platform integrations

| Platform | Status |
| --- | --- |
| Any agent with authenticated HTTP tools | Generic REST API and OpenAPI contract |
| ElevenLabs Agents | Manual tool mapping, prompt and evaluation scenarios; live integration pending |
| Other voice/chat or custom platforms | Adapt the REST contract; not independently tested |

No vendor account, SDK, or LLM is required to run or test the backend.

## Architecture and capabilities

- FastAPI tools backed by a deterministic state machine and business policies.
- Authenticated webhooks and conversation-bound context.
- Simulated carrier checks, OTP, load search, negotiation, booking and handoff.
- SQLite transactions, persistent session audit records and unique simulated reservations.
- 40 automated regression, adversarial and concurrency tests passed locally.

```mermaid
flowchart TD
    A[Conversational platform] -->|Authenticated REST tools| B[FastAPI]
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

Open the interactive API documentation at http://127.0.0.1:8000/docs. For POST tools, provide a server-side Authorization Bearer token and X-Conversation-ID header matching call_id. Use a distinct ID for each conversation.

```bash
pytest -q
```

## ElevenLabs integration

The [ElevenLabs integration directory](integrations/elevenlabs/) includes an integration guide, tool definitions, agent prompt and evaluation scenarios. These are configuration artifacts, not a provisioned agent. No credentials are stored.

## Security boundaries and limitations

- Synthetic fixtures only: no real freight, OTP delivery or human transfer.
- The shared token authenticates trusted webhook callers, not individual human identities. Production requires independently issued credentials, identity binding and tenant authorization.
- Spoken consent is simulated; real bookings require validated consent, durable remote idempotency and reconciliation.
- SQLite is intended for a single shared-volume sandbox. No retention policy, encrypted storage or global rate limiter is implemented.
- The internal rate ceiling is not directly returned; repeated probes may still infer bounds.
- The legacy TCP adapter is historical reference only; external writes are disabled in the sandbox API.
- Docker and live conversational tests have not been verified. Hosted Python test results are available in [GitHub Actions](https://github.com/NataliaRVega/carrier-voice-ai/actions/workflows/ci.yml). No real business impact or latency metrics are claimed.

See [docs/changes.md](docs/changes.md) for provenance and implementation details.
