#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CRC RevEnGui - interfaccia grafica per CRC RevEng (reveng) di Gregory Cook.

Avvio:  doppio clic su "Avvia RevEng GUI.cmd"  oppure  python reveng_gui.pyw

La GUI non reimplementa alcun algoritmo: costruisce la riga di comando,
esegue l'eseguibile reveng e ne interpreta l'output.  Per ogni operazione
mostra il comando equivalente, che si può copiare e usare dal terminale.

Richiede Python 3.8+ con Tkinter (incluso nell'installer di python.org).

Copyright (C) 2026  CRC RevEnGui contributors

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with this program.  If not, see <https://www.gnu.org/licenses/>.
"""

import json
import locale
import os
import queue
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog, messagebox, ttk

APP_TITLE = "CRC RevEnGui"
HERE = os.path.dirname(os.path.abspath(__file__))
IS_WIN = sys.platform.startswith("win")
NO_WINDOW = 0x08000000 if IS_WIN else 0  # CREATE_NO_WINDOW: niente console
ENC = locale.getpreferredencoding(False) or "utf-8"

# Alias dei modelli preset (estratti da preset.c di CRC RevEng 3.0.6).
# reveng -D elenca solo i nomi principali; -m accetta anche questi alias.
ALIASES = {
    "CRC-10/ATM": ["CRC-10", "CRC-10/I-610"],
    "CRC-11/FLEXRAY": ["CRC-11"],
    "CRC-12/DECT": ["X-CRC-12"],
    "CRC-12/UMTS": ["CRC-12/3GPP"],
    "CRC-15/CAN": ["CRC-15"],
    "CRC-16/ARC": ["ARC", "CRC-16", "CRC-16/LHA", "CRC-IBM"],
    "CRC-16/DECT-R": ["R-CRC-16"],
    "CRC-16/DECT-X": ["X-CRC-16"],
    "CRC-16/GENIBUS": ["CRC-16/DARC", "CRC-16/EPC", "CRC-16/EPC-C1G2", "CRC-16/I-CODE"],
    "CRC-16/IBM-3740": ["CRC-16/AUTOSAR", "CRC-16/CCITT-FALSE"],
    "CRC-16/IBM-SDLC": ["CRC-16/ISO-HDLC", "CRC-16/ISO-IEC-14443-3-B", "CRC-16/X-25", "CRC-B", "X-25"],
    "CRC-16/ISO-IEC-14443-3-A": ["CRC-A"],
    "CRC-16/KERMIT": ["CRC-16/BLUETOOTH", "CRC-16/CCITT", "CRC-16/CCITT-TRUE", "CRC-16/V-41-LSB", "CRC-CCITT", "KERMIT"],
    "CRC-16/MAXIM-DOW": ["CRC-16/MAXIM"],
    "CRC-16/MODBUS": ["MODBUS"],
    "CRC-16/PROFIBUS": ["CRC-16/IEC-61158-2"],
    "CRC-16/SPI-FUJITSU": ["CRC-16/AUG-CCITT"],
    "CRC-16/UMTS": ["CRC-16/BUYPASS", "CRC-16/VERIFONE"],
    "CRC-16/XMODEM": ["CRC-16/ACORN", "CRC-16/LTE", "CRC-16/V-41-MSB", "XMODEM", "ZMODEM"],
    "CRC-24/OPENPGP": ["CRC-24"],
    "CRC-32/AIXM": ["CRC-32Q"],
    "CRC-32/BASE91-D": ["CRC-32D"],
    "CRC-32/BZIP2": ["B-CRC-32", "CRC-32/AAL5", "CRC-32/DECT-B"],
    "CRC-32/CKSUM": ["CKSUM", "CRC-32/POSIX"],
    "CRC-32/ISCSI": ["CRC-32/BASE91-C", "CRC-32/CASTAGNOLI", "CRC-32/INTERLAKEN", "CRC-32/NVME", "CRC-32C"],
    "CRC-32/ISO-HDLC": ["CRC-32", "CRC-32/ADCCP", "CRC-32/V-42", "CRC-32/XZ", "PKZIP"],
    "CRC-32/JAMCRC": ["JAMCRC"],
    "CRC-32/XFER": ["XFER"],
    "CRC-4/G-704": ["CRC-4/ITU"],
    "CRC-5/EPC-C1G2": ["CRC-5/EPC"],
    "CRC-5/G-704": ["CRC-5/ITU"],
    "CRC-6/G-704": ["CRC-6/ITU"],
    "CRC-64/ECMA-182": ["CRC-64"],
    "CRC-64/XZ": ["CRC-64/GO-ECMA"],
    "CRC-7/MMC": ["CRC-7"],
    "CRC-8/I-432-1": ["CRC-8/ITU"],
    "CRC-8/MAXIM-DOW": ["CRC-8/MAXIM", "DOW-CRC"],
    "CRC-8/SMBUS": ["CRC-8"],
    "CRC-8/TECH-3250": ["CRC-8/AES", "CRC-8/EBU"],
}

# Valori delle caselle a scelta -> chiave del testo nei file di lingua
NOTATION_KEYS = {"p": "model.notation.normal", "P": "model.notation.reversed",
                 "k": "model.notation.koopman"}
JUSTIFY_KEYS = {"": "calc.justify.auto", "-r": "calc.justify.right", "-t": "calc.justify.left"}
ENDIAN_KEYS = {"": "search.endian.both", "-b": "search.endian.big", "-l": "search.endian.little"}

HEX_DIGITS = frozenset("0123456789abcdefABCDEF")
MODEL_FIELD_RE = re.compile(r'(\w+)=("[^"]*"|\S+)')
PROGRESS_RE = re.compile(r"searching: width=(\d+)\s+poly=0x([0-9a-fA-F]+)\s+refin=(\w+)")
MYNAME_RE = re.compile(r"^.*?reveng(?:\.exe)?: ", re.IGNORECASE)
MSG_SEP_RE = re.compile(r"[\s,:;|._\-]+")
PS_SAFE_RE = re.compile(r"^[A-Za-z0-9_\-./:\\=+%]+$")


class InputError(Exception):
    """Errore nei dati inseriti dall'utente (mostrato senza traceback)."""


# --------------------------------------------------------------- traduzioni
#
# Tutti i testi dell'interfaccia stanno nei file lang/<codice>.json (per
# esempio lang/it.json).  Per aggiungere una lingua basta copiare
# lang/en.json, tradurre i valori e salvarlo con il codice della lingua:
# vedi lang/README.md.  Le chiavi mancanti vengono prese dall'inglese.

LANG_DIR = os.path.join(HERE, "lang")
BASE_LANG = "en"                      # lingua di riferimento: contiene tutte le chiavi
LANG_CODE_RE = re.compile(r"^[A-Za-z]{2,3}(?:[_-][A-Za-z0-9]{2,8})?$")
LANG_MISSING = ("Language files not found in:\n{}\n\n"
                "File di lingua non trovati in:\n{}")


def read_lang_file(code):
    """Legge lang/<code>.json -> dict, oppure None se manca o non è valido."""
    if not LANG_CODE_RE.match(code or ""):
        return None
    try:
        with open(os.path.join(LANG_DIR, code + ".json"), encoding="utf-8-sig") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def available_languages():
    """-> {codice: nome della lingua} per i file presenti in lang/."""
    langs = {}
    try:
        names = sorted(os.listdir(LANG_DIR))
    except OSError:
        return langs
    for name in names:
        if name.lower().endswith(".json"):
            code = name[:-5]
            data = read_lang_file(code)
            if data is not None:
                meta = data.get("_meta") if isinstance(data.get("_meta"), dict) else {}
                langs[code] = str(meta.get("name") or code)
    return langs


def system_languages():
    """Codici di lingua del sistema, dal più al meno preferito (es. 'it-IT')."""
    codes = []
    if IS_WIN:
        try:
            import ctypes
            k32 = ctypes.windll.kernel32
            buf = ctypes.create_unicode_buffer(85)
            if k32.LCIDToLocaleName(k32.GetUserDefaultUILanguage(), buf, 85, 0):
                codes.append(buf.value)
            if k32.GetUserDefaultLocaleName(buf, 85):
                codes.append(buf.value)
        except Exception:
            pass
    for var in ("LC_ALL", "LC_MESSAGES", "LANGUAGE", "LANG"):
        value = os.environ.get(var, "")
        if value and value not in ("C", "POSIX"):
            codes.append(value.split(":")[0].split(".")[0])
    return codes


def pick_language(preferred=None):
    """Sceglie la lingua: richiesta esplicita, poi lingua del sistema, poi inglese."""
    available = available_languages()
    by_lower = {code.lower().replace("-", "_"): code for code in available}
    for wanted in ([preferred] if preferred else []) + system_languages():
        wanted = wanted.lower().replace("-", "_")
        for cand in (wanted, wanted.split("_")[0]):
            if cand in by_lower:
                return by_lower[cand]
    return BASE_LANG


class Translator:
    """Testi dell'interfaccia nella lingua scelta, con ripiego sull'inglese."""

    def __init__(self):
        self.code = None
        self.strings = {}
        self.base = {}

    def load(self, code):
        self.base = read_lang_file(BASE_LANG) or {}
        data = read_lang_file(code)
        if data is None:
            code, data = BASE_LANG, self.base
        self.code, self.strings = code, data

    def get(self, key, **values):
        for table in (self.strings, self.base):
            text = table.get(key)
            if isinstance(text, str):
                try:
                    return text.format(**values) if values else text
                except (KeyError, IndexError, ValueError):
                    continue  # segnaposto sbagliati nella traduzione: usa l'inglese
        return key


T = Translator()


def tr(key, **values):
    """Testo tradotto per la chiave data, con i segnaposto {nome} sostituiti."""
    return T.get(key, **values)


def labels(keys):
    """Testi tradotti di una casella a scelta (dict valore -> chiave)."""
    return [tr(key) for key in keys.values()]


def code_of(keys, label, default=""):
    """Valore corrispondente al testo scelto in una casella a scelta."""
    for code, key in keys.items():
        if tr(key) == label:
            return code
    return default


def settings_path():
    if IS_WIN:
        base = os.environ.get("APPDATA")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base or HERE, "CRC-RevEnGui", "settings.json")


def load_settings():
    try:
        with open(settings_path(), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_settings(settings):
    path = settings_path()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(settings, f, indent=2, ensure_ascii=False)
        return True
    except OSError:
        return False


# --------------------------------------------------------------- utilità

def find_reveng():
    """Cerca l'eseguibile reveng accanto allo script, poi nel PATH."""
    if IS_WIN:
        candidates = [os.path.join(HERE, "reveng.exe"),
                      os.path.join(HERE, "bin", "win32", "reveng.exe")]
    else:
        candidates = [os.path.join(HERE, "reveng"),
                      os.path.join(HERE, "bin", "i386-linux", "reveng"),
                      os.path.join(HERE, "bin", "raspbian", "reveng")]
    for path in candidates:
        if os.path.isfile(path):
            return path
    return shutil.which("reveng") or ""


def run_capture(argv, timeout=15):
    """Esegue un comando breve e restituisce (codice, stdout, stderr)."""
    try:
        p = subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, timeout=timeout,
                           creationflags=NO_WINDOW)
        return p.returncode, p.stdout.decode(ENC, "replace"), p.stderr.decode(ENC, "replace")
    except (OSError, subprocess.SubprocessError) as e:
        return None, "", str(e)


