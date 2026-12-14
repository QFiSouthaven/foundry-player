import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
import subprocess
import sys
import os
import json
import threading
from pathlib import Path

# Paths (relative to this file's location)
# Robustly find the App5 directory regardless of where this file lives
_file_path = Path(__file__).resolve()
if _file_path.name == 'foundry_gui.pyw':
    if _file_path.parent.name == 'workspace':
        # Launched from App5/workspace/foundry_gui.pyw
        SCRIPT_DIR = _file_path.parent  # App5/workspace dir
        BASE_DIR = _file_path.parent.parent.parent  # C:\Dev\player (go up: workspace -> App5 -> player)
    elif _file_path.parent.name == 'App5':
        # Launched from App5/foundry_gui.pyw
        SCRIPT_DIR = _file_path.parent  # App5 dir
        BASE_DIR = _file_path.parent.parent  # C:\Dev\player (go up: App5 -> player)
    else:
        # Fallback: assume standard layout
        SCRIPT_DIR = _file_path.parent
        BASE_DIR = SCRIPT_DIR.parent
APP3_DIR = BASE_DIR / "App3"
APP4_DIR = BASE_DIR / "App4"
APP5_DIR = BASE_DIR / "App5"

# Resolve python executable - use python.exe not pythonw.exe for subprocess calls
if sys.executable.endswith('pythonw.exe'):
    PYTHON = os.path.join(os.path.dirname(sys.executable), 'python.exe')
else:
    PYTHON = sys.executable


