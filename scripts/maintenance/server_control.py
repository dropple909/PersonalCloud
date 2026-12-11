from __future__ import annotations

import ipaddress
import json
import os
import socket
import subprocess
import sys
import time
import tkinter as tk
import urllib.error
import urllib.request
from pathlib import Path
from tkinter import messagebox


PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = PROJECT_ROOT / "backend"
PYTHON = PROJECT_ROOT / ".venv" / "Scripts" / "python.exe"
PID_FILE = PROJECT_ROOT / "logs" / "server" / "backend.pid"
LOG_FILE = PROJECT_ROOT / "logs" / "server" / "backend.log"
SERVER_CONFIG = PROJECT_ROOT / "config" / "server.json"


def notify(text: str, *, error: bool = False) -> None:
    root = tk.Tk()
    root.withdraw()
    show = messagebox.showerror if error else messagebox.showinfo
    show("Personal Cloud", text, parent=root)
    root.destroy()


def log_error(text: str) -> None:
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with LOG_FILE.open("a", encoding="utf-8") as log:
        log.write(text.rstrip() + "\n")


def process_command_line(pid: int) -> str | None:
    command = (
        f"$process = Get-CimInstance Win32_Process -Filter 'ProcessId = {pid}'; "
        "if ($process) { [Console]::Write($process.CommandLine) }"
    )
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        return None
    return result.stdout


def is_our_server(pid: int) -> bool:
    command_line = process_command_line(pid)
    return bool(
        command_line
        and "uvicorn" in command_line.casefold()
        and "app.main:app" in command_line.casefold()
        and str(BACKEND_DIR).casefold() in command_line.casefold()
    )


def _probe_host(host: str) -> str:
    """Mappe les adresses wildcard/localhost à une adresse de loopback testable."""
    return "127.0.0.1" if host in {"0.0.0.0", "localhost"} else host


def is_port_open(host: str, port: int) -> bool:
    """Détecte un listener sur l'adresse configurée sans démarrer de processus."""
    try:
        with socket.create_connection((_probe_host(host), port), timeout=0.25):
            return True
    except OSError:
        return False


def is_personal_cloud_ready(host: str, port: int) -> bool:
    """Vérifie l'identité de l'API au lieu de confondre un port ouvert avec le serveur."""
    base_url = f"http://{_probe_host(host)}:{port}/api/v1"
    try:
        with urllib.request.urlopen(f"{base_url}/health", timeout=1) as response:
            if response.headers.get_content_type() != "application/json":
                return False
            health = json.loads(response.read())
        with urllib.request.urlopen(f"{base_url}/info", timeout=1) as response:
            if response.headers.get_content_type() != "application/json":
                return False
            info = json.loads(response.read())
    except (OSError, ValueError, urllib.error.URLError):
        return False
    return (
        isinstance(health, dict)
        and isinstance(info, dict)
        and health.get("status") == "ok"
        and info.get("name") == "Personal Cloud API"
    )


