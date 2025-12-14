#!/usr/bin/env python3
# Minimal Tkinter display test. Writes `test_tk.log` and shows a small window for 5s.
import tkinter as tk
import os
import traceback

log_path = os.path.join(os.getcwd(), "test_tk.log")

with open(log_path, "a", encoding="utf-8") as f:
    f.write("--- test_tk.py start ---\n")

try:
    root = tk.Tk()
    root.title("Tk Test")
    root.geometry("320x140")
    tk.Label(root, text="Tkinter test window\nCloses in 5 seconds", font=(None, 12), justify="center").pack(expand=True)
    # Destroy after 5 seconds so test is non-blocking for longer
    root.after(5000, root.destroy)
    with open(log_path, "a", encoding="utf-8") as f:
        f.write("Calling mainloop()\n")
    root.mainloop()
    with open(log_path, "a", encoding="utf-8") as f:
        f.write("mainloop ended normally\n")
except Exception:
    tb = traceback.format_exc()
    with open(log_path, "a", encoding="utf-8") as f:
        f.write("ERROR:\n" + tb + "\n")

with open(log_path, "a", encoding="utf-8") as f:
    f.write("--- test_tk.py end ---\n")
