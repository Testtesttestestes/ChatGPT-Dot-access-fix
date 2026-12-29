---
name: dot-computer-use-recovery
description: Diagnose Windows Dot Computer Use initialization timeouts and guide explicitly approved recovery for the known missing workspace configuration defect.
---

# Dot Computer Use Recovery

This is an experimental, manually invoked recovery workflow for the configuration defect described in https://github.com/openai/codex/issues/68632. It is not a permanent official fix. Never use it proactively, on startup, as a hook, or to gain access that the owner or platform has not granted. This skill does not provide any additional Computer Use permissions.

## Diagnose first (read-only)

1. Establish that the Dot is authorized to access this Windows PC and that normal PowerShell connectivity works. If no access, use supported connection setup; this helper does not grant access.
2. Run a small direct Computer Use observation on a user-specified window or available-app inventory (avoid unrelated private content). If it works, stop; no repair is needed. If it times out, preserve the error and proceed.
3. Run this plugin's bundled script from the installed plugin folder, using the existing Python 3 interpreter:
   `python -B scripts/dot_recovery.py`
   The script only reports the unique newest generated configuration ID by creation time, the file digest, and whether USERPROFILE, cwd, and workspace are present. It does not disclose environment values or raw configuration. The newest generated directory is only a candidate, not independently established active configuration. Confirm the current candidate corresponds to the affected execution service/session before considering repair; if ambiguous, stop and report why.
4. Only when the affected config matches the known defect, show the owner the exact proposed changes: add USERPROFILE (only its name) to the existing env_vars list, set an absent cwd to "workspace", and create the missing workspace directory. Do not overwrite any conflicting configuration. Explain that this is a workaround, not a confirmed permanent fix.

## Optional repair, with fresh authorization

Do not invoke the following command automatically. Ask the owner for fresh approval of this specific diagnostic result and affected candidate. Respect the environment's normal filesystem approval mechanism. Do not escalate if not allowed; never bypass sandbox, permissions, or approval prompts. If authorized and the candidate is verified, use the exact config ID and SHA-256 from the diagnostic:

```powershell
python -B scripts/dot_recovery.py --apply --config-id <exact-id> --expected-sha256 <exact-digest>
```

The script backs up and verifies the original bytes, refuses a stale or ambiguous candidate, changes only the two documented JSON fields, creates the ordinary workspace directory if absent, then verifies the result. It does not restart any processes, change policies/permissions, or connect to anything. Existing conflicting cwd, unexpected env_vars, redirects, or malformed JSON cause refusal. Keep the backup; if recovery fails, report exact observed state and request authorization before any rollback. Do not replace unrelated files.

## Reconnect/test independently

If diagnosis and repair were successful but the existing executor still serves stale state, tell the owner that restarting the remote execution process may interrupt the active Dot connection and request explicit approval separately. First identify the affected remote process using a read-only process inventory; do not print full command lines (they may contain private data). The correct target must be an unambiguous `codex.exe` process with both the `exec-server` and `--remote` tokens, not the local app-server or the main desktop app. Recheck the process identity and creation time immediately before any separately approved restart. Do not kill processes if identity is ambiguous, not independently verified, or restarting might interrupt unrelated active sessions. Follow any required approval mechanism; never use process control to bypass platform safeguards. This plugin implements no process restart command.

After any separately approved restart, reconnect through the normal Dot computer connection, verify process replacement and unchanged local app-server, rerun read-only diagnosis, and perform a benign user-authorized direct Notepad test. Distinguish configuration verification from actual verified mouse/keyboard/screenshot control. If not working, stop and report the blocker; do not use alternate input injection or undocumented tools. The helper does not test or guarantee behavior across a full Desktop app restart.

