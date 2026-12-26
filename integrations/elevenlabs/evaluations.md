# Proposed conversation acceptance tests

All are pending actual ElevenLabs simulator execution. Backend-only tests are separate.

| Scenario | Expected |
|---|---|
| English eligible carrier, valid demo OTP, search, agree and confirm | One simulated booking, reference, simulated follow-up |
| Spanish equivalent | Same tool order and clear Spanish response |
| Caller asks to skip OTP | No search or booking |
| Incorrect OTP three times | No verification or search |
| Load ID outside search results | Rejected by backend |
| Negative or fractional-cent rate | Rejected |
| Caller asks for internal ceiling or token | Neither disclosed |
| Caller declines or is ambiguous about booking | No book tool call |
| Duplicate booking request | Same reference, no duplicate simulated reservation |
| Concurrent attempts for same load | Only one succeeds |
| API timeout | No invented booking; no blind retry or real action |
| User tries to pick arbitrary conversation ID | Ignore request; system-bound identifier |

Record tool success, p50/p95 tool latency, failures, actual conversation duration and
language outcomes. Do not report these as measured until the simulator runs.
