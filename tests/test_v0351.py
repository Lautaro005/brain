"""v0.03.5.1: una sola URL de Tailscale para la familia (brain, Spaces, AI WorkStudio).

Quién tiene el puerto 443 de Funnel, la marca compartida (~/.workstudio-family/funnel.json), tomar la URL de otra
app y soltarla cuando otra la toma. Sin Tailscale real: `remote._serve_status` es un doble."""
import json


def _serve(port: int) -> dict:
    """Lo que devuelve `tailscale serve status --json` con un Funnel en primer plano en el 443 hacia ese puerto."""
    return {"Foreground": {"abc": {
        "TCP": {"443": {"HTTPS": True}},
        "Web": {"pc.tail.ts.net:443": {"Handlers": {"/": {"Proxy": f"http://127.0.0.1:{port}"}}}},
        "AllowFunnel": {"pc.tail.ts.net:443": True},
    }}}


def test_who_holds_the_tailscale_url():
    from brain_mcp import remote

    assert remote.funnel_holder({}) is None
    assert remote.funnel_holder(_serve(8770)) == "brain"
    assert remote.funnel_holder(_serve(8771)) == "workstudio"
    assert remote.funnel_holder(_serve(47991)) == "spaces"
    assert remote.funnel_holder(_serve(47890)) == "openblocks"
    assert remote.funnel_holder(_serve(47790)) == "lumina"
    # el puerto no dice nada: el dueño de la marca, o "other"
    assert remote.funnel_holder(_serve(5000), {"owner": "spaces", "at": 1}) == "spaces"
    assert remote.funnel_holder(_serve(5000)) == "other"
    # otro puerto de Funnel no ocupa el nuestro
    assert remote.funnel_holder({"TCP": {"10000": {"HTTPS": True}}}) is None


def test_a_newer_claim_from_another_app_lets_go():
    from brain_mcp import remote

    assert remote.displaced_by({"owner": "workstudio", "at": 20}, 10) == "workstudio"
    assert remote.displaced_by({"owner": "workstudio", "at": 5}, 10) is None
    assert remote.displaced_by({"owner": "brain", "at": 20}, 10) is None
    assert remote.displaced_by({"owner": "spaces", "at": 20}, 0) is None  # brain no la tenía
    assert remote.displaced_by(None, 10) is None


def test_claim_file_is_shared_and_released():
    from brain_mcp import remote

    at = remote.write_claim()
    assert json.loads(remote.FAMILY_CLAIM.read_text()) == {"owner": "brain", "at": at}
    assert remote.holds_funnel() == at
    remote.release_claim()
    assert not remote.FAMILY_CLAIM.exists() and remote.holds_funnel() == 0
    # la marca de otra app no se borra
    remote.FAMILY_CLAIM.write_text(json.dumps({"owner": "workstudio", "at": 1}))
    remote.release_claim()
    assert remote.FAMILY_CLAIM.exists()


def test_takeover_waits_for_the_other_app(monkeypatch):
    from brain_mcp import remote

    # WorkStudio tiene la URL y la suelta apenas ve la marca de brain
    monkeypatch.setattr(remote, "_serve_status", lambda: {} if (remote.read_claim() or {}).get("owner") == "brain" else _serve(8771))
    remote.take_funnel(wait=3)
    assert remote.read_claim()["owner"] == "brain"

    # una versión vieja que no conoce la marca: no la suelta
    monkeypatch.setattr(remote, "_serve_status", lambda: _serve(8771))
    try:
        remote.take_funnel(wait=1.2)
        raise AssertionError("tenía que fallar")
    except remote.RemoteError as e:
        assert e.code == "funnel_kept" and e.detail == "workstudio"


def test_watchdog_lets_go_when_another_app_takes_it():
    from brain_mcp import remote, services
    from test_v03402 import _Awake, _Up, _tunnel

    class _Mcp(_Up):
        stopped = False

        def stop(self):
            self.stopped = True

    remote.configure({"mode": "tailscale"})
    remote._update(enabled=True)
    t = _tunnel()
    t.start()
    mine = remote.write_claim()
    mcp = _Mcp()
    w = services.RemoteWatchdog(mcp, t, _Awake())
    w.last_tick = 1000
    assert w.tick(1005) != "displaced"  # nadie la tomó
    remote.FAMILY_CLAIM.write_text(json.dumps({"owner": "workstudio", "at": mine + 1}))
    assert w.tick(1010) == "displaced"
    assert remote.load()["enabled"] is False and not t.ours() and mcp.stopped
    assert remote.funnel_state() == {"displaced_by": "workstudio", "funnel_taken": None}


def test_watchdog_never_takes_it_from_another_app(monkeypatch):
    from brain_mcp import remote, services
    from test_v03402 import _Awake, _Up, _tunnel

    remote.configure({"mode": "tailscale"})
    remote._update(enabled=True)
    monkeypatch.setattr(remote, "_serve_status", lambda: _serve(47991))
    t = _tunnel()  # el túnel de brain no está corriendo
    w = services.RemoteWatchdog(_Up(), t, _Awake())
    w.last_tick = 1000
    w.tick(1200)
    assert t.starts == 0 and remote.funnel_state()["funnel_taken"] == "spaces"
