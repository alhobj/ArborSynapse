"""macOS window for starting and stopping the local ArborSynapse server."""
import select
import subprocess
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, ttk
import webbrowser


class Launcher:
    def __init__(self, window):
        self.window = window
        self.server = None
        self.closing = False
        self.address = None
        window.title("ArborSynapse")
        window.resizable(False, False)
        self.icon = tk.PhotoImage(file=str(Path(__file__).with_name("logo.png")))
        window.iconphoto(True, self.icon)
        panel = ttk.Frame(window, padding=18)
        panel.pack()
        self.status = ttk.Label(panel, text="Klargjør ArborSynapse …")
        self.status.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 12))
        self.open_button = ttk.Button(panel, text="Åpne i nettleseren", command=self.open_browser, state="disabled")
        self.open_button.grid(row=1, column=0)
        ttk.Button(panel, text="Avslutt", command=self.close).grid(row=1, column=1, padx=6)
        window.protocol("WM_DELETE_WINDOW", self.close)
        window.createcommand("tk::mac::Quit", self.close)
        self.setup = subprocess.Popen(["/bin/sh", "ArborSynapse.command", "--prepare"])
        window.after(150, self.poll_setup)

    def poll_setup(self):
        code = self.setup.poll()
        if code is None:
            self.window.after(150, self.poll_setup)
        elif self.closing:
            self.window.destroy()
        elif code:
            self.failed("Klargjøringen mislyktes. Åpne ArborSynapse.command for å se detaljene.")
        else:
            try:
                self.server = subprocess.Popen(
                    [".venv/bin/python", "run.py", "--stop-on-input-close"],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                )
            except OSError as error:
                self.failed(str(error))
                return
            self.status.configure(text="Starter lokal server …")
            self.poll_server()

    def poll_server(self):
        if self.server.poll() is not None:
            self.failed("Serveren stoppet. Åpne ArborSynapse.command for å se detaljene.")
            return
        if not self.address and select.select([self.server.stdout], [], [], 0)[0]:
            line = self.server.stdout.readline().strip()
            if line.startswith("ArborSynapse: http://127.0.0.1:"):
                self.address = line.split(" ", 1)[1]
                self.status.configure(text="ArborSynapse kjører.")
                self.open_button.configure(state="normal")
                self.open_browser()
        self.window.after(250, self.poll_server)

    def open_browser(self):
        if self.address:
            webbrowser.open(self.address)

    def failed(self, message):
        self.open_button.configure(state="disabled")
        self.status.configure(text="ArborSynapse har stoppet.")
        messagebox.showerror("ArborSynapse", message, parent=self.window)

    def close(self):
        self.closing = True
        if self.setup.poll() is None:
            self.status.configure(text="Avslutter når klargjøringen er ferdig …")
            return
        if self.server and self.server.stdin:
            self.server.stdin.close()
        self.window.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    Launcher(root)
    root.mainloop()
