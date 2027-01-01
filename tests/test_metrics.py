import json, os, shutil, subprocess, sys, tempfile, time, unittest, unittest.mock
from pathlib import Path

BIN = Path(__file__).resolve().parent.parent / "bin"
for k in [k for k in os.environ if k.startswith("GIT_")]:
    del os.environ[k]  # inside a git hook, the git commands of the tests would write to the repository of the hook
# keep the machine config out: a global core.hooksPath would send the hook tests into the real global hooks
os.environ.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
GIT_ENV = {"GIT_AUTHOR_NAME": "T", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "T", "GIT_COMMITTER_EMAIL": "t@example.com"}


def git(repo, *args, env=None, check=True):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=check, env={**os.environ, **GIT_ENV, **(env or {})})


def make_repo(subjects):
    d = Path(tempfile.mkdtemp())
    git(d, "init", "-q", "-b", "main")
    for i, s in enumerate(subjects):
        (d / ("f%d.txt" % i)).write_text(str(i))
        git(d, "add", "-A"); git(d, "commit", "-q", "-m", s)
    return d


def raw_commits(*commits):
    """A repository with one line of commits (subject, date as it is stored, optional parent), written as objects: git commit fixes the dates."""
    d = make_repo([]); last = None
    def write(kind, text): return subprocess.run(["git", "-C", str(d), "hash-object", "-t", kind, "-w", "--stdin", "--literally"], input=text, capture_output=True, text=True, check=True).stdout.strip()
    tree = write("tree", "")
    for subject, date, *parent in commits:
        last = parent[0] if parent else last
        last = write("commit", "tree %s\n%sauthor T <t@example.com> %s\ncommitter T <t@example.com> %s\n\n%s\n" % (tree, "parent %s\n" % last if last else "", date, date, subject))
    git(d, "update-ref", "refs/heads/main", last)
    return d


def revert_rate(*args):
    return subprocess.run([sys.executable, str(BIN / "revert-rate"), *map(str, args)], capture_output=True, text=True)


