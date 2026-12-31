# Changelog

What changed in each release, newest first. Versions follow [Semantic Versioning](https://semver.org).

## [v0.5.0](https://github.com/mateopinto56-go/git-quality-metrics/releases/tag/v0.5.0) - 2027-01-01

`revert-rate` printed a rate and nothing to compare it with, and it counted names such as `undo-redo` as an undo.

### What is new

- A last column, `Previous 14 d` with `--days 14`: the same count for the 14 days before, such as `2.5 % (1 of 40)`. In `--json` it is `previous`, with `commits`, `reverts` and `rate`.
- When some of those commits can be missing, in a shallow clone or when Git cannot read all of the history, the column says `unknown` and `previous` is `null`. With a number of days that goes back past 1970, such as 36500, there is nothing before: the table has no such column, and `previous` is `null`.
- The warning about a shallow clone says how to get the older commits.

### What was wrong

- `fix(revert-rate): read dates as Git does` or `undo-redo: keep the order` counted as an undo, because the subject has the word before a hyphen. Now a hyphen and a letter after the word mean that it is a name. On 31 December, v0.4.0 counted 39 of the 140 commits in the main branch of this repository, and none of them undid anything. Now it counts 2, both merges that name a branch with `revert-rate` in it: a merge that names a branch with the word `revert` still counts.

### What you need to do

- Your rate can go down, so look at the number you give to `--max-rate`. It still looks only at the last days, not at the ones before. With your own `--pattern`, the counts do not change.
- The first four columns of the table are the same. If a script reads the last column, or the whole line, use `--json`.

## [v0.4.0](https://github.com/mateopinto56-go/git-quality-metrics/releases/tag/v0.4.0) - 2026-12-30

- `revert-rate` counted every subject that mentions an undo, such as "Move Undo and Redo to the left" or "Add rollback for live preview". Now the word has to be at the start or after a prefix such as `fix(web):`, `ABC-12` or `Automated`. It still finds "(revert #12)" and the merge of any branch with the word `revert` in its name. Your rate can go down, so look at the number you give to `--max-rate`. If you use `--pattern`, nothing changes.

## [v0.3.0](https://github.com/mateopinto56-go/git-quality-metrics/releases/tag/v0.3.0) - 2026-12-23

Fixes `revert-rate --max-rate` passing without having checked the history, both tools when `GIT_DIR` is set, as in a hook of a linked worktree, an installer that could say "installed" without installing the hook, and a rare way to lose your previous hook. All of these problems are present in v0.2.1. If you call these tools from a hook or in CI, update.

### What was wrong

- With a large `--days`, `revert-rate` could count 0 commits, so `--max-rate` passed without checking anything. It happened when the window went back past 1970: `--days 36500`, for example.
- `--max-rate nan` never failed.
- A commit with an old date, from a rebase or an import for example, could hide the recent commits behind it, and `--max-rate` passed without them.
- An empty path, such as a variable without a value, measured the current folder and exited with 0. An empty `--config` was ignored without a word, so `--max-rate` passed without its repositories. An empty `REPO` made `install-gitleaks-hook` install in the current folder.
- Without `git` in `PATH`, `revert-rate` exited with 1, which means that a repository is above the limit.
- With `GIT_DIR` set, as it is in a hook of a linked worktree, `revert-rate` showed the numbers of that repository under every name, and `install-gitleaks-hook REPO` wrote its hook there instead of in `REPO`.
- With `CDPATH` exported and a relative path, `install-gitleaks-hook app` could say "installed" and exit 0 with no hook in place, so commits were not scanned. If `CDPATH` led to another repository, it refused to install.
- With gitleaks older than 8.19, the hook blocked every commit and said that a possible secret was staged. Those versions do not have the `gitleaks git` command that the hook uses. The gitleaks package of Debian 13 (8.16.0) is one of them.
- Given three repositories with the same folder and parent name, the last one by its relative path, `revert-rate` could lose one of them, and `--max-rate` passed without it.
- If the installer was interrupted in its very last step, it deleted `pre-commit.chained`, your previous hook, and said that nothing had changed.
- In a shallow clone, which is what GitHub Actions makes by default, `revert-rate --max-rate` could pass after seeing a single commit, without saying so.

### What changes

- A number of days that goes back past 1970 counts the whole history.
- `--max-rate` must be 0 or more: `nan` and negative numbers are usage errors (exit 2).
- The paths you give always win over `GIT_DIR`. A folder that is not a repository is now listed as `not a git repository` (exit 2) instead of getting the numbers of that other one. To measure a repository that is kept apart from its files, give the path of its Git folder.
- `revert-rate` compares the date of every commit, so on a very large repository it takes longer. If a commit is missing behind one with an old date, it counts the commits that Git could list before it stopped, and warns: recent commits can still be left out, and then `--max-rate` can exit with 0. If the window goes back past 1970, as with `--days 36500`, a missing commit makes it exit with 2.
- An empty path is listed as `not a git repository`, and running without `git` is an error. Both exit with 2. So do an empty `--config` and an empty `REPO` in the installer.
- The installer ignores `CDPATH`.
- With gitleaks older than 8.20.0 the hook still blocks the commit, and now says why: that version does not support `gitleaks git --staged`. It also recognizes a gitleaks older than 8.19 that does not report its version number, as the Debian 13 package does.
- When the folder and parent names are already taken, `revert-rate` still shows the path as you wrote it. If that is already the name of another repository, it gets a `./` in front.
- An interrupted installation keeps your previous hook.
- When Git cannot read a repository, its reason goes to stderr.
- `revert-rate` warns about a shallow clone, about a path that is a folder inside a repository, and, with `--max-rate`, about a repository with no commits in the window. These warnings do not change the numbers or the exit codes. The last one does not appear if another repository cannot be read, because the exit code is already 2.

### What you need to do

- If you use `--days` with a number that goes back past 1970, run it again: the gate may now fail, and it should have failed before.
- If a script passes `--config "$CFG"` and the variable can be empty, leave the option out in that case: it is an error now.
- If you export `CDPATH`, check that `.git/hooks/pre-commit` exists in your repositories, and run the installer again where it does not.
- The new warnings go to stderr. If a script reads the output of `--json` together with stderr (`2>&1`), separate them.
- To get the new message for an old gitleaks, run the installer again: hooks that are already installed do not change by themselves.
- In GitHub Actions, set `fetch-depth: 0` in `actions/checkout`.
- If you ran the installer with `GIT_DIR` set, for example from a hook of a linked worktree, look in the hooks folder of both repositories.

## [v0.2.1](https://github.com/mateopinto56-go/git-quality-metrics/releases/tag/v0.2.1) - 2026-12-22

### Security fix: the pre-commit hook did not scan staged changes with gitleaks 8.19.1 to 8.19.3

**What happened.** Those gitleaks releases accept `--staged` but ignore it and scan the existing history instead. The hook printed "no leaks found" and let the commit through, even with a secret staged.

**Affected.** Every version of `install-gitleaks-hook` since the first one (2026-12-04), including v0.1.0 and v0.2.0, when used with gitleaks 8.19.1, 8.19.2 or 8.19.3. With 8.20.0 or newer the hook worked. With 8.18.x and 8.19.0 it blocked every commit.

### What to do.
1. Run `gitleaks version`. Update to 8.20.0 or newer.
2. **Run `install-gitleaks-hook` again in every repository.** Hooks already installed do not update themselves.
3. If you ever committed with one of the affected versions, run `gitleaks git` (8.20.0 or newer) over the whole history of each repository.
4. If it finds a real key that was pushed, **rotate it first**. Removing it from the history does not undo the leak.

**What changed.** The hook now blocks the commit with gitleaks 8.19.x and asks you to update. If gitleaks does not report a version number (for example, a `go install` build), the hook also scans the staged lines directly.

**Husky 9.** If you pasted the `gitleaks git --staged` line into `.husky/pre-commit` yourself, it has no version check: use gitleaks 8.20.0 or newer.

**Also fixed: installing into a shared hooks folder.** If `core.hooksPath` pointed to a folder used by several repositories, such as a global one, `install-gitleaks-hook` replaced the `pre-commit` hook of all of them, without a warning. The previous hook was kept as `pre-commit.chained` and still ran first if it was executable, but a hook that looks for its script by its own file name stopped working. Affects every earlier version.

- Run `git config --show-origin core.hooksPath` in a repository where you installed it. If it shows a folder outside that repository, or an absolute path that comes from your global or system configuration, the hook is running in every repository that uses that folder.
- To undo it, run `install-gitleaks-hook --uninstall` there: it restores the previous hook.
- To keep it, or to repeat step 2 above in that folder, use `install-gitleaks-hook --shared`. Without `--shared` the installer now changes nothing and exits 1.

**Also fixed: an install that failed halfway.** If writing the hook failed, for example on a full disk, neither the new hook nor the previous one ran. The previous hook now stays in place until the new one is complete. If an earlier install ended with an error, check that `pre-commit` is complete and executable, and look for a `pre-commit.chained` next to it.

## [v0.2.0](https://github.com/mateopinto56-go/git-quality-metrics/releases/tag/v0.2.0) - 2026-12-20

First release published to GitHub Packages.

## [v0.1.0](https://github.com/mateopinto56-go/git-quality-metrics/releases/tag/v0.1.0) - 2026-12-11

### What's Changed
- Enable Dependabot for GitHub Actions ([#1](https://github.com/mateopinto56-go/git-quality-metrics/pull/1))
- Add CONTRIBUTING guide ([#4](https://github.com/mateopinto56-go/git-quality-metrics/pull/4))
- fix(revert-rate): do not crash on commit subjects that are not valid UTF-8 ([#11](https://github.com/mateopinto56-go/git-quality-metrics/pull/11))
- chore(deps): bump actions/setup-python from 5 to 7 by dependabot[bot] ([#3](https://github.com/mateopinto56-go/git-quality-metrics/pull/3))
- chore(deps): bump actions/checkout from 4 to 7 by dependabot[bot] ([#2](https://github.com/mateopinto56-go/git-quality-metrics/pull/2))
- docs: add FUNDING.yml and an install-for-you link ([#14](https://github.com/mateopinto56-go/git-quality-metrics/pull/14))
