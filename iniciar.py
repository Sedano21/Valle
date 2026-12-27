"""Abre el sistema en esta computadora: `python iniciar.py`. Solo necesita Python 3.12 o más nuevo.

La primera vez descarga los componentes (necesita internet). Mientras está abierto, busca mejoras en la misma rama
de GitHub, las descarga y se vuelve a abrir solo. Opciones:

  --reiniciar         vuelve a los datos de ejemplo
  --sin-actualizar    no busca mejoras
  --sin-navegador     no abre el navegador
"""

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
ENTORNO = RAIZ / ".venv-prueba"
PYTHON = ENTORNO / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
REQUISITOS = RAIZ / "backend" / "requirements-local.txt"
CADA_SEGUNDOS = int(os.environ.get("VALLE_CADA_SEGUNDOS", "20"))
# Códigos de salida entre procesos. 2 es un error que ya se explicó en pantalla.
REPETIR, ACTUALIZADO = 75, 76


def decir(texto):
    print(texto, flush=True)


def git(*orden):
    """Devuelve la salida, o None si falla. Nunca se queda esperando una clave."""
    entorno = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never"}
    try:
        r = subprocess.run(
            ["git", *orden], cwd=RAIZ, env=entorno, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout.strip() if r.returncode == 0 else None


def actualizar():
    """Trae las mejoras de la rama abierta sin tocar cambios propios. Devuelve el motivo si no se pudo."""
    rama = git("symbolic-ref", "--short", "-q", "HEAD")
    if not rama:
        return "No hay una rama abierta, así que no se buscan mejoras."
    remota = f"refs/remotes/origin/{rama}"
    if git("fetch", "--quiet", "origin", f"+refs/heads/{rama}:{remota}") is None:
        return f"No se pudo consultar la rama {rama} en GitHub. Revisa tu internet o tu acceso; se seguirá intentando."
    if git("merge-base", "--is-ancestor", remota, "HEAD") is not None:
        return None
    if git("merge-base", "--is-ancestor", "HEAD", remota) is not None:
        listo = git("merge", "--ff-only", "--quiet", remota)
    elif git("merge-base", "--fork-point", remota, "HEAD") == git("rev-parse", "HEAD"):
        # La rama se rehízo en GitHub y aquí no hay commits propios. --keep se detiene antes de pisar un archivo editado.
        listo = git("reset", "--keep", "--quiet", remota)
    else:
        return "Hay una mejora nueva, pero tienes commits propios en esta rama. Únelos con git pull."
    if listo is None:
        return "Hay una mejora nueva, pero cambia archivos que editaste. Guarda o descarta tus cambios en VS Code para recibirla."
    return None


def instalar():
    marca = ENTORNO / "instalado.txt"
    esperado = f"{sys.version}\n{RAIZ}\n{REQUISITOS.read_text()}"
    if marca.exists() and marca.read_text(encoding="utf-8") == esperado:
        return
    decir("Instalando componentes. Tarda alrededor de un minuto y no se repite cada vez...")
    try:
        subprocess.run([sys.executable, "-m", "venv", "--clear", str(ENTORNO)], check=True)
        pip = [str(PYTHON), "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "--only-binary=:all:"]
        subprocess.run([*pip, "-r", str(REQUISITOS)], check=True)
    except subprocess.CalledProcessError:
        decir("No se pudieron instalar los componentes. Cierra el sistema si está abierto en otra ventana, revisa tu internet y vuelve a intentarlo.")
        sys.exit(2)
    marca.write_text(esperado, encoding="utf-8")


def buscar_mejoras(ultimo_aviso):
    aviso = actualizar()
    if aviso and aviso != ultimo_aviso:
        decir(f"  {aviso}")
    return aviso


def abrir(opciones):
    version = git("rev-parse", "HEAD") if (RAIZ / ".git").exists() and shutil.which("git") else None
    vigilar = version and "--sin-actualizar" not in opciones
    aviso = None
    if vigilar:
        aviso = buscar_mejoras(None)
        if git("rev-parse", "HEAD") != version:
            return REPETIR
    instalar()
    entorno = {**os.environ, "PYTHONUTF8": "1", "VG_VERSION": version or ""}
    servidor = subprocess.Popen([str(PYTHON), "-m", "app.local", *opciones], cwd=RAIZ / "backend", env=entorno)
    caido = False
    try:
        while True:
            if caido:
                time.sleep(CADA_SEGUNDOS)
            else:
                try:
                    codigo = servidor.wait(CADA_SEGUNDOS)
                    if codigo in (0, 2) or not vigilar:
                        return codigo
                    caido = True
                    decir("\n  El sistema se detuvo por un error. Deja esta ventana abierta: se abrirá solo cuando llegue la corrección.")
                except subprocess.TimeoutExpired:
                    pass
            if vigilar:
                aviso = buscar_mejoras(aviso)
                nueva = git("rev-parse", "HEAD")
                if nueva and nueva != version:
                    decir(f"\n  Llegó una mejora: {git('log', '-1', '--format=%s')}\n  Actualizando...")
                    return ACTUALIZADO
    finally:
        if servidor.poll() is None:
            servidor.terminate()
            servidor.wait()


def main():
    if sys.version_info < (3, 12):
        sys.exit("Necesitas Python 3.12 o más nuevo. Descárgalo de https://www.python.org/downloads/")
    opciones = sys.argv[1:]
    try:
        if "--interno" in opciones:
            opciones.remove("--interno")
            sys.exit(abrir(opciones))
        # Cada vuelta es un proceso nuevo, para que una mejora de este mismo archivo también se aplique.
        while True:
            codigo = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--interno", *opciones]).returncode
            if codigo not in (REPETIR, ACTUALIZADO):
                sys.exit(codigo)
            if codigo == ACTUALIZADO:
                opciones = [o for o in opciones if o not in ("--reiniciar", "--sin-navegador")] + ["--sin-navegador"]
    except KeyboardInterrupt:
        sys.exit(0)


if __name__ == "__main__":
    main()
