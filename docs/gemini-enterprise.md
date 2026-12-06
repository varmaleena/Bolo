# Gemini Enterprise readiness

Read-only app discovery on 4 December 2026 returned HTTP 403 in project `work-511514` for the locations queried by agents-cli. This establishes an access blocker, not proof that no app exists. Registration has not been performed.

The Gemini app supports a text companion, not Bolo's native bidirectional voice transport. Keep audio in Bolo. The A2A card describes the implemented read-only audit/scorecard capabilities and does not advertise transaction execution or unsupported streaming/push notifications.

The current customer gateway requires verified organization sessions and blocks the legacy `/a2a` invocation path. **Do not make it anonymous to force registration.** Before publishing, implement and test a service/user authorization bridge with an explicit organization mapping, configured audience and least-privilege read access. Discovery of an agent card alone is not an integration.

Required next steps:

1. Obtain authorized access to the intended Gemini Enterprise app and confirm its resource ID.
2. Deploy the current Bolo release with verified cloud settings and durable storage.
3. Implement the authenticated text companion bridge and demonstrate cross-tenant rejection.
4. Register the deployed text companion using the correct app ID and service identity; verify a real query in Gemini Enterprise.
5. Capture registration and successful authorized query evidence for judges. Never claim publication from a dependency, card or screenshot alone.

Model IDs and regions come from `config/models.yaml`; quota and model availability need live acceptance. Do not copy historical model names or old public URLs from video scripts.