class RevertRate(unittest.TestCase):
    def test_counts_reverts(self):
        d = make_repo(["add feature", 'Revert "add feature"', "fix bug", "rollback release", "docs"])
        rows = json.loads(revert_rate("--json", d).stdout)
        self.assertEqual((rows[0]["commits"], rows[0]["reverts"]), (5, 2))
        self.assertAlmostEqual(rows[0]["rate"], 40.0)

    def test_spanish_words_and_word_boundaries(self):
        d = make_repo(["revertir cambio", "vuelta atrás del módulo", "preverted is not a word", "normal"])
        self.assertEqual(json.loads(revert_rate("--json", d).stdout)[0]["reverts"], 2)

    @unittest.skipUnless(os.name == "posix", "no sh")
    def test_show_signature_config_does_not_add_commits(self):
        d = make_repo([])
        gpg = d / ".git" / "fake-gpg"  # no real keys: fakes both signing and verifying
        gpg.write_text("#!/bin/sh\ncase \"$*\" in\n*--verify*) echo 'gpg: Signature made today' >&2; echo 'gpg: Good signature' >&2\n"
                       "  echo '[GNUPG:] GOODSIG 0 T' ;;\n*) cat >/dev/null; printf -- '-----BEGIN PGP SIGNATURE-----\\nx\\n-----END PGP SIGNATURE-----\\n'\n"
                       "  echo >&2; echo '[GNUPG:] SIG_CREATED ' >&2 ;;\nesac\n")  # Git 2.32 wants a line before it
        gpg.chmod(0o755)
        for k, v in (("gpg.format", "openpgp"), ("gpg.program", str(gpg)), ("user.signingkey", "fake"), ("log.showSignature", "true")):
            git(d, "config", k, v)
        git(d, "commit", "-q", "-S", "--allow-empty", "-m", "Revert x")
        rows = json.loads(revert_rate("--json", d).stdout)
        self.assertEqual((rows[0]["commits"], rows[0]["reverts"]), (1, 1))

    def test_log_output_encoding_config_does_not_hide_reverts(self):
        d = make_repo(["vuelta atrás del módulo"])
        git(d, "config", "i18n.logOutputEncoding", "ISO-8859-1")
        self.assertEqual(json.loads(revert_rate("--json", d).stdout)[0]["reverts"], 1)

    def test_line_separator_in_subject_is_one_commit(self):
        d = make_repo(["Revert x\u2028second part", "a\x0cb", "c\rd"])
        rows = json.loads(revert_rate("--json", d).stdout)
        self.assertEqual((rows[0]["commits"], rows[0]["reverts"]), (3, 1))

    def test_a_commit_that_only_mentions_an_undo_is_not_one(self):
        undone = ['Revert "a"', "revert: a", "fix(web): revert a", "[meta] Reverted a", 'Fixed #12 -- Reverted "Fixed #11"', "\U0001f519 Rollback a", "ABC-12: roll back a", "Backed out 69b110d53",
                  'Partial revert "a"', "chore: restore a (revert #12)", "Merge pull request #12 from x/revert-11-a", "Merge branch 'revert-11'", "Merge branch 'revert_11'", "Merged in revert-pr-3 (pull request #4)", "Vuelta atr\u00e1s de a", "a: deshace b",
                  "ABC-123 Revert a", "Bug 12 - Back out a", "#12 Revert a", "(web) revert a", "web - revert a", "web \u2014 revert a", "Automated rollback of a", "Temporarily revert a", 'fixup! Revert "a"',
                  "revert-12: a", "Revert - a", "b (revert-12)"]
        kept = ["Move Undo and Redo to the left", "Add a rollback command", "fix: keep native undo in inputs", "Fix preferences reverting on start", "Merge pull request #12 from x/undo-redo-toolbar",
                "Add Txn::Rollback", "test reverts of accounts", "docs: when to revert",
                "revert-rate: keep the names", "fix(revert-rate): keep the names", "undo-redo: keep the order", "web: rollback-service starts again"]  # the name of a part
        row = json.loads(revert_rate("--json", make_repo(undone)).stdout)[0]
        self.assertEqual(row["reverts"], len(undone))
        row = json.loads(revert_rate("--json", make_repo(kept)).stdout)[0]
        self.assertEqual((row["reverts"], row["commits"]), (0, len(kept)))

    def test_custom_pattern(self):
        d = make_repo(["oops", "fine"])
        self.assertEqual(json.loads(revert_rate("--json", "--pattern", "oops", d).stdout)[0]["reverts"], 1)

    def test_invalid_pattern_is_a_usage_error(self):
        r = revert_rate("--pattern", "(", make_repo(["a"]))
        self.assertEqual(r.returncode, 2)
        self.assertIn("invalid --pattern", r.stderr); self.assertNotIn("Traceback", r.stderr)

    def test_a_third_repository_with_the_same_name_is_not_lost(self):
        top = Path(tempfile.mkdtemp()).resolve()
        for path, subject in (("n1/app", "a"), ("n2/x/app", "Revert x"), ("n3/x/app", "a")):
            d = top / path; d.mkdir(parents=True); git(d, "init", "-q", "-b", "main"); git(d, "commit", "-q", "--allow-empty", "-m", subject)
        r = subprocess.run([sys.executable, str(BIN / "revert-rate"), "--json", "--max-rate", "10", str(top / "n1/app"), str(top / "n2/x/app"), "x/app"],
                           capture_output=True, text=True, cwd=top / "n3")
        self.assertEqual([x["name"] for x in json.loads(r.stdout)], ["app", os.path.join("x", "app"), "./x/app"])
        self.assertEqual(r.returncode, 1)  # the second one is above the limit

    def test_the_table_does_not_show_a_path_that_was_not_given(self):
        top = Path(tempfile.mkdtemp()).resolve()
        for path in ("n1/x/app", "n2/x/app", "n3/x/app", "n4/x/app"):
            d = top / path; d.mkdir(parents=True); git(d, "init", "-q", "-b", "main"); git(d, "commit", "-q", "--allow-empty", "-m", path)
        def names(cwd, *args):
            table, as_json = (subprocess.run([sys.executable, str(BIN / "revert-rate"), *flag, *args], capture_output=True, text=True, cwd=cwd).stdout for flag in ((), ("--json",)))
            return table, as_json, [x["name"] for x in json.loads(as_json)]
        table, as_json, found = names(top, "n1/x/app", "n2/x/app", "n3/x/app", "n4/x/app")
        self.assertEqual(found, ["app", "x/app", "n3/x/app", "n4/x/app"]); self.assertNotIn(str(top), table + as_json)
        table, as_json, found = names(top / "n3", "../n1/x/app", "../n2/x/app", "x/app", "./x/app", "../n4/x/app")
        self.assertEqual(found, ["app", "x/app", "./x/app", "../n4/x/app"]); self.assertNotIn(str(top), table + as_json)  # x/app and ./x/app are one repository
        _, _, found = names(top, *(str(top / n / "x/app") for n in ("n1", "n2", "n3")))
        self.assertEqual(found, ["app", "x/app", str(top / "n3/x/app")])  # given in full, shown in full

    def test_max_rate_exit_code(self):
        d = make_repo(["Revert x", "a"])
        self.assertEqual(revert_rate("--max-rate", "10", d).returncode, 1)
        self.assertEqual(revert_rate("--max-rate", "90", d).returncode, 0)

    def test_the_limits_themselves_are_allowed(self):
        """Exactly at --max-rate is not above it, and one day is the shortest window there is."""
        d = make_repo(["add", "Revert add"])  # 50 %
        for limit, code in (("50", 0), ("49.9", 1)):
            r = revert_rate("--days", "1", "--max-rate", limit, d)
            self.assertEqual((r.returncode, r.stderr), (code, ""), limit)

    def test_table_output_and_empty_repo(self):
        d = make_repo(["a"])
        out = revert_rate(d, make_repo([])).stdout
        self.assertIn("| Repository |", out); self.assertIn("0.0 %", out); self.assertIn(" | 0 | 0 | - |", out)

    def test_compares_with_the_same_number_of_days_before(self):
        now = int(time.time())
        def days_ago(*commits): return raw_commits(*((s, "%d +0000" % (now - d * 86400)) for s, d in commits))
        worse = days_ago(("Revert z", 15), ("a", 13), ("b", 12), ("Revert b", 11), ("c", 8), ("d", 2), ("Revert d", 1))
        better = days_ago(("a", 13), ("Revert a", 8), ("b", 1)); new = days_ago(("a", 3))
        r = revert_rate("--json", "--max-rate", "49", worse, better, new)
        self.assertEqual([(x["rate"], x["previous"]) for x in json.loads(r.stdout)],
                         [(50, {"commits": 4, "reverts": 1, "rate": 25}), (0, {"commits": 2, "reverts": 1, "rate": 50}), (0, {"commits": 0, "reverts": 0, "rate": None})])
        self.assertEqual((r.returncode, revert_rate("--max-rate", "49", better).returncode), (1, 0))  # the limit looks only at the last days
        lines = revert_rate(worse, better, new, tempfile.mkdtemp()).stdout.splitlines()
        self.assertTrue(lines[0].endswith("| Rate | Previous 7 d |"), lines[0]); self.assertEqual({x.count("|") for x in lines}, {6})
        self.assertEqual([x.split("|", 4)[4].strip() for x in lines[2:]], ["50.0 % | 25.0 % (1 of 4) |", "0.0 % | 50.0 % (1 of 2) |", "0.0 % | no commits |", "- | - |"])

    def test_the_previous_days_are_unknown_when_commits_can_be_missing(self):
        now = int(time.time())
        d = raw_commits(("a", "%d +0000" % (now - 12 * 86400)), ("Revert a", "%d +0000" % (now - 10 * 86400)), ("b", "%d +0000" % (now - 100)))
        clone = Path(tempfile.mkdtemp()) / "clone"; git(d, "clone", "-q", "--depth", "2", d.as_uri(), str(clone))
        gap = raw_commits(("a", "%d +0000" % (now - 10 * 86400), "1" * 40), ("b", "1580000000 +0000"), ("c", "%d +0000" % (now - 100)))
        for repo, why in ((clone, "git fetch --unshallow"), (gap, "previous 7 days are unknown")):
            r = revert_rate("--json", repo)
            self.assertEqual([(x["commits"], x["previous"]) for x in json.loads(r.stdout)], [(1, None)], r.stderr); self.assertIn(why, r.stderr)
            self.assertIn("| 0.0 % | unknown |", revert_rate(repo).stdout)

    def test_the_whole_history_has_nothing_before(self):
        d = make_repo(["Revert a", "b"])
        self.assertIsNone(json.loads(revert_rate("--json", "--days", "36500", d).stdout)[0]["previous"])
        self.assertEqual(revert_rate("--days", "36500", d).stdout.splitlines(), ["| Repository | Commits (36500 d) | Reverts | Rate |", "| --- | --- | --- | --- |", "| %s | 2 | 1 | 50.0 %% |" % d.name])

    def test_not_a_repo_and_config_file(self):
        d = make_repo(["Revert x"])
        cfg = Path(tempfile.mkdtemp()) / "repos.json"
        cfg.write_text(json.dumps({"alpha": str(d), "beta": "/nonexistent-path"}))
        r = revert_rate("--config", cfg)
        self.assertIn("alpha", r.stdout); self.assertIn("not a git repository", r.stdout)
        self.assertEqual(r.returncode, 2)

    def test_folder_inside_a_repository_gives_a_warning(self):
        d = make_repo(["a"]); (d / "sub").mkdir()
        r = revert_rate("--json", d, d / "sub")
        self.assertEqual(r.returncode, 0); self.assertEqual([x["commits"] for x in json.loads(r.stdout)], [1, 1])
        self.assertEqual(r.stderr.count("whole repository"), 1, r.stderr); self.assertIn("sub is a folder inside", r.stderr)

    def test_a_git_dir_in_the_environment_is_ignored(self):
        other, d = make_repo(["a", "b", "c"]), make_repo(["Revert x"])
        with unittest.mock.patch.dict(os.environ, GIT_DIR=str(other / ".git")):  # Git sets it for its hooks
            rows = json.loads(revert_rate("--json", d).stdout)
        self.assertEqual((rows[0]["commits"], rows[0]["reverts"]), (1, 1))

    def test_shallow_clone_gives_a_warning(self):
        d = make_repo(["Revert x", "a"]); clone = Path(tempfile.mkdtemp()) / "clone"
        git(d, "clone", "-q", "--depth", "1", d.as_uri(), str(clone))
        r = revert_rate("--json", "--max-rate", "10", clone)
        self.assertEqual(json.loads(r.stdout)[0]["commits"], 1); self.assertIn("shallow clone", r.stderr)
        self.assertNotIn("shallow clone", revert_rate("--json", d).stderr)

    def test_unreadable_repo_fails_max_rate_gate(self):
        d = make_repo(["a"])
        self.assertEqual(revert_rate("--max-rate", "0", d, tempfile.mkdtemp()).returncode, 2)

    def test_bad_config_is_a_usage_error(self):
        tmp = Path(tempfile.mkdtemp())
        (tmp / "bad.json").write_text("{bad")
        (tmp / "list.json").write_text("[1, 2]")
        for cfg in (tmp / "missing.json", tmp / "bad.json", tmp / "list.json"):
            r = revert_rate("--config", cfg)
            self.assertEqual(r.returncode, 2, cfg)
            self.assertNotIn("Traceback", r.stderr)

    def test_days_window_excludes_old_commits(self):
        d = make_repo([])
        git(d, "commit", "-q", "--allow-empty", "-m", "Revert old", env={"GIT_AUTHOR_DATE": "2001-01-01T00:00:00", "GIT_COMMITTER_DATE": "2001-01-01T00:00:00"})
        self.assertEqual(json.loads(revert_rate("--json", "--days", "7", d).stdout)[0]["commits"], 0)

    def test_empty_subject_commit_is_counted(self):
        d = make_repo([])
        git(d, "commit", "-q", "--allow-empty", "--allow-empty-message", "-m", ""); git(d, "commit", "-q", "--allow-empty", "-m", "Revert x")
        rows = json.loads(revert_rate("--json", d).stdout)
        self.assertEqual(rows[0]["commits"], 2)
        self.assertEqual(rows[0]["reverts"], 1)
        self.assertAlmostEqual(rows[0]["rate"], 50.0)

    def test_non_utf8_subject_does_not_crash(self):
        # fake `git` that prints a date and a Latin-1 subject, so no real repository is needed
        stub_dir = Path(tempfile.mkdtemp())
        stub = stub_dir / "git"
        stub.write_text('#!/bin/sh\nnow=$(date +%s); printf "$now commit 1\\n caf\\351: revert x\\n$now commit 2\\n ok\\n"\n'); stub.chmod(0o755)
        r = subprocess.run([sys.executable, str(BIN / "revert-rate"), "--json", "x"], capture_output=True, text=True,
                           env={**os.environ, "PATH": str(stub_dir) + os.pathsep + os.environ["PATH"]})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        row = json.loads(r.stdout)[0]
        self.assertEqual((row["commits"], row["reverts"]), (2, 1))

    def test_usage_error(self):
        self.assertEqual(revert_rate().returncode, 2)

    def test_stash_and_notes_are_not_counted(self):
        d = make_repo(['Revert "x"'])
        (d / "f0.txt").write_text("changed")
        git(d, "stash", "-q")
        git(d, "notes", "add", "-m", "a note")
        rows = json.loads(revert_rate("--json", d).stdout)
        self.assertEqual((rows[0]["commits"], rows[0]["reverts"]), (1, 1))

    def test_every_form_of_roll_back_and_back_out(self):
        d = make_repo(["Rolls back the release", "Rolling back", "Backs out change", "Backing out", "backlog outline"])
        self.assertEqual(json.loads(revert_rate("--json", d).stdout)[0]["reverts"], 4)

    def test_a_window_longer_than_the_unix_epoch_counts_all_the_history(self):
        d = make_repo(["a"])
        old = {"GIT_AUTHOR_DATE": "2001-01-01T00:00:00", "GIT_COMMITTER_DATE": "2001-01-01T00:00:00"}
        git(d, "commit", "-q", "--amend", "-m", "a", env=old); git(d, "commit", "-q", "--allow-empty", "-m", "Revert a")
        epoch = int(time.time() // 86400)  # days since 1970: Git reads an earlier date as a recent one
        for days in (epoch - 30, epoch - 1, epoch, epoch + 1, epoch + 11, 30000, 36500, 99999, 10**12, 10**30):
            with self.subTest(days=days):
                r = revert_rate("--json", "--days", days, "--max-rate", "10", d)
                self.assertEqual((r.returncode, json.loads(r.stdout)[0]["commits"]), (1, 2), r.stderr)

    def test_max_rate_that_can_never_work_is_a_usage_error(self):
        d = make_repo(["Revert x", "a"])
        for bad in ("nan", "-nan", "-1", "-inf"):
            with self.subTest(max_rate=bad):
                r = revert_rate("--max-rate=" + bad, d)
                self.assertEqual(r.returncode, 2); self.assertIn("--max-rate must be 0 or more", r.stderr)
        self.assertEqual(revert_rate("--max-rate", "0", d).returncode, 1)
        self.assertEqual(revert_rate("--max-rate", "inf", d).returncode, 0)  # no limit

    def test_max_rate_with_no_commits_passes_with_a_warning(self):
        d = make_repo([])
        r = revert_rate("--json", "--max-rate", "10", d)
        self.assertEqual((r.returncode, json.loads(r.stdout)[0]["commits"]), (0, 0))
        self.assertIn("has no commits in the last 7 days", r.stderr)
        self.assertNotIn("no commits", revert_rate("--json", d).stderr)

    def test_an_old_date_does_not_hide_the_commits_behind_it(self):
        d = make_repo(["Revert a"])
        for i in range(12): git(d, "commit", "-q", "--allow-empty", "-m", "b", env=dict.fromkeys(("GIT_AUTHOR_DATE", "GIT_COMMITTER_DATE"), "2020-01-%02dT00:00:00Z" % (12 - i)))
        r = revert_rate("--json", "--max-rate", "10", d)
        self.assertEqual([(x["commits"], x["reverts"]) for x in json.loads(r.stdout)], [(1, 1)]); self.assertEqual(r.returncode, 1, r.stderr)

    def test_without_git_is_an_error_and_not_a_high_rate(self):
        d = make_repo(["a"])
        with unittest.mock.patch.dict(os.environ, PATH=tempfile.mkdtemp()):
            r = revert_rate("--max-rate", "50", d)
        self.assertEqual(r.returncode, 2, r.stderr); self.assertIn("cannot run git", r.stderr); self.assertNotIn("Traceback", r.stderr)

    def test_an_empty_path_is_not_the_current_folder(self):
        d = make_repo(["a"]); config = d / "repos.json"; config.write_text(json.dumps({"app": "", "null": "a\0b", "good": str(d)}))
        for args, names in ((("", str(d)), ['""', d.name]), (("--config", str(config)), ["app", "null", "good"])):
            r = subprocess.run([sys.executable, str(BIN / "revert-rate"), "--json", *args], capture_output=True, text=True, cwd=d)
            self.assertEqual(r.returncode, 2, r.stderr); rows = json.loads(r.stdout)
            self.assertEqual([x["name"] for x in rows], names); self.assertEqual([x.get("commits") for x in rows], [None] * (len(rows) - 1) + [1])

    def test_says_why_git_could_not_read_a_repository(self):
        d = make_repo(["a"])
        git(d, "config", "core.repositoryFormatVersion", "99")  # every version of Git refuses it; the check of the owner needs a newer one than the tests ask for
        r = revert_rate(d)
        self.assertEqual(r.returncode, 2); self.assertRegex(r.stderr, "warning: %s: .*99" % d.name)
        r = revert_rate(raw_commits(("a", "%d +0000" % time.time(), "1" * 40)))  # Git writes an "error:" line first
        self.assertEqual(r.returncode, 2); self.assertRegex(r.stderr, "warning: .*: fatal: ")

    def test_a_missing_old_commit_does_not_stop_the_count(self):
        now = int(time.time())
        d = raw_commits(("old", "1500000000 +0000", "1" * 40), *(("Revert %d" % i, "%d +0000" % (1580000000 + i * 86400)) for i in range(20)),
                        ("Revert 20", "%d +0000" % (now - 100)), ("Revert 21", "%d +0000" % (now - 50)))  # the parent of the first one does not exist
        r = revert_rate("--json", d)
        self.assertEqual(json.loads(r.stdout)[0].get("commits"), 2, r.stderr); self.assertEqual(r.returncode, 0); self.assertIn("cannot read all of its history", r.stderr)
        self.assertEqual(revert_rate("--days", "36500", d).returncode, 2)  # the whole history cannot be counted

    def test_a_date_without_a_time_zone_is_read(self):
        now = int(time.time())  # old imports left commits like this; %ct is empty for them, but --since knows their date
        d = raw_commits(("Revert old", 1500000000), ("a", "%d +0000" % (now - 200)), ("Revert a", now - 100))
        r = revert_rate("--json", "--max-rate", "10", d)
        self.assertEqual([(x["commits"], x["reverts"]) for x in json.loads(r.stdout)], [(2, 1)]); self.assertEqual(r.returncode, 1, r.stderr)

    def test_a_missing_old_commit_does_not_discard_what_git_could_read(self):
        now = int(time.time())
        d = raw_commits(("old", "1500000000 +0000", "1" * 40), ("Revert a", "%d +0000" % (now - 100)), ("b", "1580000000 +0000"))  # b hides the revert from --since
        r = revert_rate("--json", "--max-rate", "10", d)
        self.assertEqual([(x.get("commits"), x.get("reverts")) for x in json.loads(r.stdout)], [(1, 1)]); self.assertEqual(r.returncode, 1, r.stderr); self.assertIn("cannot read all of its history", r.stderr)
        d = raw_commits(("Revert a", "%d +0000" % (now - 100), "1" * 40), ("b", "%d +0000" % (now - 50)))  # the gap is inside the window
        self.assertEqual(revert_rate("--json", d).returncode, 2)

    def test_an_empty_config_is_a_usage_error(self):
        r = revert_rate("--max-rate", "10", "--config", "", make_repo(["a"]))  # --config "$CFG" with CFG unset: its repositories would be skipped without a word
        self.assertEqual(r.returncode, 2, r.stdout); self.assertIn("--config is empty", r.stderr)

    @unittest.skipUnless(os.name == "posix", "no sh")
    def test_a_warning_does_not_go_into_the_table_when_stderr_is_closed(self):
        d = make_repo(["a"]); (d / "sub").mkdir()
        r = subprocess.run(["sh", "-c", 'exec "$@" 2>&-', "sh", sys.executable, str(BIN / "revert-rate"), "--json", str(d / "sub")], capture_output=True, text=True)
        self.assertEqual((r.returncode, json.loads(r.stdout)[0]["commits"]), (0, 1))
        r = subprocess.run(["sh", "-c", 'exec "$@" 2>&-', "sh", sys.executable, str(BIN / "revert-rate"), "--json", os.fsdecode(b"caf\xe9")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2, r.stdout); self.assertIn("error", json.loads(r.stdout)[0])

    @unittest.skipUnless(os.name == "posix", "no pipes")
    def test_a_message_that_nobody_reads_does_not_change_the_result(self):
        d = make_repo(["a"]); (d / "sub").mkdir()
        for unbuffered in ("", "1"):  # without a buffer the write fails at once; with one, it can fail when Python ends
            for args, code in ((["--json", d / "sub"], 0), (["--json", d / "none"], 2), (["--days", "0", d], 2)):
                with self.subTest(unbuffered=unbuffered, args=args[:1], code=code):
                    r, w = os.pipe(); os.close(r)
                    p = subprocess.run([sys.executable, str(BIN / "revert-rate"), *map(str, args)], stdout=subprocess.PIPE, stderr=w, env={**os.environ, "PYTHONUNBUFFERED": unbuffered})
                    os.close(w)
                    self.assertEqual((p.returncode, len(json.loads(p.stdout or "[]"))), (code, args[0] == "--json"))

    def test_json_accepts_a_name_that_cannot_be_written_as_text(self):
        d = make_repo(["a"]); cfg = d / "repos.json"; cfg.write_text('{"\\ud800": "%s"}' % d)
        r = revert_rate("--json", "--config", cfg)
        self.assertEqual(r.returncode, 0, r.stderr); self.assertEqual([(x["name"], x["commits"]) for x in json.loads(r.stdout)], [("\ud800", 1)])

    def test_a_commit_that_git_could_not_read_is_not_counted(self):
        d = raw_commits(("old", "1500000000 +0000"), ("Revert a", "%d +0000" % (time.time() - 100)), ("b", "1580000000 +0000"))
        git(d, "commit-graph", "write", "--reachable")  # with it, Git prints the date of the missing commit and stops before its subject
        missing = git(d, "rev-parse", "main~1").stdout.strip(); (d / ".git/objects" / missing[:2] / missing[2:]).unlink()
        r = revert_rate("--json", d)
        self.assertEqual([x.get("commits") for x in json.loads(r.stdout)], [0], r.stderr); self.assertIn("cannot read all of its history", r.stderr)

    def test_days_below_one_is_a_usage_error(self):
        d = make_repo(["Revert x"])
        for days in ("0", "-1"):
            r = revert_rate("--days", days, "--max-rate", "0", d)
            self.assertEqual(r.returncode, 2, days)
            self.assertIn("--days", r.stderr)


class Hook(unittest.TestCase):
    def test_an_empty_repo_is_not_the_current_folder(self):
        r = subprocess.run(["bash", str(BIN / "install-gitleaks-hook"), ""], capture_output=True, text=True, cwd=self.repo)
        self.assertEqual(r.returncode, 2, r.stdout); self.assertIn("REPO is empty", r.stderr); self.assertFalse((self.repo / ".git/hooks/pre-commit").exists())

    def setUp(self):
        self.repo = make_repo(["init"])
        self.stub_dir = Path(tempfile.mkdtemp())
        stub = self.stub_dir / "fake-gitleaks"
        stub.write_text('#!/bin/sh\n[ "$1" = version ] && { echo "${FAKE_GITLEAKS_VERSION-8.30.1}"; exit 0; }\n[ "$1" = stdin ] && [ -n "$FAKE_NO_STDIN" ] && { echo "Error: unknown command" >&2; exit 1; }\n[ "$1" = stdin ] && { ! grep -q FAKE_SECRET; exit; }\necho "$@" > "%s/args"\nexit "${FAKE_GITLEAKS_RC:-0}"\n' % self.stub_dir)
        stub.chmod(0o755)
        self.stub = str(stub)

    def install(self, *args):
        return subprocess.run(["bash", str(BIN / "install-gitleaks-hook"), *args, str(self.repo)], capture_output=True, text=True)

    def commit(self, rc="0", **extra):
        (self.repo / "new.txt").write_text(os.urandom(4).hex())
        git(self.repo, "add", "-A")
        return git(self.repo, "commit", "-q", "-m", "change", check=False, env={"GITLEAKS_BIN": self.stub, "FAKE_GITLEAKS_RC": rc, **extra})

    def test_clean_commit_is_allowed_and_scans_staged_only(self):
        self.assertEqual(self.install().returncode, 0)
        self.assertEqual(self.commit("0").returncode, 0)
        self.assertIn("git --staged", (self.stub_dir / "args").read_text())

    def test_finding_blocks_commit(self):
        self.install()
        r = self.commit("1")
        self.assertNotEqual(r.returncode, 0); self.assertIn("possible secret", r.stderr)
        self.assertEqual(git(self.repo, "rev-list", "--count", "HEAD").stdout.strip(), "1")

    def test_gitleaks_that_ignores_staged_blocks_commit(self):
        # 8.19.x accepts --staged but scans the history, so it exits 0 on a staged secret
        self.install()
        for version in ("8.19.0", "v8.19.3"):
            r = self.commit("0", FAKE_GITLEAKS_VERSION=version)
            self.assertNotEqual(r.returncode, 0, version); self.assertIn("8.20.0", r.stderr)
        self.assertEqual(self.commit("0", FAKE_GITLEAKS_VERSION="8.20.0").returncode, 0)

    def test_gitleaks_without_the_git_command_is_not_reported_as_a_secret(self):
        # before 8.19 there is no `git` command: it fails on every commit, with or without a secret
        self.install()
        for version in ("8.16.0", "v8.18.4", "8.9.0", "7.6.1"):
            r = self.commit("1", FAKE_GITLEAKS_VERSION=version)
            self.assertNotEqual(r.returncode, 0, version); self.assertIn("8.20.0", r.stderr); self.assertNotIn("possible secret", r.stderr)
        for version in ("8.20.0", "v8.30.1", "8.100.0", "10.0.0"):
            r = self.commit("0", FAKE_GITLEAKS_VERSION=version)
            self.assertEqual(r.returncode, 0, version + r.stderr)

    def test_gitleaks_without_a_version_number_also_scans_stdin(self):
        # a go install build of 8.19.3 cannot be told apart: its `git --staged` exits 0 on a staged secret
        self.install()
        for version in ("version is set by build process", ""):
            r = self.commit("0", FAKE_GITLEAKS_VERSION=version)
            self.assertEqual(r.returncode, 0, r.stderr)
            secret = self.repo / "a secret.txt"; secret.write_text("FAKE_SECRET\n")
            r = self.commit("0", FAKE_GITLEAKS_VERSION=version)
            self.assertNotEqual(r.returncode, 0, repr(version)); self.assertIn("8.20.0", r.stderr); self.assertIn("possible secret", r.stderr)
            secret.unlink()

    def test_an_old_gitleaks_without_a_version_number_is_not_reported_as_a_secret(self):
        # Debian 13 ships 8.16.0 built without its version number: it has neither `stdin` nor `git`
        self.install()
        r = self.commit("1", FAKE_GITLEAKS_VERSION="version is set by build process", FAKE_NO_STDIN="1")
        self.assertNotEqual(r.returncode, 0); self.assertIn("nothing was scanned", r.stderr); self.assertIn("8.20.0", r.stderr); self.assertNotIn("possible secret", r.stderr)

    def test_a_git_dir_in_the_environment_does_not_change_the_repository(self):
        other = make_repo(["init"])
        with unittest.mock.patch.dict(os.environ, GIT_DIR=str(other / ".git")):
            self.assertEqual(self.install().returncode, 0)
        self.assertFalse((other / ".git" / "hooks" / "pre-commit").exists()); self.assertTrue((self.repo / ".git" / "hooks" / "pre-commit").exists())

    def test_cdpath_in_the_environment_does_not_change_the_folder(self):
        top = Path(tempfile.mkdtemp()).resolve(); here, other = top / "here", top / "other"
        for d in (here, other):
            (d / "app").mkdir(parents=True); git(d / "app", "init", "-q", "-b", "main")
        for cdpath in (".", str(other)):  # with it, cd prints the folder, and may enter another one
            with self.subTest(cdpath):
                r = subprocess.run(["bash", str(BIN / "install-gitleaks-hook"), "app"], capture_output=True, text=True, cwd=here, env={**os.environ, "CDPATH": cdpath})
                hook = here / "app/.git/hooks/pre-commit"
                self.assertEqual((r.returncode, r.stdout), (0, "installed: %s\n" % hook), r.stderr)
                self.assertTrue(hook.exists()); self.assertFalse((other / "app/.git/hooks/pre-commit").exists())
                self.assertEqual([p.name for p in here.iterdir()], ["app"])
                hook.unlink()

    def test_missing_gitleaks_warns_unless_required(self):
        self.install()
        r = self.commit("0", GITLEAKS_BIN="/nonexistent/gitleaks")
        self.assertEqual(r.returncode, 0); self.assertIn("skipped", r.stderr)
        r = self.commit("0", GITLEAKS_BIN="/nonexistent/gitleaks", GITLEAKS_HOOK_REQUIRED="1")
        self.assertNotEqual(r.returncode, 0)

    def test_existing_hook_is_chained_and_install_is_idempotent(self):
        hook = self.repo / ".git" / "hooks" / "pre-commit"
        hook.write_text('#!/bin/sh\necho ran > "%s/chained-ran"\nexit "${CHAINED_RC:-0}"\n' % self.stub_dir); hook.chmod(0o755)
        self.install(); self.install()
        self.assertTrue((self.repo / ".git" / "hooks" / "pre-commit.chained").exists())
        self.assertEqual(self.commit("0").returncode, 0)
        self.assertTrue((self.stub_dir / "chained-ran").exists())
        r = self.commit("0", CHAINED_RC="1")
        self.assertNotEqual(r.returncode, 0)

    def test_uninstall_restores_previous_hook(self):
        hook = self.repo / ".git" / "hooks" / "pre-commit"
        hook.write_text("#!/bin/sh\nexit 0\n"); hook.chmod(0o755)
        self.install(); self.assertEqual(self.install("--uninstall").returncode, 0)
        self.assertNotIn("managed by git-quality-metrics", hook.read_text())
        self.assertFalse((self.repo / ".git" / "hooks" / "pre-commit.chained").exists())

    def test_uninstall_leaves_the_hook_of_another_tool(self):
        hook = self.repo / ".git" / "hooks" / "pre-commit"; hook.write_text("#!/bin/sh\nexit 1\n")
        r = self.install("--uninstall")
        self.assertEqual((r.returncode, r.stdout), (0, "not installed\n")); self.assertEqual(hook.read_text(), "#!/bin/sh\nexit 1\n")

    def test_an_existing_chained_hook_is_not_overwritten(self):
        hook = self.repo / ".git" / "hooks" / "pre-commit"; chained = hook.parent / "pre-commit.chained"
        hook.write_text("new\n"); chained.write_text("old\n")
        r = self.install()
        self.assertEqual((hook.read_text(), chained.read_text()), ("new\n", "old\n"))
        self.assertEqual(r.returncode, 1); self.assertIn("already exists", r.stderr)

    def test_a_folder_in_the_place_of_the_hook_is_refused(self):
        hook = self.repo / ".git" / "hooks" / "pre-commit"; hook.mkdir()
        r = self.install()
        self.assertEqual(r.returncode, 1, r.stdout); self.assertIn("is a folder", r.stderr); self.assertEqual(list(hook.iterdir()), [])

    def test_help_unknown_option_and_plain_directory(self):
        run = lambda *a: subprocess.run(["bash", str(BIN / "install-gitleaks-hook"), *map(str, a)], capture_output=True, text=True)
        for flag in ("--help", "-h"):
            r = run(flag)
            self.assertEqual(r.returncode, 0, r.stderr); self.assertIn("install-gitleaks-hook", r.stdout); self.assertIn("--shared installs there anyway", r.stdout)
        self.assertEqual(run("--bogus", self.repo).returncode, 2)
        r = run(tempfile.mkdtemp())
        self.assertEqual(r.returncode, 2)
        self.assertEqual(len(r.stderr.strip().splitlines()), 1); self.assertIn("not a git repository", r.stderr)

    def test_honors_core_hooks_path(self):
        hooks = self.repo / "my-hooks"; hooks.mkdir()
        git(self.repo, "config", "core.hooksPath", str(hooks))
        self.install()
        self.assertTrue((hooks / "pre-commit").exists())

    def shared_hooks(self):
        """A hooks folder outside the repository, with a hook in it, as a global core.hooksPath would give."""
        hooks = Path(tempfile.mkdtemp()) / "hooks"; hooks.mkdir()
        (hooks / "pre-commit").write_text("#!/bin/sh\nexit 0\n"); (hooks / "pre-commit").chmod(0o755)
        return hooks

    def assert_refused(self, hooks):
        before = {p.name: p.read_text() for p in hooks.iterdir()}
        r = self.install()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr); self.assertIn("--shared", r.stderr); self.assertIn(str(hooks.resolve()), r.stderr)
        self.assertEqual({p.name: p.read_text() for p in hooks.iterdir()}, before)

    def test_shared_hooks_folder_is_left_alone(self):
        hooks = self.shared_hooks()
        config = self.stub_dir / "global.gitconfig"
        git(self.repo, "config", "--file", str(config), "core.hooksPath", str(hooks))
        with self.subTest("global setting"), unittest.mock.patch.dict(os.environ, GIT_CONFIG_GLOBAL=str(config)):
            self.assert_refused(hooks)
        with self.subTest("repository setting"):
            git(self.repo, "config", "core.hooksPath", str(hooks)); self.assert_refused(hooks)
        with self.subTest("link inside the repository"):
            (self.repo / "linked").symlink_to(hooks); git(self.repo, "config", "core.hooksPath", "linked"); self.assert_refused(hooks)
        with self.subTest("folder with the same prefix"):
            twin = Path(str(self.repo) + "-hooks"); twin.mkdir(); git(self.repo, "config", "core.hooksPath", str(twin)); self.assert_refused(twin)
        with self.subTest("folder that does not exist yet"):
            missing = hooks.parent / "new" / "hooks"; git(self.repo, "config", "core.hooksPath", str(missing))
            self.assertEqual(self.install().returncode, 1); self.assertFalse(missing.parent.exists())

    def test_global_folder_inside_the_repository_is_shared_too(self):
        hooks = self.repo / "my-hooks"; hooks.mkdir(); (hooks / "pre-commit").write_text("#!/bin/sh\nexit 0\n")
        config = self.stub_dir / "global.gitconfig"
        with unittest.mock.patch.dict(os.environ, GIT_CONFIG_GLOBAL=str(config)):
            git(self.repo, "config", "--file", str(config), "core.hooksPath", str(hooks)); self.assert_refused(hooks)
            # a relative path gives each repository its own folder
            git(self.repo, "config", "--file", str(config), "core.hooksPath", ".githooks")
            r = self.install(); self.assertEqual(r.returncode, 0, r.stderr); self.assertTrue((self.repo / ".githooks" / "pre-commit").exists())

    def test_system_settings_and_windows_paths_are_shared_too(self):
        config = self.stub_dir / "shared.gitconfig"
        for scope in ({"GIT_CONFIG_GLOBAL": str(config)}, {"GIT_CONFIG_SYSTEM": str(config), "GIT_CONFIG_NOSYSTEM": "0"}):
            for path in (str(self.repo / "my-hooks"), "C:/hooks"):
                with self.subTest(path, scope=list(scope)[0]), unittest.mock.patch.dict(os.environ, scope):
                    git(self.repo, "config", "--file", str(config), "core.hooksPath", path)
                    r = self.install(); self.assertEqual(r.returncode, 1, r.stdout); self.assertIn("--shared", r.stderr)

    def test_failed_install_keeps_the_previous_hook(self):
        hooks = self.repo / ".git" / "hooks"; hook = hooks / "pre-commit"
        hook.write_text("#!/bin/sh\nexit 1\n"); hook.chmod(0o755)
        before = sorted(p.name for p in hooks.iterdir())
        for tool in ("mktemp", "cat", "chmod", "cp", "mv"):
            with self.subTest(tool), tempfile.TemporaryDirectory() as fake:
                (Path(fake) / tool).write_text("#!/bin/sh\necho partial\nexit 1\n"); (Path(fake) / tool).chmod(0o755)
                with unittest.mock.patch.dict(os.environ, PATH=fake + os.pathsep + os.environ["PATH"]):
                    r = self.install()
                self.assertNotEqual(r.returncode, 0, r.stdout)
                self.assertEqual(hook.read_text(), "#!/bin/sh\nexit 1\n"); self.assertTrue(os.access(hook, os.X_OK))
                self.assertEqual(sorted(p.name for p in hooks.iterdir()), before)

    def test_signal_during_the_last_rename_keeps_the_previous_hook(self):
        hook = self.repo / ".git" / "hooks" / "pre-commit"; chained = hook.parent / "pre-commit.chained"
        hook.write_text("#!/bin/sh\nexit 1\n"); hook.chmod(0o755)
        for sig in ("TERM", "HUP"):
            with self.subTest(sig), tempfile.TemporaryDirectory() as fake:
                mv = Path(fake) / "mv"
                mv.write_text('#!/bin/sh\n"%s" "$@"\nkill -%s $PPID\n' % (shutil.which("mv"), sig)); mv.chmod(0o755)
                with unittest.mock.patch.dict(os.environ, PATH=fake + os.pathsep + os.environ["PATH"]):
                    r = self.install()
                self.assertNotEqual(r.returncode, 0); self.assertIn("the hook is installed", r.stderr)
                self.assertIn("managed by git-quality-metrics", hook.read_text())
                self.assertEqual(chained.read_text(), "#!/bin/sh\nexit 1\n")
                self.assertEqual(self.install("--uninstall").returncode, 0)
                self.assertEqual(hook.read_text(), "#!/bin/sh\nexit 1\n")

    def test_dangling_link_is_not_written_through(self):
        outside = Path(tempfile.mkdtemp()) / "missing"
        hook = self.repo / ".git" / "hooks" / "pre-commit"; hook.symlink_to(outside)
        r = self.install(); self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(outside.exists()); self.assertFalse(hook.is_symlink())
        self.assertEqual(self.commit("0").returncode, 0); self.assertNotEqual(self.commit("1").returncode, 0)
        self.assertEqual(self.install("--uninstall").returncode, 0)
        self.assertEqual(os.readlink(hook), str(outside)); self.assertFalse((hook.parent / "pre-commit.chained").is_symlink())

    def test_shared_option_installs_and_uninstall_restores(self):
        hooks = self.shared_hooks(); before = (hooks / "pre-commit").read_text()
        git(self.repo, "config", "core.hooksPath", str(hooks))
        r = self.install("--shared"); self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("managed by git-quality-metrics", (hooks / "pre-commit").read_text())
        self.assertEqual(self.install("--uninstall").returncode, 0)
        self.assertEqual((hooks / "pre-commit").read_text(), before); self.assertFalse((hooks / "pre-commit.chained").exists())

    def test_worktree_uses_the_hooks_of_its_own_repository(self):
        tree = Path(tempfile.mkdtemp()) / "tree"
        git(self.repo, "worktree", "add", "-q", str(tree))
        r = subprocess.run(["bash", str(BIN / "install-gitleaks-hook"), str(tree)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr); self.assertTrue((self.repo / ".git" / "hooks" / "pre-commit").exists())

    def test_husky9_is_refused_and_its_pre_commit_still_blocks(self):
        generated = self.repo / ".husky" / "_"; generated.mkdir(parents=True)
        (self.repo / ".husky" / "pre-commit").write_text("exit 1\n")
        # same lookup as husky 9's `h`: the script is found through the hook's own file name
        (generated / "h").write_text('n=$(basename "$0")\ns=$(dirname "$(dirname "$0")")/$n\n[ ! -f "$s" ] && exit 0\nsh -e "$s" "$@"\nexit $?\n')
        shim = generated / "pre-commit"
        shim.write_text('#!/usr/bin/env sh\n. "$(dirname "$0")/h"\n'); shim.chmod(0o755)
        git(self.repo, "config", "core.hooksPath", ".husky/_")
        before = shim.read_text()
        r = self.install()
        self.assertNotEqual(self.commit("0").returncode, 0, "the project's .husky/pre-commit no longer runs")
        self.assertEqual(r.returncode, 1); self.assertIn("Husky", r.stderr); self.assertIn("gitleaks git --staged", r.stderr); self.assertIn("8.20.0", r.stderr)
        self.assertEqual(shim.read_text(), before)
        self.assertFalse((generated / "pre-commit.chained").exists())
        shim.write_text("# managed by git-quality-metrics: gitleaks-pre-commit\n")  # left by a version that did not refuse
        self.assertIn("run --uninstall first", self.install().stderr)

    def test_option_after_repo_is_rejected_instead_of_installing(self):
        r = subprocess.run(["bash", str(BIN / "install-gitleaks-hook"), str(self.repo), "--uninstall"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)
        self.assertFalse((self.repo / ".git" / "hooks" / "pre-commit").exists())

    def test_disabled_hook_stays_disabled_after_install(self):
        hook = self.repo / ".git" / "hooks" / "pre-commit"
        hook.write_text("#!/bin/sh\nexit 1\n"); hook.chmod(0o644)
        self.install()
        self.assertEqual(self.commit("0").returncode, 0)
        self.install("--uninstall")
        self.assertFalse(os.access(hook, os.X_OK))


if __name__ == "__main__":
    unittest.main()
