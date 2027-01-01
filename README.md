English | [Español](README.es.md)

# git-quality-metrics

Two small git tools:

- `revert-rate` measures how many recent commits undo earlier work. It needs only Python and git.
- `install-gitleaks-hook` installs a hook that stops a commit when `gitleaks` finds a possible secret in it. The hook also needs `gitleaks`.

## Try it with one command

```sh
uv run -q --script https://raw.githubusercontent.com/mateopinto56-go/git-quality-metrics/v0.5.0/bin/revert-rate --days 36500 requests
```

Replace `requests` with the folder of your own clone; `--days 36500` covers about 100 years, so the whole history. With fewer days, such as `--days 30`, it also shows the 30 days before, to compare. The recording measures a clone of [psf/requests](https://github.com/psf/requests). You also need git and [uv](https://docs.astral.sh/uv/).

![Terminal: revert-rate counts 67 reverts in 6741 commits of requests, 1.0 %](docs/demo.gif)

## Install

```sh
git clone https://github.com/mateopinto56-go/git-quality-metrics.git && cd git-quality-metrics
export PATH="$PWD/bin:$PATH"
```

Python 3.8+ and git (2.31 or newer for the hook installer). The hook needs `gitleaks` 8.20.0 or newer (earlier versions do not support `gitleaks git --staged`, the command this hook uses, so the hook blocks the commit and says so; if `gitleaks` reports no version number, as `go install` builds do, the hook also scans the staged lines directly; if `gitleaks` is missing the hook warns and lets the commit pass, unless `GITLEAKS_HOOK_REQUIRED=1`).

## Example

```sh
revert-rate --days 14 ~/code/my-app ~/code/my-library
revert-rate --config examples/repos.example.json --max-rate 15
install-gitleaks-hook ~/code/my-app
install-gitleaks-hook --uninstall ~/code/my-app
```

`~/code/my-app` and `~/code/my-library` are placeholders for your own repositories. Before using `--config`, edit `examples/repos.example.json` (or a copy of it) and replace the `/path/to/...` values with real repository paths; unchanged, it reports them as not git repositories and exits `2`. With `--max-rate 15` it exits `1` if any repository is above 15 %, and `2` if one cannot be read.

Sample output:

```
| Repository | Commits (14 d) | Reverts | Rate | Previous 14 d |
| --- | --- | --- | --- | --- |
| my-app | 42 | 3 | 7.1 % | 2.5 % (1 of 40) |
```

In the last 14 days, 3 of 42 commits undid earlier work; in the 14 days before those, 1 of 40.

## What `revert-rate` counts

- The share of commits that **undo earlier work**: revert, rollback, back out, undo, plus four Spanish forms ("revertir", "revierte", "deshace" and "vuelta atrás").
- It counts per repository over the last N days, across all branches: `--days`, 7 by default; `--days 36500` counts the whole history. It counts what is in your clone, so run `git fetch` first.
- A rising rate is a cheap signal of rushed or low-quality changes. The last column is the same count for the N days before, `previous` in the JSON. Compare a repository with itself, not with another one: the way a team merges and writes its subjects changes the rate. Look at the counts too: with few commits, a single revert moves the rate a lot.
- Read-only; markdown table or JSON; `--max-rate` makes it a CI gate, and looks only at the last N days.
- In GitHub Actions set `fetch-depth: 0` in `actions/checkout`, which fetches a single commit by default. A shallow clone gives a warning, and its previous days are `unknown` (`null` in the JSON). A repository with no commits in the window passes, with a warning.
- A path that is not a readable git repository is listed in the output and exits 2, with or without `--max-rate`.
- A folder inside a repository measures that whole repository and prints a warning.

## What `install-gitleaks-hook` does

- It installs a `pre-commit` hook that runs [`gitleaks git --staged`](https://github.com/gitleaks/gitleaks) and blocks the commit if gitleaks finds a possible secret in the staged changes.
- It keeps an existing pre-commit hook and runs it first if it is executable. It refuses to install over another hook if a `pre-commit.chained` file is already there.
- It is idempotent, honors `core.hooksPath` and can be removed with `--uninstall`.
- If `core.hooksPath` is a folder outside the repository, or an absolute path in your global or system Git configuration, it changes nothing and exits 1: the hook would run in every repository that uses that folder.
- A relative path in that configuration is accepted as long as it stays inside the repository, because each repository then has its own folder.
- Add `--shared` to install it in a shared folder anyway; `--uninstall` then removes it for every repository that uses it.
- On Husky 9 it changes nothing, exits 1 and prints the line to add to `.husky/pre-commit`; that line has no version check, so use gitleaks 8.20.0 or newer.

## Limits

`revert-rate` reads commit **subjects** only; a revert with an unrelated subject is not counted. The word has to be at the start or after a prefix such as `fix(web):`, `ABC-12` or `Automated`, so "Add an undo button" does not count (it does in v0.3.0), and "fix: undo button is too small" does. A name with a hyphen, as in `fix(revert-rate):` or `undo-redo:`, does not count, but the merge of a branch with the word `revert` in its name does.

One undo can count more than once: the revert and the merge of its branch are two commits, and so are a revert and its copy in another branch. A branch that was squashed and deleted takes its commits with it, so the previous days can show fewer commits than there were. Use `--pattern` to adapt what counts.

The hook only scans what is staged and can be bypassed with `git commit --no-verify`; run `gitleaks` in CI as well.

## Tests

```sh
bash tests/run.sh
```

## License

MIT, see [LICENSE](LICENSE).

---

Want it set up for you? → [We install it for you](https://github.com/mateopinto56-go/agent-ops-toolkit/blob/main/docs/lo-instalamos.md?utm_source=github&utm_medium=readme&utm_campaign=git-quality-metrics)
