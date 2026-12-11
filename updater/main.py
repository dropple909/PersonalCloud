import tkinter as tk
from tkinter import messagebox


def main() -> None:
	root = tk.Tk()
	root.withdraw()
	messagebox.showinfo(
		"Personal Cloud",
		"Les mises à jour automatiques ne sont pas encore disponibles.",
		parent=root,
	)
	root.destroy()


if __name__ == "__main__":
	main()
