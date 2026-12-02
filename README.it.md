# CRC RevEnGui

[English](README.md) · **Italiano**

Interfaccia grafica per **[CRC RevEng](https://reveng.sourceforge.io/)** di Gregory Cook,
il calcolatore CRC a precisione arbitraria che sa anche **ricavare l'algoritmo CRC** (larghezza,
polinomio, Init, RefIn/RefOut, XorOut) partendo da alcuni messaggi di esempio con il loro CRC.

La GUI è un file Python (`reveng_gui.pyw`, con i testi nella cartella `lang/`) senza dipendenze
esterne. Non reimplementa
alcun calcolo: costruisce la riga di comando, esegue `reveng` e ne interpreta l'output. Per ogni
operazione mostra il **comando equivalente**, pronto da copiare e usare nel terminale.

Il repository contiene anche il pacchetto originale di CRC RevEng 3.0.6 (sorgenti C e binari
precompilati), così la GUI funziona subito dopo il download.

![Calcolo di un CRC](docs/screenshots/calcola.png)

## Funzionalità

**Calcola CRC**
- Scelta del modello tra i 113 preset del catalogo, cercabili per nome o alias
  (es. `modbus`, `pkzip`, `crc-ccitt`), oppure parametri personalizzati.
- Polinomio inseribile in notazione normale (`-p`), inversa/LSB-first (`-P`) o Koopman (`-k`),
  con conversione automatica e le tre forme sempre visibili.
- Riconoscimento automatico del preset corrispondente ai parametri inseriti, con `check` e
  `residue` del modello calcolati in tempo reale.
- Messaggi in esadecimale (spazi, `:`, `,`, `0x` ignorati, `#` per i commenti), come testo
  (UTF-8) o da file binari.
- Calcolo del CRC (`-c`), del CRC inverso (`-v`) e riformattazione dell'input (`-e`), con tutte
  le opzioni di I/O (`-a`, `-A`, `-r`/`-t`, `-X`, `-S`, `-y`, `-M`, `-V`).
- Colonna **Valore numerico**: il CRC come intero (lo stesso valore restituito, per esempio, da
  `zlib.crc32`), utile perché reveng stampa i byte nell'ordine in cui compaiono nel messaggio.

**Cerca algoritmo**
- Ricerca del modello a partire da codeword (messaggio + CRC), con parametri noti facoltativi.
- Controllo rapido dei preset, poi ricerca esaustiva per big-endian e little-endian.
- Le ricerche lunghe (da 26 bit in su) sono divise in blocchi di polinomi eseguiti **in parallelo
  su più core**, con barra di avanzamento, tempo stimato, **arresto e ripresa** dal punto esatto.
- Doppio clic su un risultato per caricarlo nel calcolatore.

**Catalogo modelli**
- Tutti i preset di reveng con alias, filtrabili e ordinabili.

**Più lingue**
- Interfaccia in italiano e inglese, scelta dal menu «Lingua» o in automatico dalla lingua del
  sistema. I testi sono in file esterni (`lang/*.json`): chiunque può aggiungere una traduzione.

![Ricerca esaustiva a 32 bit in corso](docs/screenshots/cerca.png)

## Requisiti

- **Python 3.8 o successivo con Tkinter.** L'installer di [python.org](https://www.python.org/)
  include Tkinter; su Linux può servire il pacchetto `python3-tk`.
- L'eseguibile `reveng`:
  - **Windows**: già incluso in `bin/win32/reveng.exe`, viene trovato automaticamente;
  - **Linux**: compilarlo con `make` nella cartella del repository (la GUI cerca prima `./reveng`,
    poi i binari in `bin/`, poi il `PATH`).

Il percorso dell'eseguibile si può cambiare in qualsiasi momento con «Sfoglia…».

## Avvio

Su Windows: doppio clic su **`Avvia RevEng GUI.cmd`** (avvia la GUI senza finestra di console).

Da terminale, su qualunque sistema:

```
python reveng_gui.pyw
```

Tasti rapidi: **F5** esegue l'operazione della scheda corrente, **Esc** ferma la ricerca.

Per avviarla in una lingua precisa: `python reveng_gui.pyw --lang en`.

## Lingue e traduzioni

Tutti i testi dell'interfaccia sono nei file della cartella [`lang/`](lang/), uno per lingua
(`it.json`, `en.json`, …). La lingua si sceglie dal menu **Lingua** in alto a destra (la scelta
viene ricordata); al primo avvio viene usata quella del sistema, se disponibile, altrimenti
l'inglese.

### Come contribuire alla traduzione

Le traduzioni sono benvenute, anche parziali: i testi non ancora tradotti vengono mostrati in
inglese. Non serve conoscere Python.