class FoundryGUI:
    def __init__(self, root):
        self.root = root
        self.root.title("Foundry - Unified Agent Launcher")
        self.root.geometry("700x600")
        self.root.configure(bg="#1e1e1e")

        # Style
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TButton", font=("Segoe UI", 10), padding=8)
        style.configure("TLabel", background="#1e1e1e", foreground="#d4d4d4")
        style.configure("Header.TLabel", font=("Segoe UI", 12, "bold"))

        # Main layout
        main_frame = ttk.Frame(root, padding=15)
        main_frame.pack(fill="both", expand=True)

        # Header
        header = ttk.Label(main_frame, text="Foundry Unified Agent Launcher", style="Header.TLabel")
        header.pack(anchor="w", pady=(0, 15))

        subtitle = ttk.Label(main_frame, text="One click. Auto-routed to the right system.", foreground="#888")
        subtitle.pack(anchor="w", pady=(0, 20))

        # Task input section
        task_frame = ttk.LabelFrame(main_frame, text="Quick Task", padding=10)
        task_frame.pack(fill="x", pady=(0, 15))

        self.task_var = tk.StringVar()
        self.task_entry = ttk.Entry(task_frame, textvariable=self.task_var, font=("Segoe UI", 10), width=60)
        self.task_entry.pack(side="left", fill="x", expand=True, padx=(0, 10))
        self.task_entry.insert(0, "e.g. Create a file called notes.txt with today's date")

        run_btn = ttk.Button(task_frame, text="Run Task", command=self.run_task)
        run_btn.pack(side="right")

        # Quick action buttons
        actions_frame = ttk.LabelFrame(main_frame, text="Quick Actions", padding=10)
        actions_frame.pack(fill="x", pady=(0, 15))

        btn_row1 = ttk.Frame(actions_frame)
        btn_row1.pack(fill="x", pady=(0, 8))

        ttk.Button(btn_row1, text="Self-Test (Full System)", command=self.run_selftest).pack(side="left", fill="x", expand=True, padx=(0, 5))
        ttk.Button(btn_row1, text="Status / Queue", command=self.show_status).pack(side="right", fill="x", expand=True, padx=(5, 0))

        btn_row2 = ttk.Frame(actions_frame)
        btn_row2.pack(fill="x")

        ttk.Button(btn_row2, text="Process Queue", command=self.process_queue).pack(side="left", fill="x", expand=True, padx=(0, 5))
        ttk.Button(btn_row2, text="Interactive REPL", command=self.run_repl).pack(side="right", fill="x", expand=True, padx=(5, 0))

        # System info section
        info_frame = ttk.LabelFrame(main_frame, text="System Info", padding=10)
        info_frame.pack(fill="both", expand=True)

        self.info_text = scrolledtext.ScrolledText(info_frame, height=8, font=("Consolas", 9), bg="#2d2d30", fg="#d4d4d4", insertbackground="#569cd6")
        self.info_text.pack(fill="both", expand=True)
        self.info_text.config(state="disabled")

        # Load system info on startup
        self.load_system_info()

    def run_command(self, cmd, title):
        """Run a command in a background thread and show output."""
        win = tk.Toplevel(self.root)
        win.title(title)
        win.geometry("700x500")
        win.configure(bg="#1e1e1e")

        text = scrolledtext.ScrolledText(win, font=("Consolas", 9), bg="#2d2d30", fg="#d4d4d4", insertbackground="#569cd6")
        text.pack(fill="both", expand=True, padx=10, pady=10)

        close_btn = ttk.Button(win, text="Close", command=win.destroy)
        close_btn.pack(pady=(0, 10))

        def worker():
            try:
                # Verify the script exists before launching
                if len(cmd) > 1 and not os.path.exists(cmd[1]):
                    text.insert("end", f"\n[ERROR] Script not found: {cmd[1]}\n")
                    return
                proc = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    cwd=str(BASE_DIR),
                    shell=False
                )
                for line in iter(proc.stdout.readline, ''):
                    text.insert("end", line)
                    text.see("end")
                proc.wait()
            except Exception as e:
                text.insert("end", f"\n[ERROR] {e}\n")

        threading.Thread(target=worker, daemon=True).start()

    def run_task(self):
        task = self.task_var.get().strip()
        if not task or task.startswith("e.g."):
            messagebox.showwarning("No Task", "Please enter a task first.")
            return
        cmd = [PYTHON, str(APP3_DIR / "supervisor.py"), "--task", task]
        self.run_command(cmd, f"Task: {task[:50]}...")

    def run_selftest(self):
        if messagebox.askyesno("Self-Test", "Run full system self-test? This will test Harness, Conductor, and MCP server."):
            cmd = [PYTHON, str(APP3_DIR / "supervisor.py"), "--selftest"]
            # Actually run all three selftests directly for better output
            def worker():
                win = tk.Toplevel(self.root)
                win.title("Self-Test Results")
                win.geometry("700x500")
                text = scrolledtext.ScrolledText(win, font=("Consolas", 9), bg="#2d2d30", fg="#d4d4d4", insertbackground="#569cd6")
                text.pack(fill="both", expand=True, padx=10, pady=10)

                tests = [
                    ("Harness Self-Test", str(APP5_DIR / "harness.py"), ["--selftest"]),
                    ("Conductor Self-Test", str(APP4_DIR / "conductor.py"), ["--selftest"]),
                    ("MCP Server Self-Test", str(APP5_DIR / "mcp_server.py"), ["--selftest"]),
                ]

                for name, script, args in tests:
                    text.insert("end", f"\n{'='*60}\n{name}\n{'='*60}\n\n")
                    try:
                        if not os.path.exists(script):
                            text.insert("end", f"[ERROR] Script not found: {script}\n")
                            continue
                        proc = subprocess.Popen(
                            [PYTHON, script] + args,
                            stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT,
                            text=True,
                            cwd=str(BASE_DIR)
                        )
                        for line in iter(proc.stdout.readline, ''):
                            text.insert("end", line)
                            text.see("end")
                        proc.wait()
                    except Exception as e:
                        text.insert("end", f"\n[ERROR] {e}\n")

                ttk.Button(win, text="Close", command=win.destroy).pack(pady=(0, 10))

            threading.Thread(target=worker, daemon=True).start()

    def show_status(self):
        cmd = [PYTHON, str(APP3_DIR / "supervisor.py"), "--status"]
        self.run_command(cmd, "System Status")

    def process_queue(self):
        if messagebox.askyesno("Process Queue", "Process all queued tasks now?"):
            cmd = [PYTHON, str(APP3_DIR / "supervisor.py"), "--queue"]
            self.run_command(cmd, "Processing Queue")

    def run_repl(self):
        """Open a simple REPL window."""
        win = tk.Toplevel(self.root)
        win.title("Foundry Interactive REPL")
        win.geometry("700x500")
        win.configure(bg="#1e1e1e")

        text = scrolledtext.ScrolledText(win, font=("Consolas", 9), bg="#2d2d30", fg="#d4d4d4", insertbackground="#569cd6", wrap="word")
        text.pack(fill="both", expand=True, padx=10, pady=(10, 5))

        input_frame = ttk.Frame(win)
        input_frame.pack(fill="x", padx=10, pady=(0, 10))

        entry_var = tk.StringVar()
        entry = ttk.Entry(input_frame, textvariable=entry_var, font=("Segoe UI", 10))
        entry.pack(side="left", fill="x", expand=True)
        entry.focus()

        def send():
            msg = entry.get().strip()
            if not msg:
                return
            entry.delete(0, "end")
            text.insert("end", f"\nYou: {msg}\n\n")
            text.see("end")

            # Run through harness directly (quick mode)
            def worker():
                try:
                    harness_script = str(APP5_DIR / "harness.py")
                    if not os.path.exists(harness_script):
                        text.insert("end", f"\n[ERROR] Harness script not found: {harness_script}\n")
                        return
                    proc = subprocess.Popen(
                        [PYTHON, harness_script, "--task", msg],
                        stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT,
                        text=True,
                        cwd=str(BASE_DIR)
                    )
                    for line in iter(proc.stdout.readline, ''):
                        text.insert("end", line)
                        text.see("end")
                    proc.wait()
                except Exception as e:
                    text.insert("end", f"\n[ERROR] {e}\n")

            threading.Thread(target=worker, daemon=True).start()

        send_btn = ttk.Button(input_frame, text="Send", command=send)
        send_btn.pack(side="right", padx=(5, 0))
        entry.bind("<Return>", lambda e: send())

    def load_system_info(self):
        """Load and display system information."""
        info_lines = []

        # Check LM Studio / server status
        try:
            import urllib.request
            req = urllib.request.Request("http://127.0.0.1:1234/v1/models")
            with urllib.request.urlopen(req, timeout=5) as resp:
                data = json.loads(resp.read().decode())
                models = [m["id"] for m in data.get("data", [])]
                info_lines.append(f"LM Studio Server: RUNNING")
                info_lines.append(f"Loaded Models:")
                for m in models:
                    info_lines.append(f"  - {m}")
        except Exception as e:
            info_lines.append(f"LM Studio Server: NOT RESPONDING (is it running?)")

        # Check config
        try:
            with open(str(APP5_DIR / "harness_config.json")) as f:
                cfg = json.load(f)
            info_lines.append(f"\nConfig:")
            info_lines.append(f"  Endpoint: {cfg.get('endpoint', 'N/A')}")
            info_lines.append(f"  Model: {cfg.get('model', 'auto-detect') or 'auto-detect'}")
            info_lines.append(f"  Max Steps: {cfg.get('max_steps', 24)}")
            info_lines.append(f"  Auto-Approve Shell: {cfg.get('auto_approve_shell', False)}")
        except Exception as e:
            info_lines.append(f"\nConfig Error: {e}")

        # Check workspace
        ws = APP5_DIR / "workspace"
        if ws.exists():
            files = list(ws.rglob("*"))
            file_count = sum(1 for f in files if f.is_file())
            dir_count = sum(1 for d in files if d.is_dir())
            info_lines.append(f"\nWorkspace: {ws}")
            info_lines.append(f"  Files: {file_count}, Directories: {dir_count}")

        # Check memory ledger
        ledger_path = APP5_DIR / "memory" / "ledger.json"
        try:
            with open(ledger_path) as f:
                ledger = json.load(f)
            info_lines.append(f"\nMemory Ledger:")
            info_lines.append(f"  Entries: {len(ledger)}")
            if ledger:
                recent = ledger[-3:]
                for e in reversed(recent):
                    key = e.get("key", "?")[:40]
                    ts = e.get("ts", e.get("timestamp", "?"))
                    info_lines.append(f"  - [{ts}] {key}")
        except Exception as e:
            info_lines.append(f"\nMemory Ledger Error: {e}")

        # Check queue
        queue_dir = APP3_DIR / "queue"
        if queue_dir.exists():
            pending = list(queue_dir.glob("*.json"))
            info_lines.append(f"\nTask Queue:")
            info_lines.append(f"  Pending: {len(pending)}")
        else:
            info_lines.append(f"\nTask Queue: empty")

        self.info_text.config(state="normal")
        self.info_text.delete(1.0, "end")
        self.info_text.insert("end", "\n".join(info_lines))
        self.info_text.config(state="disabled")


if __name__ == "__main__":
    root = tk.Tk()
    app = FoundryGUI(root)

    # Refresh system info every 10 seconds
    def refresh():
        try:
            app.load_system_info()
        except Exception:
            pass
        root.after(10000, refresh)

    root.after(10000, refresh)
    root.mainloop()
