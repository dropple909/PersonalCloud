"""Tests de détection locale des ports et de l'identité du serveur."""

from __future__ import annotations

import json
import socket
from pathlib import Path

from scripts.maintenance import server_control


class FakeResponse:
    """Réponse HTTP contextuelle minimale pour tester le contrôle de santé."""

    def __init__(self, content: dict[str, str]):
        self.headers = FakeHeaders()
        self._content = json.dumps(content).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *_exception):
        return None

    def read(self) -> bytes:
        return self._content


class FakeHeaders:
    """Expose le type MIME attendu par urllib."""

    @staticmethod
    def get_content_type() -> str:
        return "application/json"


def test_port_detection_finds_a_local_listener():
    """Le contrôleur reconnaît un port déjà ouvert sans arrêter son propriétaire."""
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        port = listener.getsockname()[1]

        assert server_control.is_port_open("127.0.0.1", port)


def test_wildcard_bind_is_probed_through_loopback():
    """Un serveur bindé à toutes les interfaces se vérifie sur 127.0.0.1."""
    assert server_control._probe_host("0.0.0.0") == "127.0.0.1"


def test_readiness_requires_personal_cloud_identity(monkeypatch):
    """Un HTTP 200 arbitraire ne suffit pas à annoncer le serveur comme prêt."""
    responses = iter(
        [
            FakeResponse({"status": "ok"}),
            FakeResponse({"name": "Personal Cloud API", "version": "0.1.0"}),
        ]
    )
    monkeypatch.setattr(server_control.urllib.request, "urlopen", lambda *_args, **_kwargs: next(responses))

    assert server_control.is_personal_cloud_ready("127.0.0.1", 8000)


def test_readiness_rejects_another_service(monkeypatch):
    """Une réponse de type Express ne peut pas être confondue avec Personal Cloud."""
    responses = iter(
        [
            FakeResponse({"status": "ok"}),
            FakeResponse({"name": "Un autre serveur"}),
        ]
    )
    monkeypatch.setattr(server_control.urllib.request, "urlopen", lambda *_args, **_kwargs: next(responses))

    assert not server_control.is_personal_cloud_ready("127.0.0.1", 8000)


def test_start_refuses_a_port_owned_by_another_service(tmp_path: Path, monkeypatch):
    """Un serveur étranger sur le port ne déclenche ni faux succès ni second serveur."""
    fake_python = tmp_path / "python.exe"
    fake_python.write_text("", encoding="ascii")
    config = tmp_path / "server.json"
    config.write_text('{"host":"127.0.0.1","port":8000}', encoding="utf-8")
    notifications: list[tuple[str, bool]] = []

    monkeypatch.setattr(server_control, "PYTHON", fake_python)
    monkeypatch.setattr(server_control, "PID_FILE", tmp_path / "backend.pid")
    monkeypatch.setattr(server_control, "LOG_FILE", tmp_path / "backend.log")
    monkeypatch.setattr(server_control, "SERVER_CONFIG", config)
    monkeypatch.setattr(server_control, "is_port_open", lambda *_args: True)
    monkeypatch.setattr(server_control, "is_personal_cloud_ready", lambda *_args: False)
    monkeypatch.setattr(
        server_control,
        "notify",
        lambda text, *, error=False: notifications.append((text, error)),
    )

    assert server_control.start_server() == 1
    assert not (tmp_path / "backend.pid").exists()
    assert notifications and notifications[-1][1] is True
