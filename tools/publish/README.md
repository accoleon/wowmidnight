# publish

Scans the commits GitHub does not have for secrets, then pushes them. No Claude usage: run it in a terminal.

```
tools/publish/publish check          scan only; exit 1 on a finding
tools/publish/publish check --all    scan the published history too
tools/publish/publish push           scan, then push exactly the scanned commits
```

| branch | repository | push |
|---|---|---|
| `main` | this one, `origin` | fast-forward only |
| `bots` | `trinitycore/`, to `accoleon/TrinityCore` | after a rebase it replaces the published branch, with a lease, once you confirm |

`--only main` or `--only bots` limits either command. Without a terminal, `push` replaces `bots` only with
`--replace-bots`. Before asking, it lists the published commits whose title no local commit has.

Two scans run on each branch:

- **gitleaks** (`sudo pacman -S gitleaks`) with its default rules. Known false positives are in `gitleaks.toml`.
- **The exact values of this machine's credentials**, in text, binaries, merges and commit messages:
  `~/.config/*.env`, `~/.config/*/api-key`, Claude, gcloud, docker, npm, pulumi and `gh` logins, SSH private
  keys, and environment variables named like credentials. A finding names the credential, never its value.
  Values shorter than 8 characters are listed as not searched.

Text inside images is not read. Exit codes: 0 clean or pushed, 1 a finding, 2 a failure.
