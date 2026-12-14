from pathlib import Path
import shutil
import subprocess


def test_publish_retries_only_the_export_commit(tmp_path):
    repo = tmp_path / "work"
    repo.mkdir()
    remote = tmp_path / "remote.git"

    def run(*args, check=True):
        return subprocess.run(args, cwd=repo, check=check, capture_output=True, text=True)

    run("git", "init", "--bare", str(remote))
    run("git", "init", "-b", "main")
    run("git", "config", "user.name", "Test")
    run("git", "config", "user.email", "test@example.com")
    run("git", "remote", "add", "origin", str(remote))
    (repo / "out").mkdir()
    outputs = ("index.html", "details.json", "defense.json", "sitemap.xml")
    for name in (*outputs, "privacy.html"):
        (repo / "out" / name).write_text("original\n")
    run("git", "add", "out")
    run("git", "commit", "-m", "initial")
    run("git", "push", "origin", "main")
    initial = run("git", "rev-parse", "HEAD").stdout

    script = repo / "scripts/publish.sh"
    script.parent.mkdir()
    shutil.copyfile(Path(__file__).parents[1] / "scripts/publish.sh", script)
    (repo / "out/index.html").write_text("collected\n")
    (repo / "out/sitemap.xml").write_text("collected\n")
    (repo / "out/privacy.html").write_text("unrelated\n")
    run("git", "add", "out/sitemap.xml", "out/privacy.html")

    hook = remote / "hooks/pre-receive"
    hook.write_text("#!/bin/sh\nexit 1\n")
    hook.chmod(0o755)
    assert run("bash", str(script), check=False).returncode != 0
    collected = run("git", "rev-parse", "HEAD").stdout
    assert collected != initial
    assert run("git", "--git-dir", str(remote), "rev-parse", "main").stdout == initial

    hook.unlink()
    run("bash", str(script))
    assert run("git", "--git-dir", str(remote), "rev-parse", "main").stdout == collected
    assert run("git", "diff", "HEAD^", "HEAD", "--name-only").stdout.splitlines() == [
        "out/index.html", "out/sitemap.xml",
    ]
    assert run("git", "diff", "--cached", "--name-only").stdout == "out/privacy.html\n"
    run("bash", str(script))
    assert run("git", "rev-parse", "HEAD").stdout == collected

    run("git", "commit", "-m", "chore: publish collected goalkeeper statistics")
    (repo / "out/index.html").write_text("next collection\n")
    assert run("bash", str(script), check=False).returncode != 0
    assert run("git", "--git-dir", str(remote), "rev-parse", "main").stdout == collected