def natural_key(s):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s)]


def clean_err(line):
    """Sostituisce il percorso completo dell'eseguibile con 'reveng'."""
    return MYNAME_RE.sub("reveng: ", line.rstrip(), count=1)


def clean_hex(text):
    """Toglie spazi, '_' e prefissi 0x / $ / & da un valore esadecimale."""
    s = "".join(text.split()).replace("_", "")
    if s[:2].lower() == "0x":
        s = s[2:]
    elif s[:1] in ("$", "&"):
        s = s[1:]
    return s


def opt_hex(text, what):
    """Valore esadecimale facoltativo -> (testo ripulito, intero; 0 se vuoto)."""
    s = clean_hex(text)
    if not s:
        return "", 0
    bad = next((c for c in s if c not in HEX_DIGITS), None)
    if bad is not None:
        raise InputError(tr("error.not_hex", field=what, char=bad))
    return s, int(s, 16)


def normalize_hex_message(line):
    """Ripulisce una riga di messaggio esadecimale (commenti, 0x, separatori)."""
    line = line.split("#", 1)[0]
    line = re.sub(r"0[xX]", "", line)
    return MSG_SEP_RE.sub("", line)


def rev_bits(value, width):
    out = 0
    for _ in range(width):
        out = (out << 1) | (value & 1)
        value >>= 1
    return out


