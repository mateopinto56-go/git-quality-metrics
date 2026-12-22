# Contributing

Thanks for your interest in improving git-quality-metrics. Small, focused changes are the easiest to review and merge.

## Requirements

- Python 3.8 or newer (CI runs 3.8 and 3.12)
- Bash
- Git 2.32 or newer to run the tests: older versions ignore `GIT_CONFIG_GLOBAL`, so the hook tests could write to the folder in your global `core.hooksPath`

## Setup

```bash
git clone https://github.com/mateopinto56-go/git-quality-metrics.git
cd git-quality-metrics
```

## Running the tests

```bash
bash tests/run.sh
```

The same command runs in CI on every pull request. Please make sure it passes before you open one.

## Finding something to work on

Small tasks are labelled [good first issue](https://github.com/mateopinto56-go/git-quality-metrics/labels/good%20first%20issue) when there are any. If none is open, open an issue with your idea first. Leave a comment if you want to take one, so nobody duplicates work.

## Pull requests

1. Create a branch from `main`.
2. Keep each pull request to one change, and add or update a test when behaviour changes.
3. Write a short description of what changed and why, and link the issue (`Closes #12`).
4. Make sure the tests pass locally.

Bug reports are welcome too. Please include the command you ran, what you expected and what happened.
