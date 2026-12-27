"""Abre el sistema en esta computadora: `python iniciar.py`. Solo necesita Python 3.12 o más nuevo.

La primera vez descarga los componentes (necesita internet). Con --reiniciar vuelve a los datos de ejemplo.
"""

import os
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
ENTORNO = RAIZ / ".venv-prueba"
REQUISITOS = RAIZ / "backend" / "requirements-local.txt"


def main():
    if sys.version_info < (3, 12):
        sys.exit("Necesitas Python 3.12 o más nuevo. Descárgalo de https://www.python.org/downloads/")
    python = ENTORNO / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    marca = ENTORNO / "instalado.txt"
    esperado = f"{sys.version}\n{RAIZ}\n{REQUISITOS.read_text()}"
    if not marca.exists() or marca.read_text(encoding="utf-8") != esperado:
        print("Instalando componentes. Solo pasa la primera vez y tarda alrededor de un minuto...", flush=True)
        try:
            subprocess.run([sys.executable, "-m", "venv", "--clear", str(ENTORNO)], check=True)
            pip = [str(python), "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "--only-binary=:all:"]
            subprocess.run([*pip, "-r", str(REQUISITOS)], check=True)
        except subprocess.CalledProcessError:
            sys.exit("No se pudieron instalar los componentes. Revisa tu conexión a internet y vuelve a intentarlo.")
        marca.write_text(esperado, encoding="utf-8")
    entorno = {**os.environ, "PYTHONUTF8": "1"}
    orden = [str(python), "-m", "app.local", *sys.argv[1:]]
    os.chdir(RAIZ / "backend")
    if os.name != "nt":
        os.execve(python, orden, entorno)
    try:
        sys.exit(subprocess.run(orden, env=entorno).returncode)
    except KeyboardInterrupt:
        print("Sistema cerrado.")


if __name__ == "__main__":
    main()
