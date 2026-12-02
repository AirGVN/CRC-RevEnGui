# CRC RevEnGui

**English** · [Italiano](README.it.md)

A graphical interface for **[CRC RevEng](https://reveng.sourceforge.io/)** by Gregory Cook, the
arbitrary-precision CRC calculator that can also **reverse-engineer a CRC algorithm** (width,
polynomial, Init, RefIn/RefOut, XorOut) from a few sample messages and their CRCs.

The GUI is a single Python file (`reveng_gui.pyw`, with its texts in the `lang/` folder) and has no
external dependencies. It does not reimplement any calculation: it builds the command line, runs
`reveng` and reads its output. For every operation it shows the **equivalent command**, ready to
copy and use in a terminal.

The repository also contains the original CRC RevEng 3.0.6 package (C sources and precompiled
binaries), so the GUI works straight after download.

![Calculating a CRC](docs/screenshots/calculate-en.png)

## Features

**Calculate CRC**
- Pick one of the 113 presets of the catalogue, searchable by name or alias (e.g. `modbus`,
  `pkzip`, `crc-ccitt`), or enter your own parameters.
- Enter the polynomial in normal (`-p`), reversed/LSB-first (`-P`) or Koopman (`-k`) notation,
  with automatic conversion and all three forms always shown.
- The preset matching the parameters you entered is recognised automatically, and the model's
  `check` and `residue` are computed as you type.
- Messages in hexadecimal (spaces, `:`, `,`, `0x` ignored, `#` for comments), as text (UTF-8)
  or from binary files.
- CRC calculation (`-c`), reverse CRC (`-v`) and input reformatting (`-e`), with every I/O option
  (`-a`, `-A`, `-r`/`-t`, `-X`, `-S`, `-y`, `-M`, `-V`).
- **Numeric value** column: the CRC as an integer (the same value returned, for example, by
  `zlib.crc32`). This helps because reveng prints the bytes in the order they appear in the
  message.

**Find algorithm**
- Finds the model from codewords (message + CRC), with optional known parameters.
- A quick check against the presets first, then a brute-force search for big-endian and
  little-endian.
- Long searches (26 bits and up) are split into polynomial blocks run **in parallel on several
  cores**, with a progress bar, estimated time, and **stop and resume** from the exact point.
- Double-click a result to load it into the calculator.

**Model catalogue**
- Every reveng preset with its aliases, filterable and sortable.

**Multiple languages**
- English and Italian interface, chosen from the **Language** menu or automatically from the
  system language. The texts live in external files (`lang/*.json`), so anyone can add a
  translation: see [How to contribute a translation](#how-to-contribute-a-translation).

![Brute-force 32-bit search in progress](docs/screenshots/search-en.png)

## Requirements

- **Python 3.8 or later with Tkinter.** The [python.org](https://www.python.org/) installer
  includes Tkinter; on Linux you may need the `python3-tk` package.
- The `reveng` executable:
  - **Windows**: already included as `bin/win32/reveng.exe` and found automatically;
  - **Linux**: build it with `make` in the repository folder (the GUI looks for `./reveng` first,
    then for the binaries in `bin/`, then on the `PATH`).

You can change the path of the executable at any time with “Browse…”.

## Running

On Windows: double-click **`Avvia RevEng GUI.cmd`** (Italian for “Start RevEng GUI”); it starts
the GUI without a console window.

From a terminal, on any system:

```
python reveng_gui.pyw
```

Shortcuts: **F5** runs the operation of the current tab, **Esc** stops the search.

To start in a specific language: `python reveng_gui.pyw --lang it`.

## Finding an unknown CRC

1. Collect at least 4 messages with their CRC. Each line of the list is a **codeword**: the
   message immediately followed by its CRC, with no extra bytes in between (for example no
   terminators that are not part of the calculation).
2. Set the CRC **width** in bits (required) and, if the protocol does not use 8-bit bytes, the
   **bits per character**.
3. Press **Start search**: reveng tries the known models first, then moves on to the
   brute-force search.

Tips from the reveng documentation:
- To find both Init and XorOut you need codewords of **different lengths**; if all codewords have
  the same length, reveng fixes XorOut = 0 and calculates Init.
- The search is much faster if two messages differ **only in their last bytes**.
- More samples mean fewer false positives: a result says that all the codewords fit that model,
  not that it is certainly the one that was used.

The “Load an example” button inserts four CRC-16/USB codewords so you can try it right away.

## How the block search works

`reveng.exe` buffers its output when it is not writing to a console: when another program starts
it, progress messages and results only arrive when the process ends. That is why the GUI follows
the method described in the CRC RevEng README ("Polynomial range searching") and splits the
polynomial space into `-p … -q …` ranges (up to 256 per bit order), run by several processes at
the same time. Each completed block updates the progress and shows its results immediately; if
you stop the search only the blocks in progress are lost, and “Resume” runs just the missing
ones. The log also shows the equivalent commands to resume from a terminal.

The results are identical to a single run of `reveng`. The number of parallel processes is set in
the search tab (default: number of cores minus one).

## Languages

| File | Language | Status |
| --- | --- | --- |
| [`lang/en.json`](lang/en.json) | English | reference, always complete |
| [`lang/it.json`](lang/it.json) | Italiano | complete |

The language is chosen in this order:
1. `--lang <code>` on the command line;
2. the language picked in the **Language** menu (remembered between sessions);
3. the system language, if a file for it exists;
4. English.

## How to contribute a translation

Translations are very welcome, including partial ones: any text that is not translated yet is
shown in English. You do not need to know Python.

**Add a new language**

1. Fork this repository (or simply download it).
2. Copy [`lang/en.json`](lang/en.json) to `lang/<code>.json`, where `<code>` is the
   [ISO 639-1](https://en.wikipedia.org/wiki/List_of_ISO_639-1_codes) language code, optionally
   followed by a region: `fr.json`, `de.json`, `es.json`, `pt_BR.json`.
3. Fill in the `_meta` block at the top of the file:
   ```json
   "_meta": {
     "name": "Français",
     "english_name": "French",
     "translators": ["Your name or GitHub username"]
   }
   ```
   `name` is the label shown in the Language menu, written in the language itself.
4. Translate the **values** (the text on the right). Do **not** change the keys (the text on the
   left).
5. Check the file and try it:
   ```
   python tools/check_translations.py fr
   python reveng_gui.pyw --lang fr
   ```
6. Open a pull request with the new file. If you are not familiar with git, you can also open an
   [issue](https://github.com/AirGVN/CRC-RevEnGui/issues) and attach the file.

**Improve an existing translation**

Edit the file in `lang/`, run `python tools/check_translations.py <code>` and open a pull
request. Add your name to `translators` in `_meta`.

**Rules to keep in mind**

- Keep the **placeholders** in braces, such as `{count}` or `{name}`, exactly as they are; you can
  move them within the sentence. If they do not match, the program falls back to English for
  that text and the checker reports an error.
- `\n` is a line break: keep it where the layout needs one.
- Leave the reveng **command-line options** unchanged, such as `(-a)`, `(-p)` or `-M`: they are
  real options that users may type in a terminal.
- Leave the Williams model terms (`Init`, `XorOut`, `RefIn`, `RefOut`, `poly`, `check`,
  `residue`) unchanged unless your language has an established translation.
- Keep the symbols at the start of buttons (`▶`, `■`, `↻`) and the `(F5)` / `(Esc)` shortcuts.
- The messages printed by reveng itself (in English) and the commands in the *Equivalent
  command* box are not translated on purpose.

The checker reports **errors** (invalid JSON, wrong placeholders) and **warnings** (missing or
unknown keys); `--strict` turns missing keys into errors. The full guide for translators and
developers is in [`lang/README.md`](lang/README.md).

## Repository contents

| Path | Contents |
| --- | --- |
| `reveng_gui.pyw` | the GUI |
| `Avvia RevEng GUI.cmd` | quick start on Windows |
| `lang/` | interface language files and translator guide |
| `tools/check_translations.py` | language file checker |
| `docs/screenshots/` | images used in the READMEs |
| `README.md`, `README.it.md` | this file, in English and Italian |
| `README`, `CHANGES`, `*.c`, `*.h`, `Makefile`, `Mk.*`, `contrib/` | CRC RevEng 3.0.6, original sources |
| `bin/` | CRC RevEng 3.0.6 precompiled binaries (Windows, Linux i386, Raspbian, RISC OS, ARM Tube OS) |
| `COPYING`, `LICENSE` | text of the GNU GPL v3 |

The CRC RevEng files are included unchanged. For the full documentation of every option, see the
original [`README`](README).

## License

CRC RevEnGui is free software released under the same license as CRC RevEng: the
**GNU General Public License, version 3 or (at your option) any later version**. The full text is
in [`LICENSE`](LICENSE).

CRC RevEng is Copyright (C) 2010–2024 Gregory Cook and is also released under the GPLv3 (see
[`COPYING`](COPYING) and the original [`README`](README)). The copy of the RISC OS Shared C
Library in `bin/riscos/` and `bin/armtubeos/` is distributed by the author of CRC RevEng under
licence from Castle Technology Limited, as explained in the original README.

## Credits

- **CRC RevEng** and the *Catalogue of parametrised CRC algorithms*: Gregory Cook —
  <https://reveng.sourceforge.io/>