1. Copia `lang/en.json` in `lang/<codice>.json` (es. `fr.json`, `pt_BR.json`).
2. Compila il blocco `_meta` (`name` è il nome della lingua mostrato nel menu, `translators` il tuo
   nome).
3. Traduci i valori lasciando invariate le chiavi, i segnaposto tra graffe come `{count}` e le
   opzioni di reveng come `(-a)`.
4. Controlla e prova: `python tools/check_translations.py <codice>` e
   `python reveng_gui.pyw --lang <codice>`.
5. Apri una pull request, oppure una [issue](https://github.com/AirGVN/CRC-RevEnGui/issues) con il
   file allegato.

Le regole complete sono nella sezione
[How to contribute a translation](README.md#how-to-contribute-a-translation) del README in
inglese e in [`lang/README.md`](lang/README.md).

## Come trovare un CRC sconosciuto

1. Raccogli almeno 4 messaggi con il relativo CRC. Ogni riga dell'elenco è un **codeword**: il
   messaggio seguito subito dal CRC, senza byte estranei in mezzo (per esempio niente terminatori
   che non partecipano al calcolo).
2. Imposta la **larghezza** del CRC in bit (obbligatoria) e, se il protocollo non usa byte da
   8 bit, i **bit per carattere**.
3. Premi **Avvia ricerca**: reveng prova prima i modelli noti, poi passa alla ricerca esaustiva.

Suggerimenti tratti dalla documentazione di reveng:
- Per ricavare sia Init sia XorOut servono codeword di **lunghezze diverse**; con codeword tutti
  della stessa lunghezza reveng fissa XorOut = 0 e calcola Init.
- La ricerca è molto più veloce se due messaggi differiscono **solo negli ultimi byte**.
- Più campioni riducono i falsi positivi: un risultato dice che tutti i codeword sono compatibili
  con quel modello, non che sia sicuramente quello usato.

Il pulsante «Carica un esempio» inserisce quattro codeword CRC-16/USB per provare subito.

## Come funziona la ricerca a blocchi

`reveng.exe` bufferizza il proprio output quando non scrive su una console: lanciato da un'altra
applicazione, i messaggi di avanzamento e i risultati arrivano solo alla fine del processo. Per
questo la GUI segue il metodo descritto nel README di CRC RevEng ("Polynomial range searching") e
divide lo spazio dei polinomi in intervalli `-p … -q …` (fino a 256 per ordine dei bit), eseguiti
da più processi contemporaneamente. Ogni blocco completato aggiorna l'avanzamento e mostra subito
i risultati; fermando la ricerca si perdono solo i blocchi in corso, e «Riprendi» esegue soltanto
quelli mancanti. Nel log compaiono anche i comandi equivalenti per riprendere da terminale.

I risultati sono identici a quelli di un'unica esecuzione di `reveng`; il numero di processi in
parallelo si imposta nella scheda di ricerca (predefinito: numero di core meno uno).

## Contenuto del repository

| Percorso | Contenuto |
| --- | --- |
| `reveng_gui.pyw` | la GUI |
| `Avvia RevEng GUI.cmd` | avvio rapido su Windows |
| `lang/` | file di lingua dell'interfaccia e guida per i traduttori |
| `tools/check_translations.py` | controllo dei file di lingua |
| `docs/screenshots/` | immagini dei README |
| `README.md`, `README.it.md` | README in inglese e in italiano (questo file) |
| `README`, `CHANGES`, `*.c`, `*.h`, `Makefile`, `Mk.*`, `contrib/` | CRC RevEng 3.0.6, sorgenti originali |
| `bin/` | binari precompilati di CRC RevEng 3.0.6 (Windows, Linux i386, Raspbian, RISC OS, ARM Tube OS) |
| `COPYING`, `LICENSE` | testo della GNU GPL v3 |

I file di CRC RevEng sono inclusi senza modifiche. Per la documentazione completa delle opzioni
vedi il file [`README`](README) originale.

## Licenza

CRC RevEnGui è software libero distribuito con la stessa licenza di CRC RevEng: la
**GNU General Public License, versione 3 o (a tua scelta) qualsiasi versione successiva**.
Il testo completo è in [`LICENSE`](LICENSE).

CRC RevEng è Copyright (C) 2010–2024 Gregory Cook ed è distribuito anch'esso sotto GPLv3
(vedi [`COPYING`](COPYING) e il [`README`](README) originale). La copia della RISC OS Shared C
Library presente in `bin/riscos/` e `bin/armtubeos/` è distribuita dall'autore di CRC RevEng su
licenza di Castle Technology Limited, come spiegato nel README originale.

## Crediti

- **CRC RevEng** e il *Catalogue of parametrised CRC algorithms*: Gregory Cook —
  <https://reveng.sourceforge.io/>