def fmt_hex(value, width):
    return format(value, "0{}x".format(max(1, (width + 3) // 4)))


def poly_to_normal(text, notation, width):
    """Polinomio scritto nella notazione data -> (larghezza, poly normale) o None."""
    s = clean_hex(text)
    if not s or any(c not in HEX_DIGITS for c in s):
        return None
    v = int(s, 16)
    if notation == "p":
        if not width:
            return None
        return width, v & ((1 << width) - 1)
    if notation == "P":                      # la larghezza è data dal n. di cifre
        w = 4 * len(s)
        return w, rev_bits(v, w)
    if v == 0:                               # Koopman
        return None
    w = v.bit_length()
    return w, ((v << 1) | 1) & ((1 << w) - 1)


def normal_to(notation, width, poly):
    """Poly normale -> testo nella notazione data (None se non rappresentabile)."""
    if notation == "p":
        return fmt_hex(poly, width)
    if notation == "P":
        return fmt_hex(rev_bits(poly, width), width) if width % 4 == 0 else None
    return fmt_hex(((1 << width) | poly) >> 1, width)


def parse_model(line):
    """Interpreta una riga 'width=.. poly=.. ... name=..' di reveng."""
    line = line.strip()
    if not line.startswith("width="):
        return None
    d = {k: v.strip('"') for k, v in MODEL_FIELD_RE.findall(line)}
    if d.get("name") == "(none)":
        d["name"] = ""
    try:
        d["_w"] = int(d["width"])
        d["_poly"] = int(d["poly"], 16)
        d["_init"] = int(d["init"], 16)
        d["_xorout"] = int(d["xorout"], 16)
        d["_refin"] = d["refin"] == "true"
        d["_refout"] = d["refout"] == "true"
    except (KeyError, ValueError):
        return None
    d.setdefault("name", "")
    d.setdefault("check", "")
    d.setdefault("residue", "")
    d.setdefault("aliases", [])
    return d


def model_key(width, poly, init, xorout, refin, refout):
    return (width, poly, init, xorout, bool(refin), bool(refout))


def positional(args):
    """Aggiunge '--' se un argomento inizia con '-' (altrimenti sembra un'opzione)."""
    return (["--"] if any(a.startswith("-") for a in args) else []) + list(args)


def ps_quote(arg):
    if PS_SAFE_RE.match(arg) and arg != "--":
        return arg
    return "'" + arg.replace("'", "''") + "'"


def fmt_cmd(argv, short=True):
    """Riga di comando leggibile (short) o eseguibile da terminale."""
    if not argv:
        return ""
    exe, rest = argv[0], list(argv[1:])
    if IS_WIN:
        if short:
            return " ".join(["reveng"] + [ps_quote(a) for a in rest])
        return " ".join(["&", ps_quote(exe)] + [ps_quote(a) for a in rest])  # PowerShell
    return shlex.join(["reveng" if short else exe] + rest)


# ------------------------------------------------------ esecuzione processi

# reveng.exe bufferizza stdout e stderr quando non scrive su una console:
# l'output (compresi i messaggi "searching: ...") arriva solo a fine processo.
# Per questo le ricerche esaustive lunghe vengono divise in tanti processi
# brevi, ciascuno su un intervallo di polinomi (-p ... -q ...), come suggerito
# dal README.  Così si hanno avanzamento reale, arresto e ripresa precisi e
# si possono usare più core in parallelo.
CHUNK_BITS = 25      # blocchi da ~2^24 polinomi dispari: pochi secondi ciascuno
MAX_CHUNKS = 256     # tetto al numero di blocchi per ogni ordine dei bit
CPU_COUNT = os.cpu_count() or 1
DEFAULT_WORKERS = max(1, CPU_COUNT - 1)


def chunk_ranges(lo, hi):
    """Divide l'intervallo di polinomi [lo, hi) in blocchi contigui."""
    span = hi - lo
    n = int(min(MAX_CHUNKS, max(1, span >> CHUNK_BITS)))
    bounds = [lo + span * k // n for k in range(n + 1)]
    return [(bounds[k], bounds[k + 1]) for k in range(n) if bounds[k] < bounds[k + 1]]


def range_args(lo, hi, width):
    """Opzioni -p/-q per cercare in [lo, hi); nessuna se è l'intero spazio."""
    args = []
    if lo > 0:
        # reveng parte comunque dal primo polinomio dispari >= lo: passarlo
        # già dispari evita l'avviso "POLY has no +1 term"
        args += ["-p", fmt_hex(lo | 1, width)]
    if hi < (1 << width):
        args += ["-q", fmt_hex(hi, width)]
    elif lo > 0:
        args += ["-q", "0"]
    return args


def fmt_time(seconds):
    seconds = int(seconds)
    h, rest = divmod(seconds, 3600)
    m, s = divmod(rest, 60)
    return "{}:{:02d}:{:02d}".format(h, m, s) if h else "{}:{:02d}".format(m, s)


class JobRunner:
    """Esegue in background uno o più processi reveng (anche in parallelo).

    Il gestore riceve, nel thread della GUI:
      on_job_done(job, codice, stdout, stderr)  per ogni processo concluso
                                                (codice None = avvio fallito)
      on_batch_done(interrotto)                 a lavoro finito o fermato.
    I processi uccisi da stop() non producono on_job_done.
    """

    def __init__(self, app):
        self.app = app
        self.stopped = False
        self.thread = None
        self._procs = set()
        self._lock = threading.Lock()

    @property
    def busy(self):
        return self.thread is not None and self.thread.is_alive()

    def start(self, jobs, handler, workers=1):
        self.stopped = False
        self.thread = threading.Thread(target=self._run, args=(list(jobs), handler, max(1, workers)),
                                       daemon=True)
        self.thread.start()

    def stop(self):
        with self._lock:
            self.stopped = True
            procs = list(self._procs)
        for p in procs:
            try:
                p.kill()
            except OSError:
                pass

    def _run_one(self, job, h):
        if self.stopped:
            return
        try:
            p = subprocess.Popen(job["argv"], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, creationflags=NO_WINDOW)
        except OSError as e:
            self.app.post(h.on_job_done, job, None, "", tr("error.start_failed", error=e))
            return
        with self._lock:
            self._procs.add(p)
            if self.stopped:
                p.kill()
        try:
            out, err = p.communicate()
        finally:
            with self._lock:
                self._procs.discard(p)
        if self.stopped:
            return
        self.app.post(h.on_job_done, job, p.returncode,
                      out.decode(ENC, "replace"), err.decode(ENC, "replace"))

    def _run(self, jobs, h, workers):
        if workers == 1 or len(jobs) == 1:
            for job in jobs:
                self._run_one(job, h)
        else:
            with ThreadPoolExecutor(max_workers=workers) as pool:
                list(pool.map(lambda job: self._run_one(job, h), jobs))
        self.app.post(h.on_batch_done, self.stopped)


# ------------------------------------------------------------- widget comuni

class MessageInput(ttk.LabelFrame):
    """Elenco di messaggi: esadecimale, testo o file binari."""

    HINTS = {"hex": "input.hint.hex", "text": "input.hint.text", "file": "input.hint.file"}

    def __init__(self, master, app, title, extra_hint=""):
        super().__init__(master, text=title, padding=6)
        self.app = app
        self.extra_hint = extra_hint
        self.mode = tk.StringVar(value="hex")

        top = ttk.Frame(self)
        top.pack(fill="x")
        ttk.Label(top, text=tr("input.format")).pack(side="left")
        for value, label in (("hex", tr("input.hex")), ("text", tr("input.text")),
                             ("file", tr("input.file"))):
            ttk.Radiobutton(top, text=label, value=value, variable=self.mode,
                            command=self._mode_changed).pack(side="left", padx=(8, 0))
        ttk.Button(top, text=tr("common.clear"), command=self.clear).pack(side="right")

        self.hint = ttk.Label(self, style="Hint.TLabel", justify="left")
        self.hint.pack(fill="x", pady=(4, 4))
        self.bind("<Configure>", lambda e: self.hint.configure(wraplength=max(200, e.width - 20)))

        self.body = ttk.Frame(self)
        self.body.pack(fill="both", expand=True)

        # editor di testo
        self.text_frame = ttk.Frame(self.body)
        self.text = tk.Text(self.text_frame, height=6, wrap="none", undo=True, font=app.mono)
        ys = ttk.Scrollbar(self.text_frame, orient="vertical", command=self.text.yview)
        xs = ttk.Scrollbar(self.text_frame, orient="horizontal", command=self.text.xview)
        self.text.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        self.text.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        xs.grid(row=1, column=0, sticky="ew")
        self.text_frame.rowconfigure(0, weight=1)
        self.text_frame.columnconfigure(0, weight=1)
        self.text.bind("<<Modified>>", self._on_modified)

        # elenco file
        self.file_frame = ttk.Frame(self.body)
        self.files = tk.Listbox(self.file_frame, height=6, selectmode="extended", font=app.mono,
                                activestyle="none")
        fs = ttk.Scrollbar(self.file_frame, orient="vertical", command=self.files.yview)
        self.files.configure(yscrollcommand=fs.set)
        self.files.grid(row=0, column=0, sticky="nsew")
        fs.grid(row=0, column=1, sticky="ns")
        fb = ttk.Frame(self.file_frame)
        fb.grid(row=0, column=2, sticky="n", padx=(6, 0))
        ttk.Button(fb, text=tr("input.add_files"), command=self.add_files).pack(fill="x")
        ttk.Button(fb, text=tr("input.remove"), command=self.remove_files).pack(fill="x", pady=(4, 0))
        self.file_frame.rowconfigure(0, weight=1)
        self.file_frame.columnconfigure(0, weight=1)

        self._mode_changed()

    def _mode_changed(self):
        mode = self.mode.get()
        hint = tr(self.HINTS[mode])
        if self.extra_hint:
            hint = self.extra_hint + "\n" + hint
        self.hint.configure(text=hint)
        if mode == "file":
            self.text_frame.pack_forget()
            self.file_frame.pack(fill="both", expand=True)
        else:
            self.file_frame.pack_forget()
            self.text_frame.pack(fill="both", expand=True)
        self.app.schedule_preview()

    def _on_modified(self, _event=None):
        if self.text.edit_modified():
            self.text.edit_modified(False)
            self.app.schedule_preview()

    def set_text(self, text, mode="hex"):
        self.mode.set(mode)
        self._mode_changed()
        self.text.delete("1.0", "end")
        self.text.insert("1.0", text)

    def clear(self):
        if self.mode.get() == "file":
            self.files.delete(0, "end")
            self.app.schedule_preview()
        else:
            self.text.delete("1.0", "end")

    def add_files(self):
        paths = filedialog.askopenfilenames(parent=self, title=tr("input.choose_files"))
        for path in paths:
            self.files.insert("end", os.path.normpath(path))
        self.app.schedule_preview()

    def remove_files(self):
        for i in reversed(self.files.curselection()):
            self.files.delete(i)
        self.app.schedule_preview()

    def collect(self, for_run):
        """-> (flag di input, argomenti, etichette da mostrare nei risultati)."""
        mode = self.mode.get()
        if mode == "file":
            files = list(self.files.get(0, "end"))
            if for_run:
                for path in files:
                    if not os.path.isfile(path):
                        raise InputError(tr("error.file_not_found", path=path))
            return (["-f"] if files else []), files, [os.path.basename(f) for f in files]

        lines = self.text.get("1.0", "end-1c").splitlines()
        if mode == "hex":
            args, labels = [], []
            for n, raw in enumerate(lines, 1):
                h = normalize_hex_message(raw)
                if not h:
                    continue
                bad = next((c for c in h if c not in HEX_DIGITS), None)
                if bad is not None:
                    raise InputError(tr("error.line_not_hex", line=n, char=bad))
                args.append(h)
                labels.append(raw.split("#", 1)[0].strip())
            return [], args, labels

        msgs = [line for line in lines if line.strip()]
        if all(m.isascii() for m in msgs):
            return (["-z"] if msgs else []), msgs, msgs
        # caratteri non ASCII: passati come file temporanei UTF-8 per non
        # dipendere dalla code page della riga di comando di Windows
        if not for_run:
            return ["-f"], ["<file-temp-{}>".format(i + 1) for i in range(len(msgs))], msgs
        return ["-f"], self.app.write_temp_messages([m.encode("utf-8") for m in msgs]), msgs


def make_tree(master, columns, height=8):
    """Treeview con barre di scorrimento. columns = [(id, titolo, larghezza, anchor)]."""
    frame = ttk.Frame(master)
    tree = ttk.Treeview(frame, columns=[c[0] for c in columns], show="headings", height=height)
    for cid, title, width, anchor in columns:
        tree.heading(cid, text=title, anchor=anchor)
        tree.column(cid, width=width, minwidth=30, anchor=anchor, stretch=True)
    ys = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    xs = ttk.Scrollbar(frame, orient="horizontal", command=tree.xview)
    tree.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
    tree.grid(row=0, column=0, sticky="nsew")
    ys.grid(row=0, column=1, sticky="ns")
    xs.grid(row=1, column=0, sticky="ew")
    frame.rowconfigure(0, weight=1)
    frame.columnconfigure(0, weight=1)
    tree.tag_configure("odd", background="#f3f6f9")
    return frame, tree


class ScrollFrame(ttk.Frame):
    """Colonna con barra di scorrimento verticale che compare solo se serve."""

    def __init__(self, master):
        super().__init__(master)
        bg = ttk.Style(self).lookup("TFrame", "background") or None
        self.canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0, background=bg)
        self.vsb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = ttk.Frame(self.canvas)
        self._win = self.canvas.create_window(0, 0, window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self.vsb.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)
        self.inner.bind("<Configure>", self._layout)
        self.canvas.bind("<Configure>", self._layout)
        self.bind_all("<MouseWheel>", self._wheel, add="+")

    def _layout(self, _event=None):
        self.canvas.configure(width=self.inner.winfo_reqwidth(),
                              scrollregion=(0, 0, self.inner.winfo_reqwidth(),
                                            self.inner.winfo_reqheight()))
        self.canvas.itemconfigure(self._win, width=max(self.canvas.winfo_width(),
                                                       self.inner.winfo_reqwidth()))
        if self.inner.winfo_reqheight() > self.canvas.winfo_height() > 1:
            self.vsb.grid(row=0, column=1, sticky="ns")
        else:
            self.vsb.grid_remove()
            self.canvas.yview_moveto(0)

    def _wheel(self, event):
        if self.inner.winfo_reqheight() <= self.canvas.winfo_height():
            return
        w = self.winfo_containing(event.x_root, event.y_root)
        while w is not None and w is not self:
            if isinstance(w, (tk.Text, ttk.Treeview, tk.Listbox, ttk.Spinbox, ttk.Combobox)):
                return
            w = w.master
        if w is self:
            self.canvas.yview_scroll(int(-event.delta / 120) or (-1 if event.delta > 0 else 1), "units")


# --------------------------------------------------------------- modello CRC

class ModelFrame(ttk.LabelFrame):
    """Scelta del preset o dei parametri del modello CRC."""

    def __init__(self, master, app):
        super().__init__(master, text=tr("model.title"), padding=8)
        self.app = app
        self._notation = "p"
        self._info_job = None
        self._dump_gen = 0

        self.preset_var = tk.StringVar()
        self.width_var = tk.StringVar(value="16")
        self.poly_var = tk.StringVar()
        self.notation_var = tk.StringVar(value=tr(NOTATION_KEYS["p"]))
        self.init_var = tk.StringVar()
        self.xorout_var = tk.StringVar()
        self.refin_var = tk.BooleanVar(value=False)
        self.refout_var = tk.BooleanVar(value=False)
        self.nonaug_var = tk.BooleanVar(value=False)
        self.reverse_var = tk.BooleanVar(value=False)

        self.columnconfigure(1, weight=1)
        pad = {"pady": 2}
        r = 0
        ttk.Label(self, text=tr("model.preset")).grid(row=r, column=0, sticky="w", **pad)
        # si può scrivere per filtrare per nome o alias (es. «modbus», «pkzip»)
        self.preset_cb = ttk.Combobox(self, textvariable=self.preset_var, height=24, width=30)
        self.preset_cb.grid(row=r, column=1, columnspan=2, sticky="ew", **pad)
        self.preset_cb.bind("<<ComboboxSelected>>", self._preset_selected)
        self.preset_cb.bind("<Return>", self._preset_selected)
        self.preset_cb.bind("<KeyRelease>", self._preset_filter)
        r += 1
        ttk.Label(self, text=tr("model.width")).grid(row=r, column=0, sticky="w", **pad)
        self.width_sb = ttk.Spinbox(self, from_=1, to=1024, textvariable=self.width_var, width=8)
        self.width_sb.grid(row=r, column=1, sticky="w", **pad)
        self.width_note = ttk.Label(self, text=tr("model.bits"), style="Hint.TLabel")
        self.width_note.grid(row=r, column=2, sticky="w", padx=(6, 0))
        r += 1
        ttk.Label(self, text=tr("model.poly")).grid(row=r, column=0, sticky="w", **pad)
        ttk.Entry(self, textvariable=self.poly_var, font=app.mono, width=18).grid(
            row=r, column=1, sticky="ew", **pad)
        self.notation_cb = ttk.Combobox(self, textvariable=self.notation_var, state="readonly",
                                        values=labels(NOTATION_KEYS), width=20)
        self.notation_cb.grid(row=r, column=2, sticky="ew", padx=(6, 0), **pad)
        self.notation_cb.bind("<<ComboboxSelected>>", self._notation_changed)
        r += 1
        ttk.Label(self, text=tr("model.init")).grid(row=r, column=0, sticky="w", **pad)
        ttk.Entry(self, textvariable=self.init_var, font=app.mono, width=18).grid(
            row=r, column=1, sticky="ew", **pad)
        ttk.Label(self, text=tr("model.init_hint"), style="Hint.TLabel").grid(
            row=r, column=2, sticky="w", padx=(6, 0))
        r += 1
        ttk.Label(self, text=tr("model.xorout")).grid(row=r, column=0, sticky="w", **pad)
        ttk.Entry(self, textvariable=self.xorout_var, font=app.mono, width=18).grid(
            row=r, column=1, sticky="ew", **pad)
        ttk.Label(self, text=tr("model.xorout_hint"), style="Hint.TLabel").grid(
            row=r, column=2, sticky="w", padx=(6, 0))
        r += 1
        checks = ttk.Frame(self)
        checks.grid(row=r, column=0, columnspan=3, sticky="w", pady=(4, 0))
        ttk.Checkbutton(checks, text=tr("model.refin"), variable=self.refin_var).grid(
            row=0, column=0, sticky="w")
        ttk.Checkbutton(checks, text=tr("model.refout"), variable=self.refout_var).grid(
            row=0, column=1, sticky="w", padx=(12, 0))
        ttk.Checkbutton(checks, text=tr("model.nonaug"), variable=self.nonaug_var).grid(
            row=1, column=0, sticky="w")
        ttk.Checkbutton(checks, text=tr("model.reverse"), variable=self.reverse_var).grid(
            row=1, column=1, sticky="w", padx=(12, 0))
        r += 1
        self.equiv_lbl = ttk.Label(self, style="Hint.TLabel", justify="left")
        self.equiv_lbl.grid(row=r, column=0, columnspan=3, sticky="w", pady=(6, 0))
        r += 1
        self.info_lbl = ttk.Label(self, justify="left", wraplength=int(390 * app.scale))
        self.info_lbl.grid(row=r, column=0, columnspan=3, sticky="w", pady=(2, 0))

        for var in (self.width_var, self.poly_var, self.init_var, self.xorout_var,
                    self.refin_var, self.refout_var, self.nonaug_var, self.reverse_var):
            var.trace_add("write", self._changed)

    # -- eventi
    def _changed(self, *_):
        self.app.schedule_preview()
        if self._info_job is not None:
            self.after_cancel(self._info_job)
        self._info_job = self.after(250, self._refresh_info)

    def presets_changed(self):
        self.preset_cb["values"] = [p["name"] for p in self.app.presets]
        self._changed()

    def _preset_filter(self, event):
        if event.keysym in ("Return", "KP_Enter", "Up", "Down", "Escape", "Tab"):
            return
        f = self.preset_var.get().strip().lower()
        names = [p["name"] for p in self.app.presets if f in p["name"].lower()]
        if f:
            names += ["{}  (= {})".format(a, p["name"]) for p in self.app.presets
                      for a in p["aliases"] if f in a.lower() and f not in p["name"].lower()]
        self.preset_cb["values"] = names

    def _preset_selected(self, _event=None):
        name = self.preset_var.get().split("  (=")[0].strip()
        p = self.app.name_lookup.get(name.lower())
        if p is None:
            self.app.set_status(tr("model.preset_not_found", name=name))
            return
        self.preset_cb["values"] = [q["name"] for q in self.app.presets]
        self.load_model(p)

    def _notation_changed(self, _event=None):
        new = code_of(NOTATION_KEYS, self.notation_var.get(), "p")
        old = self._notation
        if new == old:
            return
        width = None
        if old == "p" and self.width_var.get().strip().isdigit():
            width = int(self.width_var.get())
        pv = poly_to_normal(self.poly_var.get(), old, width)
        if pv:
            text = normal_to(new, pv[0], pv[1])
            if text is None:
                messagebox.showwarning(APP_TITLE, tr("model.reversed_needs_4"), parent=self)
                self.notation_var.set(tr(NOTATION_KEYS[old]))
                return
            self._notation = new
            self.poly_var.set(text)
            if new == "p":
                self.width_var.set(str(pv[0]))
        self._notation = new
        self._update_width_state()
        self._changed()

    def _update_width_state(self):
        if self._notation == "p":
            self.width_sb.state(["!disabled"])
            self.width_note.configure(text=tr("model.bits"))
        else:
            self.width_sb.state(["disabled"])
            self.width_note.configure(text=tr("model.bits_from_poly"))

    # -- dati
    def load_model(self, d):
        """Carica un modello (dict di parse_model) nei campi."""
        w = d["_w"]
        self._notation = "p"
        self.notation_var.set(tr(NOTATION_KEYS["p"]))
        self.width_var.set(str(w))
        self.poly_var.set(fmt_hex(d["_poly"], w))
        self.init_var.set(fmt_hex(d["_init"], w))
        self.xorout_var.set(fmt_hex(d["_xorout"], w))
        self.refin_var.set(d["_refin"])
        self.refout_var.set(d["_refout"])
        self.nonaug_var.set(False)
        self.reverse_var.set(False)
        self.preset_var.set(d.get("name", ""))
        self._update_width_state()
        self._changed()

    def normalized(self):
        nt = self._notation
        width = None
        if nt == "p":
            ws = self.width_var.get().strip()
            if not ws.isdigit() or int(ws) < 1:
                raise InputError(tr("model.err.width"))
            width = int(ws)
        if not clean_hex(self.poly_var.get()):
            raise InputError(tr("model.err.need_poly"))
        pv = poly_to_normal(self.poly_var.get(), nt, width)
        if pv is None:
            raise InputError(tr("model.err.bad_poly"))
        w, poly = pv
        mask = (1 << w) - 1
        _, init = opt_hex(self.init_var.get(), tr("field.init"))
        _, xorout = opt_hex(self.xorout_var.get(), tr("field.xorout"))
        return {"width": w, "poly": poly, "init": init & mask, "xorout": xorout & mask,
                "refin": self.refin_var.get(), "refout": self.refout_var.get()}

    def model_args(self):
        """-> (argomenti del modello, parametri normalizzati, preset corrispondente)."""
        norm = self.normalized()
        match = self.app.match_preset(norm)
        if match:
            args = ["-m", match["name"]]
        else:
            poly_text = clean_hex(self.poly_var.get())
            if self._notation == "p":
                args = ["-w", str(norm["width"]), "-p", poly_text]
            else:
                args = ["-" + self._notation, poly_text]
            init_text, _ = opt_hex(self.init_var.get(), tr("field.init"))
            xor_text, _ = opt_hex(self.xorout_var.get(), tr("field.xorout"))
            if init_text:
                args += ["-i", init_text]
            if xor_text:
                args += ["-x", xor_text]
            ri, ro = norm["refin"], norm["refout"]
            if ri and ro:
                args.append("-l")
            elif not ri and not ro:
                args.append("-b")
            elif ri:
                args += ["-l", "-B"]
            else:
                args += ["-b", "-L"]
        if self.nonaug_var.get():
            args.append("-M")
        if self.reverse_var.get():
            args.append("-V")
        return args, norm, match

    def _refresh_info(self):
        self._info_job = None
        try:
            args, norm, match = self.model_args()
        except InputError as e:
            self.equiv_lbl.configure(text="")
            self.info_lbl.configure(text=str(e), style="Warn.TLabel")
            return
        w, poly = norm["width"], norm["poly"]
        if self._notation != "p" and self.width_var.get() != str(w):
            self.width_var.set(str(w))
        rp = normal_to("P", w, poly)
        self.equiv_lbl.configure(text=tr("model.equivalents", normal="0x" + fmt_hex(poly, w),
                                         reversed="0x" + rp if rp else tr("model.na"),
                                         koopman="0x" + normal_to("k", w, poly)))

        try:
            focused = self.focus_get() is self.preset_cb
        except (KeyError, tk.TclError):
            focused = False
        if not focused:
            want = match["name"] if match else ""
            if self.preset_var.get() != want:
                self.preset_var.set(want)

        if match:
            head = tr("model.matched", name=match["name"])
            if match["aliases"]:
                head += "  " + tr("model.aliases", aliases=", ".join(match["aliases"]))
            style = "Ok.TLabel"
        else:
            head, style = tr("model.custom"), "TLabel"
        if self.nonaug_var.get():
            self.info_lbl.configure(text=head + "\n" + tr("model.nonaug_info"), style=style)
            return
        exe = self.app.exe()
        if not os.path.isfile(exe):
            self.info_lbl.configure(text=head, style=style)
            return
        self._dump_gen += 1
        gen = self._dump_gen
        self.app.quick([exe] + args + ["-d"],
                       lambda rc, out, err: self._got_dump(gen, head, style, out, err))

    def _got_dump(self, gen, head, style, out, err):
        if gen != self._dump_gen:
            return
        d = parse_model(out.splitlines()[0]) if out.strip() else None
        if d is None:
            msg = "\n".join(clean_err(l) for l in err.strip().splitlines()) or tr("model.invalid_params")
            self.info_lbl.configure(text=head + "\n" + msg, style="Warn.TLabel")
            return
        text = head
        if self.reverse_var.get():
            text += "\n" + tr("model.reversed_info", poly=d["poly"], init=d["init"], refin=d["refin"],
                               refout=d["refout"], xorout=d["xorout"])
        text += "\ncheck = {}    residue = {}".format(d["check"], d["residue"])
        self.info_lbl.configure(text=text, style=style)


# --------------------------------------------------------------- scheda Calcola

class CalcTab(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master, padding=8)
        self.app = app
        self.runner = JobRunner(app)
        self._ctx = None
        self._error = None
        self._outputs = []

        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)
        scroll = ScrollFrame(self)
        scroll.grid(row=0, column=0, sticky="nsw", padx=(0, 8))
        left = scroll.inner

        self.model = ModelFrame(left, app)
        self.model.pack(fill="x")

        op = ttk.LabelFrame(left, text=tr("calc.operation"), padding=8)
        op.pack(fill="x", pady=(8, 0))
        self.op_var = tk.StringVar(value="c")
        ops = ttk.Frame(op)
        ops.pack(fill="x")
        for col, (code, label) in enumerate((("c", tr("calc.op.crc")), ("v", tr("calc.op.reverse")),
                                             ("e", tr("calc.op.echo")))):
            ttk.Radiobutton(ops, text=label, value=code, variable=self.op_var).grid(
                row=0, column=col, sticky="w", padx=(0, 10))
        self.run_btn = ttk.Button(op, text=tr("calc.run"), style="Run.TButton", command=self.run)
        self.run_btn.pack(fill="x", pady=(8, 0), ipady=3)

        io = ttk.LabelFrame(left, text=tr("calc.io"), padding=8)
        io.pack(fill="x", pady=(8, 0))
        self.a_var = tk.StringVar(value="8")
        self.A_var = tk.StringVar(value=tr("calc.same_as_a"))
        self.just_var = tk.StringVar(value=tr(JUSTIFY_KEYS[""]))
        self.upper_var = tk.BooleanVar(value=False)
        self.space_var = tk.BooleanVar(value=False)
        self.lowfirst_var = tk.BooleanVar(value=False)
        ttk.Label(io, text=tr("io.bits_in")).grid(row=0, column=0, sticky="w", pady=2)
        ttk.Spinbox(io, from_=1, to=32, textvariable=self.a_var, width=6).grid(
            row=0, column=1, sticky="w", pady=2)
        ttk.Label(io, text=tr("calc.bits_out")).grid(row=1, column=0, sticky="w", pady=2)
        ttk.Combobox(io, textvariable=self.A_var, state="readonly", width=10,
                     values=[tr("calc.same_as_a")] + [str(i) for i in range(1, 33)]).grid(
            row=1, column=1, sticky="w", pady=2)
        ttk.Label(io, text=tr("calc.justify")).grid(row=2, column=0, sticky="w", pady=2)
        ttk.Combobox(io, textvariable=self.just_var, state="readonly", width=16,
                     values=labels(JUSTIFY_KEYS)).grid(row=2, column=1, sticky="w", pady=2)
        ttk.Checkbutton(io, text=tr("calc.upper"), variable=self.upper_var).grid(
            row=3, column=0, sticky="w")
        ttk.Checkbutton(io, text=tr("calc.spaces"), variable=self.space_var).grid(
            row=3, column=1, sticky="w")
        ttk.Checkbutton(io, text=tr("calc.lowfirst"), variable=self.lowfirst_var).grid(
            row=4, column=0, columnspan=2, sticky="w")

        right = ttk.PanedWindow(self, orient="vertical")
        right.grid(row=0, column=1, sticky="nsew")
        self.input = MessageInput(right, app, tr("calc.messages"))
        right.add(self.input, weight=1)

        res = ttk.LabelFrame(right, text=tr("calc.results"), padding=6)
        right.add(res, weight=1)
        frame, self.tree = make_tree(res, [("n", "#", 40, "e"), ("msg", tr("calc.col.message"), 320, "w"),
                                           ("crc", tr("calc.col.crc"), 170, "w"),
                                           ("num", tr("calc.col.numeric"), 170, "w")])
        frame.pack(fill="both", expand=True)
        self.tree.bind("<Double-1>", self._copy_row)
        ttk.Label(res, style="Hint.TLabel", justify="left", wraplength=int(640 * app.scale),
                  text=tr("calc.results_hint")).pack(fill="x", pady=(4, 0))
        btns = ttk.Frame(res)
        btns.pack(fill="x", pady=(4, 0))
        ttk.Button(btns, text=tr("calc.copy_crcs"), command=self.copy_crcs).pack(side="left")
        ttk.Button(btns, text=tr("calc.copy_table"), command=self.copy_table).pack(side="left", padx=(6, 0))
        ttk.Button(btns, text=tr("common.clear"), command=self.clear_results).pack(side="left", padx=(6, 0))

        app.watch(self.a_var, self.A_var, self.just_var, self.upper_var, self.space_var,
                  self.lowfirst_var, self.op_var)

    # -- comando
    def io_args(self):
        a = self.a_var.get().strip()
        if not a.isdigit() or not 1 <= int(a) <= 32:
            raise InputError(tr("error.bits_range"))
        args = []
        if a != "8":
            args += ["-a", a]
        if self.A_var.get() != tr("calc.same_as_a"):
            args += ["-A", self.A_var.get()]
        just = code_of(JUSTIFY_KEYS, self.just_var.get())
        if just:
            args.append(just)
        if self.upper_var.get():
            args.append("-X")
        if self.space_var.get():
            args.append("-S")
        if self.lowfirst_var.get():
            args.append("-y")
        return args

    def build_command(self, for_run):
        """-> (argv, contesto per interpretare l'output)."""
        margs, norm, _ = self.model.model_args()
        io = self.io_args()
        flags, args, labels = self.input.collect(for_run)
        if for_run and not args:
            raise InputError(tr("calc.err.no_messages"))
        mode = self.op_var.get()
        argv = [self.app.exe()] + margs + io + flags + ["-" + mode] + positional(args)
        ctx = {"labels": labels, "norm": norm, "mode": mode,
               "reverse": self.model.reverse_var.get(),
               "obits": int(self.A_var.get() if self.A_var.get() != tr("calc.same_as_a") else self.a_var.get()),
               "just": code_of(JUSTIFY_KEYS, self.just_var.get())}
        return argv, ctx

    def preview(self):
        return [self.build_command(False)[0]], ""

    def run(self):
        if self.runner.busy:
            return
        if not self.app.check_exe():
            return
        try:
            argv, self._ctx = self.build_command(True)
        except InputError as e:
            messagebox.showwarning(APP_TITLE, str(e), parent=self)
            return
        self.clear_results()
        self._error = None
        title = {"c": tr("calc.col.crc"), "v": tr("calc.col.crc_reversed"),
                 "e": tr("calc.col.echo")}[self._ctx["mode"]]
        self.tree.heading("crc", text=title)
        self.run_btn.state(["disabled"])
        self.app.log("$ " + fmt_cmd(argv), "cmd")
        self.app.set_status(tr("calc.running"))
        self.runner.start([{"argv": argv}], self)

    def _numeric(self, out):
        """CRC stampato da reveng -> valore intero del registro (se ricavabile)."""
        c = self._ctx
        s = out.strip()
        if c["mode"] != "c" or c["just"] or not s or any(ch not in HEX_DIGITS for ch in s):
            return ""
        w, obits = c["norm"]["width"], c["obits"]
        refout = c["norm"]["refout"] != c["reverse"]
        if not refout:
            return "0x" + s if obits % 4 == 0 else ""
        if obits == 8 and w % 8 == 0 and len(s) == w // 4:
            return "0x" + "".join(reversed([s[i:i + 2] for i in range(0, len(s), 2)]))
        return ""

    # -- eventi del runner
    def on_job_done(self, job, rc, out, err):
        err_lines = [clean_err(l) for l in err.splitlines() if l.strip()]
        for line in err_lines:
            self.app.log(line, "warn" if "warning" in line else "err")
        if rc != 0:
            self._error = err_lines[-1] if err_lines else tr("error.exit_code", code=rc)
            return
        labels = self._ctx["labels"]
        for line in out.splitlines():
            k = len(self._outputs)
            self._outputs.append(line)
            label = labels[k] if k < len(labels) else ""
            self.tree.insert("", "end", values=(k + 1, label, line, self._numeric(line)),
                             tags=("odd",) if k % 2 else ())

    def on_batch_done(self, stopped):
        self.run_btn.state(["!disabled"])
        if self._error:
            self.app.set_status(tr("error.status", message=self._error))
            messagebox.showerror(APP_TITLE, self._error, parent=self)
        else:
            self.app.set_status(tr("calc.results_count", count=len(self._outputs)))

    # -- risultati
    def clear_results(self):
        self._outputs = []
        self.tree.delete(*self.tree.get_children())

    def _copy_row(self, _event=None):
        sel = self.tree.selection()
        if sel:
            value = self.tree.set(sel[0], "crc")
            self.app.copy(value, tr("calc.copied_one", value=value))

    def copy_crcs(self):
        if self._outputs:
            self.app.copy("\n".join(self._outputs), tr("calc.copied_all"))

    def copy_table(self):
        rows = ["\t".join(["#", tr("calc.col.message"), self.tree.heading("crc")["text"],
                           tr("calc.col.numeric")])]
        for iid in self.tree.get_children():
            rows.append("\t".join(str(v) for v in self.tree.item(iid)["values"]))
        if len(rows) > 1:
            self.app.copy("\n".join(rows), tr("calc.copied_table"))


# --------------------------------------------------------------- scheda Cerca

class SearchTab(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master, padding=8)
        self.app = app
        self.runner = JobRunner(app)
        self.batches = []
        self.batch_idx = 0
        self.resume_batches = None
        self.found = []
        self._found_lines = set()
        self._found_in_batch = 0
        self._seen = set()
        self._done = set()
        self._error = None
        self._active = False
        self._batch_t0 = 0.0
        self._run_t0 = 0.0
        self._workers_now = 1

        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)
        scroll = ScrollFrame(self)
        scroll.grid(row=0, column=0, sticky="nsw", padx=(0, 8))
        left = scroll.inner

        known = ttk.LabelFrame(left, text=tr("search.known"), padding=8)
        known.pack(fill="x")
        self.w_var = tk.StringVar(value="16")
        self.poly_var = tk.StringVar()
        self.init_var = tk.StringVar()
        self.xor_var = tk.StringVar()
        self.endian_var = tk.StringVar(value=tr(ENDIAN_KEYS[""]))
        self.a_var = tk.StringVar(value="8")
        r = 0
        ttk.Label(known, text=tr("search.width")).grid(row=r, column=0, sticky="w", pady=2)
        ttk.Spinbox(known, from_=1, to=1024, textvariable=self.w_var, width=8).grid(
            row=r, column=1, sticky="w", pady=2)
        ttk.Label(known, text=tr("search.width_hint"), style="Hint.TLabel").grid(
            row=r, column=2, sticky="w", padx=(6, 0))
        for label, var in ((tr("search.poly"), self.poly_var), (tr("search.init"), self.init_var),
                           (tr("search.xorout"), self.xor_var)):
            r += 1
            ttk.Label(known, text=label).grid(row=r, column=0, sticky="w", pady=2)
            e = ttk.Entry(known, textvariable=var, font=app.mono, width=18)
            e.grid(row=r, column=1, sticky="ew", pady=2)
            if var is self.poly_var:
                self.poly_entry = e
            ttk.Label(known, text=tr("search.if_known"), style="Hint.TLabel").grid(row=r, column=2, sticky="w",
                                                                       padx=(6, 0))
        r += 1
        ttk.Label(known, text=tr("search.endian")).grid(row=r, column=0, sticky="w", pady=2)
        ttk.Combobox(known, textvariable=self.endian_var, state="readonly", width=26,
                     values=labels(ENDIAN_KEYS)).grid(row=r, column=1, columnspan=2,
                                                             sticky="w", pady=2)
        r += 1
        ttk.Label(known, text=tr("io.bits_in")).grid(row=r, column=0, sticky="w", pady=2)
        ttk.Spinbox(known, from_=1, to=32, textvariable=self.a_var, width=8).grid(
            row=r, column=1, sticky="w", pady=2)

        opts = ttk.LabelFrame(left, text=tr("search.options"), padding=8)
        opts.pack(fill="x", pady=(8, 0))
        self.skip1_var = tk.BooleanVar(value=False)
        self.skipF_var = tk.BooleanVar(value=False)
        self.skipG_var = tk.BooleanVar(value=False)
        self.range_var = tk.BooleanVar(value=False)
        self.rstart_var = tk.StringVar()
        self.rend_var = tk.StringVar()
        self.workers_var = tk.StringVar(value=str(DEFAULT_WORKERS))
        ttk.Checkbutton(opts, text=tr("search.skip1"),
                        variable=self.skip1_var).pack(anchor="w")
        ttk.Checkbutton(opts, text=tr("search.skipF"),
                        variable=self.skipF_var).pack(anchor="w")
        ttk.Checkbutton(opts, text=tr("search.skipG"),
                        variable=self.skipG_var).pack(anchor="w")
        ttk.Checkbutton(opts, text=tr("search.range"), variable=self.range_var,
                        command=self._range_toggled).pack(anchor="w", pady=(6, 0))
        rf = ttk.Frame(opts)
        rf.pack(anchor="w", padx=(22, 0))
        ttk.Label(rf, text=tr("search.range_from")).grid(row=0, column=0)
        self.rstart_entry = ttk.Entry(rf, textvariable=self.rstart_var, font=app.mono, width=12)
        self.rstart_entry.grid(row=0, column=1, padx=4)
        ttk.Label(rf, text=tr("search.range_to")).grid(row=0, column=2)
        self.rend_entry = ttk.Entry(rf, textvariable=self.rend_var, font=app.mono, width=12)
        self.rend_entry.grid(row=0, column=3, padx=4)
        ttk.Label(opts, text=tr("search.range_hint"), style="Hint.TLabel").pack(
            anchor="w", padx=(22, 0))
        wf = ttk.Frame(opts)
        wf.pack(anchor="w", pady=(6, 0))
        ttk.Label(wf, text=tr("search.workers")).pack(side="left")
        ttk.Spinbox(wf, from_=1, to=max(1, CPU_COUNT), textvariable=self.workers_var, width=5).pack(
            side="left", padx=6)
        ttk.Label(wf, text=tr("search.cpu", count=CPU_COUNT), style="Hint.TLabel").pack(side="left")

        act = ttk.Frame(left)
        act.pack(fill="x", pady=(10, 0))
        self.start_btn = ttk.Button(act, text=tr("search.start"), style="Run.TButton",
                                    command=self.run)
        self.start_btn.pack(fill="x", ipady=3)
        row = ttk.Frame(act)
        row.pack(fill="x", pady=(6, 0))
        self.stop_btn = ttk.Button(row, text=tr("search.stop"), command=self.stop)
        self.stop_btn.pack(side="left", fill="x", expand=True)
        self.resume_btn = ttk.Button(row, text=tr("search.resume"), command=lambda: self.run(resume=True))
        self.resume_btn.pack(side="left", fill="x", expand=True, padx=(6, 0))
        self.stop_btn.state(["disabled"])
        self.resume_btn.state(["disabled"])
        self.progress = ttk.Progressbar(act, mode="determinate", maximum=100)
        self.progress.pack(fill="x", pady=(8, 0))
        self.progress_lbl = ttk.Label(act, text="", justify="left", wraplength=int(330 * app.scale))
        self.progress_lbl.pack(fill="x", pady=(4, 0))
        ttk.Button(act, text=tr("search.example"), command=self.load_example).pack(anchor="w", pady=(10, 0))

        right = ttk.PanedWindow(self, orient="vertical")
        right.grid(row=0, column=1, sticky="nsew")
        self.input = MessageInput(
            right, app, tr("search.codewords"), extra_hint=tr("search.codewords_hint"))
        right.add(self.input, weight=1)

        res = ttk.LabelFrame(right, text=tr("search.found"), padding=6)
        right.add(res, weight=1)
        frame, self.tree = make_tree(res, [
            ("name", tr("col.name"), 130, "w"), ("width", tr("col.width"), 40, "e"), ("poly", "Poly", 95, "w"),
            ("init", "Init", 95, "w"), ("refin", "RefIn", 50, "center"),
            ("refout", "RefOut", 55, "center"), ("xorout", "XorOut", 95, "w"),
            ("check", "Check", 95, "w"), ("residue", "Residue", 95, "w")])
        frame.pack(fill="both", expand=True)
        self.tree.bind("<Double-1>", lambda e: self.use_selected())
        btns = ttk.Frame(res)
        btns.pack(fill="x", pady=(4, 0))
        ttk.Button(btns, text=tr("common.use_in_calc"), command=self.use_selected).pack(side="left")
        ttk.Button(btns, text=tr("search.copy_results"), command=self.copy_results).pack(side="left", padx=(6, 0))

        app.watch(self.w_var, self.poly_var, self.init_var, self.xor_var, self.endian_var,
                  self.a_var, self.skip1_var, self.skipF_var, self.skipG_var, self.range_var,
                  self.rstart_var, self.rend_var, self.workers_var)
        self._range_toggled()

    def _range_toggled(self):
        on = self.range_var.get()
        for e in (self.rstart_entry, self.rend_entry):
            e.state(["!disabled"] if on else ["disabled"])
        # con l'intervallo attivo -p indica l'inizio del range, non un poly noto
        self.poly_entry.state(["disabled"] if on else ["!disabled"])

    def load_example(self):
        """Esempio dal README: 4 codeword CRC-16/USB (little-endian)."""
        self.w_var.set("16")
        for var in (self.poly_var, self.init_var, self.xor_var):
            var.set("")
        self.endian_var.set(tr(ENDIAN_KEYS[""]))
        self.a_var.set("8")
        self.input.set_text("31816b\n32c16a\n31326a0a\n313233343536373839 c8b4\n")
        self.app.set_status(tr("search.example_loaded"))

    def workers(self):
        w = self.workers_var.get().strip()
        return min(64, max(1, int(w))) if w.isdigit() else DEFAULT_WORKERS

    # -- piano di ricerca
    def build_plan(self, for_run):
        """-> dict con 'batches' (passi da eseguire in ordine), 'display'
        (comandi equivalenti a processo singolo) e 'note'."""
        exe = self.app.exe()
        w = self.w_var.get().strip()
        if not w.isdigit() or int(w) < 1:
            raise InputError(tr("search.err.width"))
        width = int(w)
        a = self.a_var.get().strip()
        if not a.isdigit() or not 1 <= int(a) <= 32:
            raise InputError(tr("error.bits_range"))
        use_range = self.range_var.get()
        poly, _ = opt_hex(self.poly_var.get(), tr("field.poly"))
        init, _ = opt_hex(self.init_var.get(), tr("field.init"))
        xorout, _ = opt_hex(self.xor_var.get(), tr("field.xorout"))
        _, rstart = opt_hex(self.rstart_var.get(), tr("field.range_start"))
        _, rend = opt_hex(self.rend_var.get(), tr("field.range_end"))

        base = [exe, "-w", w]
        known_poly = bool(poly) and not use_range
        if known_poly:
            base += ["-p", poly]
        if init:
            base += ["-i", init]
        if xorout:
            base += ["-x", xorout]
        if a != "8":
            base += ["-a", a]
        if self.skip1_var.get():
            base.append("-1")
        flags, args, _ = self.input.collect(for_run)
        if for_run and not args:
            raise InputError(tr("search.err.no_codewords"))
        tail = flags + ["-s"] + positional(args)
        endian = code_of(ENDIAN_KEYS, self.endian_var.get())
        e_args = [endian] if endian else []
        skipF, skipG = self.skipF_var.get(), self.skipG_var.get()

        if known_poly:
            # con il polinomio noto la ricerca è immediata: un solo comando
            argv = base + e_args + (["-F"] if skipF else []) + tail
            return {"batches": [{"label": tr("search.step.known_poly"), "kind": "single",
                                 "jobs": [{"argv": argv, "i": 0}]}],
                    "display": [argv], "note": ""}

        # Senza polinomio: prima i preset (come fa reveng), poi la ricerca
        # esaustiva divisa in blocchi per ciascun ordine dei bit.
        batches, display, note = [], [], ""
        if not skipF:
            argv = base + e_args + ["-G"] + tail
            batches.append({"label": tr("search.step.presets"), "kind": "preset",
                            "stop_on_result": True, "jobs": [{"argv": argv, "i": 0}]})
            display.append(argv)
        if not skipG:
            full = 1 << width
            lo = rstart if use_range else 0
            hi = min(rend if (use_range and rend) else full, full)
            if lo >= hi:
                raise InputError(tr("search.err.empty_range"))
            ranges = chunk_ranges(lo, hi)
            jobs = []
            for e in ([endian] if endian else ["-b", "-l"]):
                display.append(base + [e, "-F"] + range_args(lo, hi, width) + tail)
                for c_lo, c_hi in ranges:
                    jobs.append({"argv": base + [e, "-F"] + range_args(c_lo, c_hi, width) + tail,
                                 "i": len(jobs), "endian": e, "lo": c_lo, "hi": c_hi})
            batches.append({"label": tr("search.step.brute"), "kind": "brute", "jobs": jobs,
                            "base": base, "tail": tail, "width": width})
            if len(ranges) > 1:
                note = tr("search.note_chunks", chunks=len(jobs), workers=self.workers())
        if not batches:
            raise InputError(tr("search.err.nothing"))
        return {"batches": batches, "display": display, "note": note}

    def preview(self):
        plan = self.build_plan(False)
        return plan["display"], plan["note"]

    # -- esecuzione
    def run(self, resume=False):
        if self.runner.busy or self._active:
            return
        if not self.app.check_exe():
            return
        if resume:
            batches = self.resume_batches
            if not batches:
                return
        else:
            try:
                batches = self.build_plan(True)["batches"]
            except InputError as e:
                messagebox.showwarning(APP_TITLE, str(e), parent=self)
                return
            self.found = []
            self._found_lines = set()
            self.tree.delete(*self.tree.get_children())
        self.batches = batches
        self.batch_idx = 0
        self.resume_batches = None
        self._seen = set()
        self._error = None
        self._active = True
        self._run_t0 = time.time()
        self.start_btn.state(["disabled"])
        self.resume_btn.state(["disabled"])
        self.stop_btn.state(["!disabled"])
        self._start_batch()
        self._tick()

    def _start_batch(self):
        b = self.batches[self.batch_idx]
        jobs = b["jobs"]
        self._done = set()
        self._found_in_batch = 0
        self._workers_now = min(self.workers(), len(jobs)) if b["kind"] == "brute" else 1
        label = "[{}/{}] {}".format(self.batch_idx + 1, len(self.batches), b["label"])
        if len(jobs) > 1:
            label += " — " + tr("search.log.blocks", chunks=len(jobs), workers=self._workers_now)
        self.app.log(label, "info")
        self.app.log("$ " + fmt_cmd(jobs[0]["argv"]), "cmd")
        if len(jobs) > 1:
            self.app.log("  …\n$ " + fmt_cmd(jobs[-1]["argv"]), "cmd")
        self.app.set_status(tr("search.running", label=b["label"]))
        self._batch_t0 = time.time()
        if len(jobs) > 1:
            self.progress.stop()
            self.progress.configure(mode="determinate", value=0)
        else:
            self.progress.configure(mode="indeterminate")
            self.progress.start(15)
        self._update_progress()
        self.runner.start(jobs, self, self._workers_now)

    def _update_progress(self):
        b = self.batches[self.batch_idx]
        n, d = len(b["jobs"]), len(self._done)
        elapsed = time.time() - self._batch_t0
        text = tr("search.progress.step", index=self.batch_idx + 1, total=len(self.batches),
                  label=b["label"])
        if n > 1:
            pct = 100.0 * d / n
            self.progress.configure(value=pct)
            text += "\n" + tr("search.progress.blocks", done=d, total=n, percent="{:.0f}".format(pct),
                               workers=self._workers_now, elapsed=fmt_time(elapsed))
            if d:
                text += " · " + tr("search.progress.remaining", time=fmt_time(elapsed / d * (n - d)))
        else:
            text += "\n" + tr("search.progress.running", elapsed=fmt_time(elapsed))
        if self.found:
            text += "\n" + tr("search.progress.found", count=len(self.found))
        self.progress_lbl.configure(text=text)

    def _tick(self):
        if self._active:
            self._update_progress()
            self.after(1000, self._tick)

    def stop(self):
        if self._active and self.runner.busy:
            self.progress_lbl.configure(text=tr("search.stopping"))
            self.runner.stop()

    def on_job_done(self, job, rc, out, err):
        err_lines = [clean_err(l) for l in err.splitlines() if l.strip()]
        for line in err_lines:
            if PROGRESS_RE.search(line) or "no models found" in line or line in self._seen:
                continue
            self._seen.add(line)
            self.app.log(line, "warn" if "warning" in line else "err")
        if rc is None or (rc != 0 and "no models found" not in err):
            if self._error is None:
                real = [l for l in err_lines if not PROGRESS_RE.search(l)]
                self._error = real[-1] if real else tr("error.exit_code", code=rc)
                self.runner.stop()
            return
        for line in out.splitlines():
            d = parse_model(line)
            if d is None:
                if line.strip():
                    self.app.log(line)
                continue
            if line.strip() not in self._found_lines:
                self._found_lines.add(line.strip())
                self._add_result(d, line)
        self._done.add(job["i"])
        self._update_progress()

    def _add_result(self, d, line):
        self.found.append(d)
        self._found_in_batch += 1
        k = len(self.found) - 1
        self.tree.insert("", "end", iid=str(k), tags=("odd",) if k % 2 else (), values=(
            d["name"] or tr("search.unknown_name"), d["width"], d["poly"], d["init"], d["refin"],
            d["refout"], d["xorout"], d["check"], d["residue"]))
        self.app.log(tr("search.log.found", line=line.strip()), "ok")

    def on_batch_done(self, stopped):
        b = self.batches[self.batch_idx]
        if self._error:
            self._finish("error")
        elif stopped:
            if b["kind"] == "brute":
                left = [dict(j, i=k) for k, j in
                        enumerate(j for j in b["jobs"] if j["i"] not in self._done)]
                self.resume_batches = [dict(b, jobs=left)] + self.batches[self.batch_idx + 1:]
            else:
                self.resume_batches = self.batches[self.batch_idx:]
            self._finish("stopped")
        elif b.get("stop_on_result") and self._found_in_batch:
            self._finish("done")
        elif self.batch_idx + 1 < len(self.batches):
            self.batch_idx += 1
            self._start_batch()
        else:
            self._finish("done")

    def _resume_commands(self):
        """Comandi da terminale equivalenti alla ripresa (un processo per ordine dei bit)."""
        cmds = []
        for b in self.resume_batches or []:
            if b["kind"] != "brute":
                cmds += [j["argv"] for j in b["jobs"]]
                continue
            for e in ("-b", "-l"):
                js = [j for j in b["jobs"] if j["endian"] == e]
                if js:
                    lo, hi = min(j["lo"] for j in js), max(j["hi"] for j in js)
                    cmds.append(b["base"] + [e, "-F"] + range_args(lo, hi, b["width"]) + b["tail"])
        return cmds

    def _finish(self, outcome):
        self._active = False
        self.progress.stop()
        self.progress.configure(mode="determinate")
        self.start_btn.state(["!disabled"])
        self.stop_btn.state(["disabled"])
        n = len(self.found)
        if outcome == "error":
            self.progress.configure(value=0)
            self.progress_lbl.configure(text=tr("error.status", message=self._error))
            self.app.log(self._error, "err")
            self.app.set_status(tr("error.status", message=self._error))
            messagebox.showerror(APP_TITLE, self._error, parent=self)
            return
        if outcome == "stopped":
            self.resume_btn.state(["!disabled"])
            self.app.log(tr("search.interrupted_log"), "warn")
            for argv in self._resume_commands():
                self.app.log("  " + fmt_cmd(argv), "cmd")
            text = tr("search.interrupted", count=n)
            self.progress_lbl.configure(text=text)
            self.app.set_status(text)
            return
        self.progress.configure(value=100)
        if n:
            text = tr("search.found_many", count=n) if n > 1 else tr("search.found_one")
            text += " " + tr("search.double_click")
        else:
            text = tr("search.none_found")
        text += " " + tr("search.elapsed", time=fmt_time(time.time() - self._run_t0))
        self.progress_lbl.configure(text=text)
        self.app.log(text, "ok" if n else "warn")
        self.app.set_status(text)

    def use_selected(self):
        sel = self.tree.selection()
        if not sel:
            if len(self.found) == 1:
                sel = ("0",)
            else:
                self.app.set_status(tr("search.select_model"))
                return
        d = self.found[int(sel[0])]
        self.app.calc.model.load_model(d)
        self.app.calc.a_var.set(self.a_var.get())
        self.app.nb.select(self.app.calc)
        self.app.set_status(tr("search.loaded_in_calc"))

    def copy_results(self):
        if self.found:
            lines = [" ".join("{}={}".format(k, d[k]) for k in
                              ("width", "poly", "init", "refin", "refout", "xorout", "check", "residue"))
                     + " name=" + ('"{}"'.format(d["name"]) if d["name"] else "(none)")
                     for d in self.found]
            self.app.copy("\n".join(lines), tr("search.results_copied"))


# --------------------------------------------------------------- scheda Catalogo

class CatalogTab(ttk.Frame):
    # titoli che iniziano con "col." sono chiavi di traduzione
    COLUMNS = [("name", "col.name", 190, "w"), ("aliases", "col.aliases", 200, "w"),
               ("width", "col.width", 45, "e"),
               ("poly", "Poly", 140, "w"), ("init", "Init", 140, "w"), ("refin", "RefIn", 55, "center"),
               ("refout", "RefOut", 60, "center"), ("xorout", "XorOut", 140, "w"),
               ("check", "Check", 140, "w"), ("residue", "Residue", 140, "w")]

    def __init__(self, master, app):
        super().__init__(master, padding=8)
        self.app = app
        self.filter_var = tk.StringVar()
        self.wfilter_var = tk.StringVar(value=tr("catalog.all"))
        self.sort_col, self.sort_rev = "width", False

        top = ttk.Frame(self)
        top.pack(fill="x")
        ttk.Label(top, text=tr("catalog.search")).pack(side="left")
        ent = ttk.Entry(top, textvariable=self.filter_var, width=30)
        ent.pack(side="left", padx=(6, 12))
        ttk.Label(top, text=tr("catalog.width")).pack(side="left")
        self.width_cb = ttk.Combobox(top, textvariable=self.wfilter_var, state="readonly", width=8)
        self.width_cb.pack(side="left", padx=(6, 12))
        self.count_lbl = ttk.Label(top, style="Hint.TLabel")
        self.count_lbl.pack(side="left")
        ttk.Button(top, text=tr("catalog.copy_row"), command=self.copy_row).pack(side="right")
        ttk.Button(top, text=tr("common.use_in_calc"), command=self.use_selected).pack(side="right", padx=(0, 6))

        columns = [(cid, tr(title) if title.startswith("col.") else title, width, anchor)
                   for cid, title, width, anchor in self.COLUMNS]
        frame, self.tree = make_tree(self, columns, height=20)
        frame.pack(fill="both", expand=True, pady=(8, 0))
        for cid, title, _, _ in columns:
            self.tree.heading(cid, text=title, command=lambda c=cid: self._sort_by(c))
        self.tree.bind("<Double-1>", lambda e: self.use_selected())
        ttk.Label(self, style="Hint.TLabel",
                  text=tr("catalog.hint")).pack(
            fill="x", pady=(6, 0))

        self.filter_var.trace_add("write", lambda *a: self._fill())
        self.wfilter_var.trace_add("write", lambda *a: self._fill())

    def refresh(self):
        widths = sorted({p["_w"] for p in self.app.presets})
        self.width_cb["values"] = [tr("catalog.all")] + [str(w) for w in widths]
        self._fill()

    def _sort_by(self, col):
        if self.sort_col == col:
            self.sort_rev = not self.sort_rev
        else:
            self.sort_col, self.sort_rev = col, False
        self._fill()

    def _sort_key(self, p):
        c = self.sort_col
        if c == "name":
            return natural_key(p["name"])
        if c == "aliases":
            return natural_key(", ".join(p["aliases"]))
        if c == "width":
            return (p["_w"], natural_key(p["name"]))
        if c in ("refin", "refout"):
            return (p[c], p["_w"])
        try:
            return (int(p[c], 16), p["_w"])
        except ValueError:
            return (0, p["_w"])

    def _fill(self):
        f = self.filter_var.get().strip().lower()
        wf = self.wfilter_var.get()
        rows = []
        for p in self.app.presets:
            if wf not in ("", tr("catalog.all")) and str(p["_w"]) != wf:
                continue
            if f and not (f in p["name"].lower() or any(f in a.lower() for a in p["aliases"])
                          or f in p["poly"].lower()):
                continue
            rows.append(p)
        rows.sort(key=self._sort_key, reverse=self.sort_rev)
        self.tree.delete(*self.tree.get_children())
        for k, p in enumerate(rows):
            self.tree.insert("", "end", iid=p["name"], tags=("odd",) if k % 2 else (), values=(
                p["name"], ", ".join(p["aliases"]), p["width"], p["poly"], p["init"], p["refin"],
                p["refout"], p["xorout"], p["check"], p["residue"]))
        self.count_lbl.configure(text=tr("catalog.count", shown=len(rows), total=len(self.app.presets)))

    def _selected(self):
        sel = self.tree.selection()
        return self.app.name_lookup.get(sel[0].lower()) if sel else None

    def use_selected(self):
        p = self._selected()
        if p is None:
            self.app.set_status(tr("catalog.select"))
            return
        self.app.calc.model.load_model(p)
        self.app.nb.select(self.app.calc)
        self.app.set_status(tr("catalog.loaded", name=p["name"]))

    def copy_row(self):
        p = self._selected()
        if p is not None:
            line = ("width={width}  poly={poly}  init={init}  refin={refin}  refout={refout}  "
                    "xorout={xorout}  check={check}  residue={residue}  name=\"{name}\"").format(**p)
            self.app.copy(line, tr("catalog.copied", name=p["name"]))

    def preview(self):
        return [[self.app.exe(), "-D"]], ""

    def run(self):
        self.app.reload_exe()


# --------------------------------------------------------------- applicazione

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        if T.code is None:
            T.load(pick_language(load_settings().get("lang")))
        self.title(APP_TITLE)
        self.q = queue.Queue()
        self.presets = []
        self.preset_by_key = {}
        self.name_lookup = {}
        self._tempdir = None
        self._preview_job = None
        self._exe_job = None
        self.exe_var = tk.StringVar(value=find_reveng())
        self.status_var = tk.StringVar(value=tr("status.ready"))

        icon = os.path.join(HERE, "reveng.ico")
        if IS_WIN and os.path.isfile(icon):
            try:
                self.iconbitmap(default=icon)
            except tk.TclError:
                pass
        self._setup_style()
        self._build()

        self.exe_var.trace_add("write", self._exe_changed)
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.bind_all("<F5>", lambda e: self.run_current())
        self.bind_all("<Escape>", lambda e: self.search.stop())
        self.after(30, self._poll)
        self.reload_exe()
        self.calc.model.load_model(parse_model(
            'width=32  poly=0x04c11db7  init=0xffffffff  refin=true  refout=true  xorout=0xffffffff  '
            'check=0xcbf43926  residue=0xdebb20e3  name="CRC-32/ISO-HDLC"'))
        self.calc.input.set_text("313233343536373839\n")

    # -- aspetto
    def _setup_style(self):
        self.scale = max(1.0, self.winfo_fpixels("1i") / 96.0)
        st = ttk.Style(self)
        if not IS_WIN and "clam" in st.theme_names():
            st.theme_use("clam")
        base = tkfont.nametofont("TkDefaultFont")
        if IS_WIN:
            self.mono = tkfont.Font(self, family="Consolas", size=10)
        else:
            self.mono = tkfont.nametofont("TkFixedFont").copy()
        self.bold = base.copy()
        self.bold.configure(weight="bold")
        rowh = max(base.metrics("linespace"), self.mono.metrics("linespace")) + int(6 * self.scale)
        st.configure("Treeview", rowheight=rowh, font=self.mono)
        st.configure("Run.TButton", font=self.bold)
        st.configure("Hint.TLabel", foreground="#5f6b7a")
        st.configure("Ok.TLabel", foreground="#1a7f37")
        st.configure("Warn.TLabel", foreground="#b35900")

        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        w = min(int(1260 * self.scale), sw - 40)
        h = min(int(900 * self.scale), sh - 80)
        self.geometry("{}x{}+{}+{}".format(w, h, max(0, (sw - w) // 2), max(0, (sh - h) // 3)))
        self.minsize(min(int(960 * self.scale), sw - 40), min(int(640 * self.scale), sh - 80))

    def _build(self):
        status = ttk.Label(self, textvariable=self.status_var, anchor="w", padding=(10, 3),
                           relief="sunken")
        status.pack(side="bottom", fill="x")

        top = ttk.Frame(self, padding=(8, 8, 8, 0))
        top.pack(fill="x")
        ttk.Label(top, text=tr("top.exe")).pack(side="left")
        ttk.Entry(top, textvariable=self.exe_var).pack(side="left", fill="x", expand=True, padx=6)
        ttk.Button(top, text=tr("top.browse"), command=self.browse_exe).pack(side="left")
        self.version_lbl = ttk.Label(top, style="Hint.TLabel")
        self.version_lbl.pack(side="left", padx=(10, 0))
        self.languages = available_languages()
        if self.languages:
            self.lang_var = tk.StringVar(value=self.languages.get(T.code, T.code))
            lang_cb = ttk.Combobox(top, textvariable=self.lang_var, state="readonly", width=12,
                                   values=sorted(self.languages.values(), key=str.lower))
            lang_cb.pack(side="right")
            lang_cb.bind("<<ComboboxSelected>>", self._language_selected)
            ttk.Label(top, text=tr("top.language")).pack(side="right", padx=(16, 4))

        paned = ttk.PanedWindow(self, orient="vertical")
        paned.pack(fill="both", expand=True, padx=8, pady=8)

        self.nb = ttk.Notebook(paned)
        self.calc = CalcTab(self.nb, self)
        self.search = SearchTab(self.nb, self)
        self.catalog = CatalogTab(self.nb, self)
        self.nb.add(self.calc, text="  " + tr("tab.calc") + "  ")
        self.nb.add(self.search, text="  " + tr("tab.search") + "  ")
        self.nb.add(self.catalog, text="  " + tr("tab.catalog") + "  ")
        self.nb.bind("<<NotebookTabChanged>>", lambda e: self.schedule_preview())
        paned.add(self.nb, weight=5)

        bottom = ttk.Frame(paned)
        paned.add(bottom, weight=1)
        cmdf = ttk.LabelFrame(bottom, text=tr("bottom.command"), padding=4)
        cmdf.pack(fill="x")
        self.cmd_text = tk.Text(cmdf, height=3, wrap="word", font=self.mono, relief="flat",
                                background="#f6f8fa", borderwidth=4)
        self.cmd_text.pack(side="left", fill="x", expand=True)
        self.cmd_text.tag_configure("warn", foreground="#b35900")
        self.cmd_text.tag_configure("note", foreground="#5f6b7a")
        self.cmd_text.configure(state="disabled")
        ttk.Button(cmdf, text=tr("bottom.copy"), command=self.copy_command).pack(side="left", padx=(6, 0), anchor="n")

        logf = ttk.LabelFrame(bottom, text=tr("bottom.log"), padding=4)
        logf.pack(fill="both", expand=True, pady=(6, 0))
        self.log_text = tk.Text(logf, height=5, wrap="word", font=self.mono, relief="flat",
                                borderwidth=4)
        ls = ttk.Scrollbar(logf, orient="vertical", command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=ls.set, state="disabled")
        self.log_text.pack(side="left", fill="both", expand=True)
        ls.pack(side="left", fill="y")
        ttk.Button(logf, text=tr("bottom.clear_log"), command=self.clear_log).pack(side="left", padx=(6, 0), anchor="n")
        for tag, color in (("cmd", "#0b5cad"), ("err", "#c62828"), ("warn", "#b35900"),
                           ("ok", "#1a7f37"), ("info", "#5f6b7a")):
            self.log_text.tag_configure(tag, foreground=color)

    # -- infrastruttura
    def post(self, fn, *args):
        """Esegue fn(*args) nel thread della GUI."""
        self.q.put((fn, args))

    def _poll(self):
        try:
            for _ in range(500):
                fn, args = self.q.get_nowait()
                try:
                    fn(*args)
                except Exception:
                    self.log(tr("log.internal_error") + "\n" + traceback.format_exc(), "err")
        except queue.Empty:
            pass
        self.after(30, self._poll)

    def quick(self, argv, callback, timeout=15):
        """Esegue un comando breve in background; callback(rc, stdout, stderr)."""
        def work():
            self.post(callback, *run_capture(argv, timeout))
        threading.Thread(target=work, daemon=True).start()

    def watch(self, *variables):
        for var in variables:
            var.trace_add("write", lambda *a: self.schedule_preview())

    def exe(self):
        return self.exe_var.get().strip().strip('"')

    def check_exe(self):
        if os.path.isfile(self.exe()):
            return True
        messagebox.showerror(APP_TITLE, tr("error.exe_missing"), parent=self)
        return False

    def set_status(self, text):
        self.status_var.set(text)

    def copy(self, text, status):
        self.clipboard_clear()
        self.clipboard_append(text)
        self.set_status(status)

    def log(self, text, tag=None):
        self.log_text.configure(state="normal")
        self.log_text.insert("end", text + "\n", (tag,) if tag else ())
        lines = int(self.log_text.index("end-1c").split(".")[0])
        if lines > 5000:
            self.log_text.delete("1.0", "{}.0".format(lines - 4000))
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    def clear_log(self):
        self.log_text.configure(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.configure(state="disabled")

    def write_temp_messages(self, blobs):
        if self._tempdir is None:
            self._tempdir = tempfile.mkdtemp(prefix="reveng_gui_")
        folder = tempfile.mkdtemp(dir=self._tempdir)
        paths = []
        for i, blob in enumerate(blobs, 1):
            path = os.path.join(folder, "msg{}.bin".format(i))
            with open(path, "wb") as f:
                f.write(blob)
            paths.append(path)
        return paths

    # -- eseguibile e preset
    def browse_exe(self):
        current = self.exe()
        path = filedialog.askopenfilename(
            parent=self, title=tr("top.browse_title"),
            initialdir=os.path.dirname(current) if current else HERE,
            filetypes=[("reveng", "reveng.exe" if IS_WIN else "reveng"), (tr("top.all_files"), "*")])
        if path:
            self.exe_var.set(os.path.normpath(path))

    def _exe_changed(self, *_):
        if self._exe_job is not None:
            self.after_cancel(self._exe_job)
        self._exe_job = self.after(400, self.reload_exe)

    def reload_exe(self):
        self._exe_job = None
        exe = self.exe()
        self.schedule_preview()
        if not os.path.isfile(exe):
            self.version_lbl.configure(text="⚠ " + tr("top.exe_not_found"), style="Warn.TLabel")
            self.set_status(tr("status.choose_exe"))
            self.set_presets([])
            return
        self.version_lbl.configure(text="…", style="Hint.TLabel")
        self.quick([exe, "-h"], self._got_version)
        self.quick([exe, "-D"], self._got_presets)

    def _got_version(self, rc, out, err):
        m = re.search(r"Version\s+(\S+)", err + out)
        if m:
            self.version_lbl.configure(text="CRC RevEng " + m.group(1), style="Hint.TLabel")
        else:
            self.version_lbl.configure(text="⚠ " + tr("top.not_reveng"), style="Warn.TLabel")

    def _got_presets(self, rc, out, err):
        models = [p for p in map(parse_model, out.splitlines()) if p]
        if not models:
            self.log(tr("log.presets_failed", error=clean_err(err.strip()) or tr("log.no_output")), "err")
        self.set_presets(models)

    def set_presets(self, models):
        models.sort(key=lambda p: natural_key(p["name"]))
        for p in models:
            p["aliases"] = ALIASES.get(p["name"], [])
        self.presets = models
        self.preset_by_key = {}
        self.name_lookup = {}
        for p in models:
            key = model_key(p["_w"], p["_poly"], p["_init"], p["_xorout"], p["_refin"], p["_refout"])
            self.preset_by_key.setdefault(key, p)
            self.name_lookup[p["name"].lower()] = p
            for alias in p["aliases"]:
                self.name_lookup[alias.lower()] = p
        self.calc.model.presets_changed()
        self.catalog.refresh()
        if models:
            self.set_status(tr("status.presets_loaded", count=len(models)))

    def match_preset(self, norm):
        return self.preset_by_key.get(model_key(norm["width"], norm["poly"], norm["init"],
                                                norm["xorout"], norm["refin"], norm["refout"]))

    # -- comando equivalente
    def current_tab(self):
        return self.nametowidget(self.nb.select())

    def run_current(self):
        self.current_tab().run()

    def schedule_preview(self):
        if self._preview_job is not None:
            self.after_cancel(self._preview_job)
        self._preview_job = self.after(120, self._refresh_preview)

    def _refresh_preview(self):
        self._preview_job = None
        tag, note = (), ""
        try:
            cmds, note = self.current_tab().preview()
            lines = [fmt_cmd(argv) for argv in cmds]
            if len(lines) > 1:
                lines = ["{}) {}".format(i + 1, line) for i, line in enumerate(lines)]
            text = "\n".join(lines)
        except InputError as e:
            text, tag = "⚠ " + str(e), ("warn",)
        except Exception:
            text, tag = "⚠ " + tr("preview.internal_error"), ("warn",)
            self.log(tr("log.internal_error") + "\n" + traceback.format_exc(), "err")
        self.cmd_text.configure(state="normal")
        self.cmd_text.delete("1.0", "end")
        self.cmd_text.insert("1.0", text, tag)
        if note:
            self.cmd_text.insert("end", "\n# " + note, ("note",))
        self.cmd_text.configure(state="disabled")

    def copy_command(self):
        try:
            cmds, _ = self.current_tab().preview()
        except InputError as e:
            self.bell()
            self.set_status(str(e))
            return
        text = "\n".join(fmt_cmd(argv, short=False) for argv in cmds)
        self.copy(text, tr("status.copied_ps") if IS_WIN else tr("status.copied"))

    # -- lingua
    def _language_selected(self, _event=None):
        name = self.lang_var.get()
        code = next((c for c, n in self.languages.items() if n == name), None)
        if code is None:
            return
        settings = load_settings()
        if settings.get("lang") != code:
            settings["lang"] = code
            save_settings(settings)
        if code == T.code:  # di nuovo la lingua in uso: basta aggiornare l'impostazione
            return
        new = Translator()
        new.load(code)
        if messagebox.askyesno(APP_TITLE, new.get("lang.restart_question"), parent=self):
            self.restart()
        else:
            self.set_status(new.get("lang.restart_later"))

    def restart(self):
        """Riavvia la GUI (per applicare la nuova lingua)."""
        args, skip = [], False
        for a in sys.argv[1:]:
            if skip:
                skip = False
            elif a == "--lang":
                skip = True
            elif not a.startswith("--lang="):
                args.append(a)
        try:
            subprocess.Popen([sys.executable, os.path.abspath(__file__)] + args)
        except OSError as e:
            messagebox.showerror(APP_TITLE, str(e), parent=self)
            return
        self._on_close()

    def _on_close(self):
        for runner in (self.calc.runner, self.search.runner):
            runner.stop()
        if self._tempdir:
            shutil.rmtree(self._tempdir, ignore_errors=True)
        for job in self.tk.splitlist(self.tk.call("after", "info")):
            # ferma i timer in sospeso (solo il timer: i comandi li rimuove destroy)
            self.tk.call("after", "cancel", job)
        self.destroy()


def main():
    lang = None
    for i, a in enumerate(sys.argv[1:], 1):
        if a == "--lang" and i + 1 < len(sys.argv):
            lang = sys.argv[i + 1]
        elif a.startswith("--lang="):
            lang = a.split("=", 1)[1]
    if not available_languages():
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror(APP_TITLE, LANG_MISSING.format(LANG_DIR, LANG_DIR))
        root.destroy()
    T.load(pick_language(lang or load_settings().get("lang")))
    if IS_WIN:
        try:  # testo nitido sugli schermi ad alta risoluzione
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    App().mainloop()


if __name__ == "__main__":
    main()
