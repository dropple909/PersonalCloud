from __future__ import annotations

import queue
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk


PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
ENV_PYTHON = PROJECT_ROOT / ".venv" / "Scripts" / "python.exe"
LOG_PATH = PROJECT_ROOT / "logs" / "installer" / "install.log"
RUNTIME_DIRECTORIES = (
	"users",
	"shared/public",
	"logs/server",
	"logs/security",
	"logs/accounts",
	"logs/updater",
	"backups/database",
	"backups/users",
	"backups/releases",
)


class InstallerWindow:
	def __init__(self, root: tk.Tk) -> None:
		self.root = root
		self.root.title("Personal Cloud - Installation")
		self.root.resizable(False, False)
		self.messages: queue.Queue[tuple[str, str]] = queue.Queue()

		frame = ttk.Frame(root, padding=20)
		frame.grid(sticky="nsew")
		ttk.Label(frame, text="Préparer Personal Cloud", font=("Segoe UI", 14, "bold")).grid(
			row=0, column=0, sticky="w"
		)
		self.status = ttk.Label(frame, text="Installe l’environnement Python et les dépendances.")
		self.status.grid(row=1, column=0, sticky="w", pady=(10, 16))
		self.progress = ttk.Progressbar(frame, mode="indeterminate", length=340)
		self.progress.grid(row=2, column=0, sticky="ew", pady=(0, 16))
		self.install_button = ttk.Button(frame, text="Installer", command=self.install)
		self.install_button.grid(row=3, column=0, sticky="e")
		self.root.after(100, self.check_messages)

	def install(self) -> None:
		self.install_button.state(["disabled"])
		self.progress.start(12)
		self.status.configure(text="Installation en cours…")
		threading.Thread(target=self.run_install, daemon=True).start()

	def run_install(self) -> None:
		try:
			for directory in RUNTIME_DIRECTORIES:
				(PROJECT_ROOT / directory).mkdir(parents=True, exist_ok=True)

			commands = [
				[sys.executable, "-m", "venv", str(PROJECT_ROOT / ".venv")],
				[
					str(ENV_PYTHON),
					"-m",
					"pip",
					"install",
					"--disable-pip-version-check",
					"-r",
					str(PROJECT_ROOT / "backend" / "requirements.txt"),
				],
			]
			output: list[str] = []
			for command in commands:
				result = subprocess.run(
					command,
					cwd=PROJECT_ROOT,
					capture_output=True,
					text=True,
					check=False,
				)
				output.extend((result.stdout, result.stderr))
				if result.returncode:
					raise RuntimeError("La préparation de l’environnement a échoué.")

			admin_result = subprocess.run(
				[str(ENV_PYTHON), "-m", "app.cli", "create-default-admin"],
				cwd=BACKEND_DIR,
				capture_output=True,
				text=True,
				check=False,
			)
			output.extend((admin_result.stdout, admin_result.stderr))
			if admin_result.returncode:
				raise RuntimeError("La création du compte administrateur initial a échoué.")
			LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
			LOG_PATH.write_text("\n".join(output), encoding="utf-8")
			self.messages.put(("success", "Installation terminée. Vous pouvez démarrer le serveur."))
		except (OSError, RuntimeError) as error:
			LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
			LOG_PATH.write_text(str(error), encoding="utf-8")
			self.messages.put(("error", "Installation impossible. Consultez le journal d’installation."))

	def check_messages(self) -> None:
		try:
			kind, text = self.messages.get_nowait()
		except queue.Empty:
			self.root.after(100, self.check_messages)
			return

		self.progress.stop()
		self.status.configure(text=text)
		self.install_button.state(["!disabled"])
		if kind == "success":
			messagebox.showinfo("Personal Cloud", text, parent=self.root)
		else:
			messagebox.showerror("Personal Cloud", f"{text}\n\nJournal : logs/installer/install.log", parent=self.root)


def main() -> None:
	root = tk.Tk()
	InstallerWindow(root)
	root.mainloop()


if __name__ == "__main__":
	main()
