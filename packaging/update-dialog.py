#!/usr/bin/env python3
"""Diálogo de actualización de NeverRed en Linux (Tkinter).

Cuenta qué trae la versión, con las novedades en un campo con scroll, y
tranquiliza: los datos se conservan y la descarga se verifica con firma.

Uso: update-dialog.py <remota> <fichero-notas> <local> <textos>
<textos> es i18n/<idioma>.txt: lo elige y lo pasa update-common.sh (U-51).
Imprime: install | later | skip.
NEVERRED_DIALOG_TIMEOUT_MS autocierra como 'later' (para pruebas).
"""
import os
import sys
import tkinter as tk
from tkinter import scrolledtext


def main():
    with open(sys.argv[4], encoding="utf-8") as f:
        texts = dict(line.rstrip("\n").split("=", 1) for line in f)
    remote = sys.argv[1].lstrip("v")
    with open(sys.argv[2], encoding="utf-8", errors="replace") as f:
        raw = f.read().replace("\r\n", "\n").replace("\r", "\n")
    # Las notas pueden traer el bloque de descarga al final: en la app sobra
    # (el usuario ya la tiene instalada); nos quedamos con las novedades.
    notes = raw.split("## Descargar")[0].strip()[:2000] or texts["update_fallback"]
    local = sys.argv[3].lstrip("v")
    choice = {"v": "later"}
    root = tk.Tk()
    root.title(texts["update_title"])
    head = texts["update_head"].format(remote=remote, local=local)
    tk.Label(root, text=head, font=("", 13, "bold")).pack(padx=16, pady=(14, 2))
    tk.Label(root, text=texts["update_notes"]).pack(anchor="w", padx=16)
    txt = scrolledtext.ScrolledText(root, width=64, height=8, wrap="word")
    txt.insert("1.0", notes)
    txt.configure(state="disabled")
    txt.pack(padx=16, pady=6, fill="both", expand=True)
    tk.Label(root, text=texts["update_safe"],
             fg="#888", font=("", 11), wraplength=480,
             justify="left").pack(anchor="w", padx=16, pady=(0, 8))
    bar = tk.Frame(root)
    bar.pack(pady=(0, 14))

    def pick(v):
        choice["v"] = v
        root.destroy()

    tk.Button(bar, text=texts["skip"],
              command=lambda: pick("skip")).pack(side="left", padx=6)
    tk.Button(bar, text=texts["later"],
              command=lambda: pick("later")).pack(side="left", padx=6)
    tk.Button(bar, text=texts["install"],
              command=lambda: pick("install"), default="active").pack(side="left", padx=6)
    root.bind("<Return>", lambda e: pick("install"))
    root.bind("<Escape>", lambda e: pick("later"))
    try:
        timeout = int(os.environ.get("NEVERRED_DIALOG_TIMEOUT_MS", "0"))
    except ValueError:
        timeout = 0
    if timeout > 0:
        root.after(timeout, lambda: pick("later"))
    root.update_idletasks()
    w, h = root.winfo_width(), root.winfo_height()
    root.geometry("+%d+%d" % ((root.winfo_screenwidth() - w) // 2,
                              (root.winfo_screenheight() - h) // 3))
    root.mainloop()
    print(choice["v"])


main()
