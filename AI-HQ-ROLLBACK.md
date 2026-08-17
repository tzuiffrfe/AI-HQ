# AI-HQ Rollback

## Codex file backup

Backup captured before the compact-policy pass:

`C:\Users\Admin\Documents\AI-HQ\backup\20260808-215843`

The backup contains only non-secret configuration text:

- `codex-config.toml`
- `codex-AGENTS.md`
- `legacy-model-instructions.md`
- `codex-balanced.config.toml`
- `codex-fast.config.toml`
- `codex-deep.config.toml`
- `manifest.json` with SHA-256 hashes

Authentication, cookies, tokens, and credential stores were not copied.

## Restore Codex guidance and defaults

Close active Codex sessions, then run:

```powershell
$backup = 'C:\Users\Admin\Documents\AI-HQ\backup\20260808-215843'
Copy-Item "$backup\codex-config.toml" "$env:USERPROFILE\.codex\config.toml" -Force
Copy-Item "$backup\codex-AGENTS.md" "$env:USERPROFILE\.codex\AGENTS.md" -Force
Copy-Item "$backup\legacy-model-instructions.md" "$env:USERPROFILE\.codex\gpt-5.6-sol-unrestricted-v41.md" -Force
Copy-Item "$backup\codex-balanced.config.toml" "$env:USERPROFILE\.codex\balanced.config.toml" -Force
Copy-Item "$backup\codex-fast.config.toml" "$env:USERPROFILE\.codex\fast.config.toml" -Force
Copy-Item "$backup\codex-deep.config.toml" "$env:USERPROFILE\.codex\deep.config.toml" -Force
codex --strict-config --version
```

## Restore Cursor file layer

The validated Cursor rollback remains:

`C:\Users\Admin\Documents\Cursor-HQ\CURSOR-ROLLBACK.md`

Its file backup is `C:\Users\Admin\Documents\Cursor-HQ\backup\20260808-195854`. The live User Rule, command activation, Auto-review, deletion protection, outside-workspace protection, PowerShell 7 selection, and billing settings were not changed in this pass.

## PC changes

No Windows services, drivers, registry FPS settings, pagefile settings, firewall, Defender, update policy, BIOS, partitions, or personal files were changed. The only system maintenance actions were read-only inspection, DISM/SFC/CHKDSK verification attempts, and observation of existing processes. No reboot or offline repair was scheduled.

## Storage

No additional personal-file cleanup was performed after the existing bounded PC-overhaul cleanup. Re-generable caches and temp candidates remain available for deliberate manual review.

## Final closure additions

- Daily-audio rollback source: `C:\Users\Admin\Projects\pc-overhaul\backups\micro-pass-postchange-20260808-025112\` contains the pre-closure selector/player/startup scripts. Preserve the current `runtime\login-audio\daily-track.json` state unless intentionally resetting today's playback claim.
- Quiet capture is disposable and has no startup registration: remove `C:\Users\Admin\Projects\pc-overhaul\scripts\spider-hq-final\Capture-Quiet-PC-Baseline.ps1` and its benchmark JSON if the one-shot tool is not wanted.
