"""v0.03.6: abrir el vault en OpenBlocks (family.openblocks_open), qué vault se busca después, y cambiar el servicio
del acceso por URL sin pisar la URL de Tailscale de otra app."""
import json
import os
import sys

import pytest

from brain_mcp import family, vault
from tests.test_dashboard import dash  # noqa: F401  (fixture)
from tests.test_v034 import _post


def _fake_openblocks(tmp_path, version="0.2.0", fail=""):
    """Un `openblocks` de juguete: contesta --version y anota con qué argumentos lo abrieron."""
    seen = tmp_path / "args.json"
    py = tmp_path / "ob.py"
    py.write_text(f"""import json, sys
if sys.argv[1:] == ["--version"]:
    print("openblocks {version}")
elif {fail!r}:
    sys.stderr.write({fail!r}); sys.exit(2)
else:
    open({str(seen)!r}, "w", encoding="utf-8").write(json.dumps(sys.argv[1:]))
""", encoding="utf-8")
    if os.name == "nt":
        exe = tmp_path / "openblocks.cmd"
        exe.write_text(f'@"{sys.executable}" "{py}" %*\n', encoding="utf-8")
    else:
        exe = tmp_path / "openblocks"
        exe.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{py}" "$@"\n', encoding="utf-8")
        exe.chmod(0o755)
    return str(exe), seen


def _wait(path, seconds=15):
    import time

    until = time.time() + seconds
    while time.time() < until:
        if path.exists() and path.read_text(encoding="utf-8"):
            return json.loads(path.read_text(encoding="utf-8"))
        time.sleep(0.1)
    raise AssertionError("OpenBlocks no se abrió")


def test_open_in_openblocks_passes_the_vault(tmp_path, monkeypatch):
    exe, seen = _fake_openblocks(tmp_path)
    monkeypatch.setattr(family, "openblocks_cli", lambda: exe)
    assert family.openblocks_open()["vault_path"] == str(vault.VAULT)
    assert _wait(seen) == ["open", str(vault.VAULT), "--name", "brain", "--page", "BRAIN.md"]
    assert (vault.VAULT / "BRAIN.md").is_file()


def test_open_in_openblocks_says_what_is_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(family, "openblocks_cli", lambda: None)
    monkeypatch.setattr(family, "openblocks_status", lambda timeout=1.5: {"installed": False})
    with pytest.raises(family.FamilyError) as e:
        family.openblocks_open()
    assert e.value.code == "not_installed"

    exe, seen = _fake_openblocks(tmp_path, version="0.1.10")  # esa versión abre la app pero ignora la carpeta
    monkeypatch.setattr(family, "openblocks_cli", lambda: exe)
    with pytest.raises(family.FamilyError) as e:
        family.openblocks_open()
    assert (e.value.code, e.value.detail) == ("outdated", "0.1.10") and not seen.exists()


def test_open_in_openblocks_from_the_dashboard(dash, monkeypatch):  # noqa: F811
    monkeypatch.setattr(family, "openblocks_open", lambda: {"vault_path": "/v"})
    assert _post(dash, "/api/openblocks/open", {})["ok"] is True

    def boom():
        raise family.FamilyError("outdated", "0.1.10")

    monkeypatch.setattr(family, "openblocks_open", boom)
    r = _post(dash, "/api/openblocks/open", {})
    assert r["ok"] is False and r["code"] == "outdated" and r["download"].startswith("https://github.com/")


def test_openblocks_search_skips_brains_own_vault(tmp_path, monkeypatch):
    home, notes = tmp_path / "ob", tmp_path / "Notas"
    home.mkdir(), notes.mkdir()
    monkeypatch.setenv("OPENBLOCKS_HOME", str(home))

    def settings(**kw):
        (home / "settings.json").write_text(json.dumps(kw), encoding="utf-8")

    assert family._search_vault() == []  # sin ajustes: lo que decida OpenBlocks
    mine, other = {"path": str(vault.VAULT), "name": "brain"}, {"path": str(notes), "name": "Notas"}
    settings(last_vault=str(vault.VAULT), vaults=[mine, other])
    assert family._search_vault() == ["--vault", str(notes)]
    settings(last_vault=str(notes), vaults=[other, mine])
    assert family._search_vault() == []
    settings(last_vault=str(vault.VAULT), vaults=[mine, other], mcp_scope="all")
    assert family._search_vault() == []


class _Svc:
    def __init__(self):
        self.up, self.starts = True, 0

    def ours(self):
        return self.up

    def status(self):
        return "running" if self.up else "stopped"

    def start(self):
        self.up, self.starts = True, self.starts + 1

    def stop(self):
        self.up = False


def test_switching_to_tailscale_respects_the_other_app(monkeypatch):
    import dashboard
    from brain_mcp import remote
    from tests.test_v0351 import _serve

    t = _Svc()
    monkeypatch.setitem(dashboard.SERVICES, "tunnel", t)
    monkeypatch.setitem(dashboard.SERVICES, "remote_mcp", _Svc())
    monkeypatch.setattr(remote, "tool_path", lambda mode=None: "/x/tool")
    monkeypatch.setattr(dashboard.WATCHDOG, "start", lambda: None)
    monkeypatch.setattr(dashboard, "_remote_info", lambda: {"ok": True})
    remote._update(enabled=True, mode="quick")

    monkeypatch.setattr(remote, "_serve_status", lambda: _serve(8771))  # la tiene WorkStudio
    r = dashboard._remote_post("settings", {"mode": "tailscale"})
    assert r["code"] == "funnel_taken" and t.starts == 0 and remote.read_claim() is None

    monkeypatch.setattr(remote, "_serve_status", dict)  # libre
    remote._update(mode="quick")
    t.up = True
    assert dashboard._remote_post("settings", {"mode": "tailscale"})["ok"]
    assert t.starts == 1 and remote.read_claim()["owner"] == "brain" and remote.holds_funnel()
    # al pasar a otro servicio la marca se devuelve
    assert dashboard._remote_post("settings", {"mode": "quick"})["ok"]
    assert remote.read_claim() is None and not remote.holds_funnel()
