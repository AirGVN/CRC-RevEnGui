@echo off
rem Avvia la GUI di CRC RevEng senza finestra di console
where pythonw >NUL 2>NUL && (start "" pythonw "%~dp0reveng_gui.pyw" & exit /b 0)
where pyw >NUL 2>NUL && (start "" pyw -3 "%~dp0reveng_gui.pyw" & exit /b 0)
echo Python 3 non trovato. Installalo da https://www.python.org/ (con Tcl/Tk).
pause