def load_server_binding() -> tuple[str, int]:
    """Lit le bind configuré et refuse une exposition sur une adresse publique."""
    try:
        configuration = json.loads(SERVER_CONFIG.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError("Le fichier config/server.json est absent ou invalide.") from error
    if not isinstance(configuration, dict):
        raise ValueError("Le fichier config/server.json doit contenir un objet JSON.")
    host = configuration.get("host", "127.0.0.1")
    port = configuration.get("port", 8000)
    if not isinstance(host, str) or not host:
        raise ValueError("L'adresse d'écoute dans config/server.json est invalide.")
    if host != "0.0.0.0":
        try:
            address = ipaddress.ip_address(host)
        except ValueError as error:
            if host != "localhost":
                raise ValueError("L'adresse d'écoute doit être locale ou privée.") from error
        else:
            if not (address.is_private or address.is_loopback or address.is_link_local):
                raise ValueError("L'adresse d'écoute publique est refusée.")
    if not isinstance(port, int) or isinstance(port, bool) or not 1 <= port <= 65535:
        raise ValueError("Le port dans config/server.json doit être entre 1 et 65535.")
    return host, port


def start_server() -> int:
    if not PYTHON.is_file():
        notify("Lancez d’abord l’installation de Personal Cloud.", error=True)
        return 1

    if PID_FILE.exists():
        try:
            running_pid = int(PID_FILE.read_text(encoding="ascii").strip())
        except (OSError, ValueError):
            running_pid = 0
        if running_pid and is_our_server(running_pid):
            notify("Le serveur Personal Cloud est déjà démarré.")
            return 0
        PID_FILE.unlink(missing_ok=True)

    try:
        host, port = load_server_binding()
    except ValueError as error:
        notify(str(error), error=True)
        return 1

    if is_port_open(host, port):
        if is_personal_cloud_ready(host, port):
            notify(f"Personal Cloud est déjà accessible sur {host}:{port}.")
            return 0
        log_error(f"Le port {port} de {host} est déjà utilisé par une autre application.")
        notify(
            "Le port configuré est déjà utilisé par une autre application. "
            "Fermez-la ou choisissez un autre port dans config/server.json.",
            error=True,
        )
        return 1

    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with LOG_FILE.open("a", encoding="utf-8") as log:
        environment = os.environ.copy()
        environment["PERSONAL_CLOUD_BIND_ADDRESS"] = host
        environment["PERSONAL_CLOUD_SERVER_PORT"] = str(port)
        process = subprocess.Popen(
            [
                str(PYTHON),
                "-m",
                "uvicorn",
                "app.main:app",
                "--app-dir",
                str(BACKEND_DIR),
                "--host",
                host,
                "--port",
                str(port),
            ],
            cwd=BACKEND_DIR,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            env=environment,
            creationflags=subprocess.CREATE_NO_WINDOW | subprocess.DETACHED_PROCESS,
        )
    PID_FILE.write_text(str(process.pid), encoding="ascii")
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        if process.poll() is not None:
            break
        if is_personal_cloud_ready(host, port):
            notify(
                f"Personal Cloud est démarré sur {host}:{port}. "
                "Pour un accès LAN, vérifiez le pare-feu Windows."
            )
            return 0
        time.sleep(0.25)

    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=3)
    PID_FILE.unlink(missing_ok=True)
    log_error("Le serveur n'a pas répondu correctement au contrôle de santé après le démarrage.")
    notify(
        "Le serveur n'a pas pu démarrer ou n'a pas répondu au contrôle de santé. "
        "Consultez le journal de l'application.",
        error=True,
    )
    return 1


def stop_server() -> int:
    if not PID_FILE.exists():
        notify("Aucun serveur Personal Cloud démarré par ce projet n’a été trouvé.")
        return 0

    try:
        pid = int(PID_FILE.read_text(encoding="ascii").strip())
    except (OSError, ValueError):
        PID_FILE.unlink(missing_ok=True)
        notify("L’état du serveur a été réinitialisé; aucun processus n’a été arrêté.", error=True)
        return 1

    if not is_our_server(pid):
        PID_FILE.unlink(missing_ok=True)
        notify("Le processus enregistré ne correspond pas au serveur Personal Cloud; il n’a pas été arrêté.", error=True)
        return 1

    result = subprocess.run(
        ["taskkill.exe", "/PID", str(pid), "/T", "/F"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        log_error(result.stderr or result.stdout or "Arrêt du processus impossible.")
        notify("L’arrêt du serveur a échoué. Consultez les journaux de l’application.", error=True)
        return 1

    PID_FILE.unlink(missing_ok=True)
    notify("Le serveur Personal Cloud est arrêté.")
    return 0


def main() -> int:
    if sys.platform != "win32":
        notify("La gestion du serveur par ce script nécessite Windows.", error=True)
        return 1
    if len(sys.argv) != 2 or sys.argv[1] not in {"start", "stop"}:
        notify("Cette commande ne peut pas être exécutée.", error=True)
        return 2
    return start_server() if sys.argv[1] == "start" else stop_server()


if __name__ == "__main__":
    raise SystemExit(main())