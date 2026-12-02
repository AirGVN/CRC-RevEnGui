# Translating CRC RevEnGui

*[Italiano più sotto](#italiano)*

Every text of the interface lives in this folder, one JSON file per language. The program
lists the files it finds here in the **Language** menu, so adding a language needs no change
to the code.

| File | Language |
| --- | --- |
| `en.json` | English — the **reference**: it always contains every key |
| `it.json` | Italiano |

## Add a new language

1. Copy `en.json` to `<code>.json`, where `<code>` is the
   [ISO 639-1](https://en.wikipedia.org/wiki/List_of_ISO_639-1_codes) language code, optionally
   followed by a region: `fr.json`, `de.json`, `pt_BR.json`.
2. Fill in `_meta`:
   ```json
   "_meta": {
     "name": "Français",
     "english_name": "French",
     "translators": ["Your name or GitHub user"]
   }
   ```
   `name` is what appears in the Language menu, written in the language itself.
3. Translate the **values** (right side). Do **not** change the keys (left side).
4. Check the file:
   ```
   python tools/check_translations.py fr
   ```
5. Try it:
   ```
   python reveng_gui.pyw --lang fr
   ```
6. Open a pull request with the new file.

A partial translation is fine: missing keys are shown in English, and the checker reports
them as warnings.

## Rules

- **Placeholders** in braces, such as `{count}` or `{name}`, are replaced by the program. Keep
  them exactly as they are (you can move them inside the sentence). If they do not match, the
  program shows the English text for that key and the checker reports an error.
- `\n` is a line break. Keep it where the layout needs one (for example in dialog messages).
- Leave command-line options such as `(-a)`, `(-p)`, `-M` unchanged: they are the real
  options of reveng and the user may type them in a terminal.
- Leave the technical CRC terms of the Williams model (`Init`, `XorOut`, `RefIn`, `RefOut`,
  `poly`, `check`, `residue`) unchanged unless your language has an established translation.
- Keep the symbols at the start of buttons (`▶`, `■`, `↻`) and the `(F5)` / `(Esc)` shortcuts.
- Texts that are not in these files are not translated on purpose: the messages printed by
  reveng itself (in English) and the commands shown in the *Equivalent command* box.

## How the language is chosen

1. `--lang <code>` on the command line;
2. otherwise the language chosen in the **Language** menu (saved in
   `%APPDATA%\CRC-RevEnGui\settings.json` on Windows, `~/.config/CRC-RevEnGui/settings.json`
   elsewhere);
3. otherwise the language of the operating system, if a file for it exists;
4. otherwise English.

Changing the language from the menu asks to restart the program.

## For developers

When you add a text to the interface, use `tr("area.name")` in `reveng_gui.pyw`, add the key
to `en.json` **and** to the other files you can translate, then run
`python tools/check_translations.py`: it also reports keys used by the code but missing from
`en.json`, and keys in `en.json` that the code no longer uses.

---

## Italiano

I testi dell'interfaccia sono in questa cartella, un file JSON per lingua; il menu **Lingua**
mostra tutti i file presenti. Per aggiungere una lingua copia `en.json` (il file di riferimento,
sempre completo) in `<codice>.json`, compila `_meta`, traduci solo i valori lasciando invariate
le chiavi e i segnaposto tra graffe come `{count}`, poi verifica con
`python tools/check_translations.py <codice>` e prova con
`python reveng_gui.pyw --lang <codice>`. Le chiavi non tradotte vengono mostrate in inglese.
