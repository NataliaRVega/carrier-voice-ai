# ElevenLabs Agents — manual sandbox setup

Status: configuration guide only. No API calls to ElevenLabs, live agent, voice ID,
telephony or public endpoint have been created.

1. Deploy the generic mock-only backend behind a private authenticated HTTPS endpoint.
2. Store a randomly generated backend bearer token as a server-side secret in ElevenLabs.
   Never include it in the agent prompt, browser or repository.
3. Create a private agent; choose English and Spanish, and paste agent-prompt.md.
4. In Tools, create webhook/server tools from tools.json (a human-readable mapping,
   not an API import format). Use the backend HTTPS origin plus each path.
5. Add Authorization: Bearer <secret> and X-Conversation-ID bound to the reserved
   system__conversation_id dynamic variable. Bind the call_id body parameter to
   the same system variable, never an LLM-generated parameter.
6. For the remaining body parameters use the types in tools.json. Test each
   authenticated webhook individually; do not enable real phone routing.
7. Test the scenarios in evaluations.md in the ElevenLabs simulator and document
   actual outcomes. No agent should be made public without review.

Official docs:
- https://elevenlabs.io/docs/eleven-agents/customization/tools/webhook-tools
- https://elevenlabs.io/docs/eleven-agents/customization/personalization/dynamic-variables

The fixed shared token and system conversation ID are suitable for this restricted
demo only. They do not independently authenticate the end user.
