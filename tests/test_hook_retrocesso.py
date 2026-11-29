# -*- coding: utf-8 -*-
"""D1 do Marco 4: o hook reference-transaction bloqueia retrocesso/exclusão de feat/pywebview-v2."""
from __future__ import annotations

import os
import pathlib
import shutil
import subprocess

import pytest

RAIZ = pathlib.Path(__file__).resolve().parent.parent
HOOK = RAIZ / "tools" / "git-hooks" / "reference-transaction"

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git indisponível")


def _git(repo: pathlib.Path, *args: str, env: dict | None = None) -> subprocess.CompletedProcess:
    base = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
    base.pop("ESTOKE_PERMITIR_RETROCESSO", None)
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, env={**base, **(env or {})})


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "repo"
    r.mkdir()
    assert _git(r, "init", "-q", "-b", "feat/pywebview-v2").returncode == 0
    destino = r / ".git" / "hooks" / "reference-transaction"
    shutil.copyfile(HOOK, destino)
    destino.chmod(0o755)
    for i in (1, 2):
        (r / "a.txt").write_text(str(i), encoding="utf-8")
        _git(r, "add", "a.txt")
        assert _git(r, "commit", "-q", "-m", f"c{i}").returncode == 0
    return r


def _head(repo):
    return _git(repo, "rev-parse", "feat/pywebview-v2").stdout.strip()


def test_avanco_normal_passa(repo):
    (repo / "a.txt").write_text("3", encoding="utf-8")
    _git(repo, "add", "a.txt")
    assert _git(repo, "commit", "-q", "-m", "c3").returncode == 0


def test_reset_para_tras_bloqueado(repo):
    antes = _head(repo)
    res = _git(repo, "reset", "-q", "--soft", "HEAD~1")
    assert res.returncode != 0 and "BLOQUEADO" in res.stderr
    assert _head(repo) == antes


def test_branch_f_para_tras_bloqueado_em_outra_branch(repo):
    antes = _head(repo)
    _git(repo, "checkout", "-q", "-b", "outra")
    res = _git(repo, "branch", "-f", "feat/pywebview-v2", "HEAD~1")
    assert res.returncode != 0 and _head(repo) == antes


def test_exclusao_bloqueada(repo):
    _git(repo, "checkout", "-q", "-b", "outra")
    res = _git(repo, "branch", "-D", "feat/pywebview-v2")
    assert res.returncode != 0 and "BLOQUEADO" in res.stderr


def test_liberacao_explicita(repo):
    antes = _head(repo)
    res = _git(repo, "reset", "-q", "--soft", "HEAD~1", env={"ESTOKE_PERMITIR_RETROCESSO": "1"})
    assert res.returncode == 0 and _head(repo) != antes


def test_outras_branches_livres(repo):
    _git(repo, "checkout", "-q", "-b", "feat/pywebview-fX")
    assert _git(repo, "reset", "-q", "--soft", "HEAD~1").returncode == 0
