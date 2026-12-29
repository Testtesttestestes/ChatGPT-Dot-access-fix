# Dot Computer Use Recovery 0.1.0

A Windows **manual diagnostic and recovery** plugin for the configuration issue discussed in [openai/codex#68632](https://github.com/openai/codex/issues/68632). It is not an official OpenAI fix and does not change security or Computer Use permission settings.

- Read-only by default: reports three known configuration indicators, candidate ID, and file SHA-256.
- Repair is explicitly invoked only after confirming the candidate and approving the changes. It saves the original bytes, adds missing USERPROFILE to env_vars, sets an absent cwd to workspace, creates a missing workspace directory, and verifies the result. Existing conflicting cwd or malformed configuration is refused.
- The newest candidate is not guaranteed active; independently verify the target. No automatic repair, service stopping, background execution, hooks, telemetry, network calls, or permission grants.
- The executor restart and direct Computer Use test are distinct, separately authorized steps.

Install in a local Codex marketplace using the portable manifest or compatibility manifest provided. The plugin folder contains the script, workflow, and fixture-only tests. Python 3.8+ is required; run on Windows.
 
Read-only diagnosis (in the plugin folder): `python -B scripts/dot_recovery.py`

Fixture-only tests: `python -B tests/test_dot_recovery.py`

Do not automatically apply a repair merely because a test fails. The script does not use or bypass security controls and should be run under the normal workspace permission system. Read the bundled skill before applying a repair.

## Local installation

1. Clone or download this repository and place the plugin directory at `~/.codex/plugins/dot-computer-use-recovery` on the Windows computer that runs ChatGPT Desktop.
2. In your personal marketplace at `~/.agents/plugins/marketplace.json`, add the following entry to the existing `plugins` array (preserve any other entries):

```json
{
  "name": "dot-computer-use-recovery",
  "source": {
    "source": "local",
    "path": "./.codex/plugins/dot-computer-use-recovery"
  },
  "policy": {
    "installation": "AVAILABLE",
    "authentication": "ON_INSTALL"
  },
  "category": "Productivity"
}
```

If you do not have a personal marketplace yet, create a JSON object with a `name`, an `interface.displayName`, and a `plugins` array containing this entry. Then install it from the local marketplace or run `codex plugin add dot-computer-use-recovery@<marketplace-name>`. See the [official local plugin packaging instructions](https://developers.openai.com/plugins/build/plugins).

The helper was tested against seven synthetic configuration scenarios. The live manual workaround was separately verified on Windows 10 in the original Dot conversation; the packaged helper was only run in diagnostic mode against the live configuration, not used to make a second live repair. Your results may differ.
