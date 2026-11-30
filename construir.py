"""
Genera el paquete para publicar en GitHub Releases:

    python construir.py              versión PÚBLICA: todas las fotos de jugadores en negro
    python construir.py --con-fotos  versión PRIVADA, con las fotos (no publicar)
    python construir.py --sin-parche usa el parche que ya está hecho

Pública: dist/EditorPCBasket_2026-27.zip            (parche en parche/)
Privada: dist/privado/EditorPCBasket_2026-27_con_fotos.zip (parche en parche/privado/)
La versión pública se construye sobre una copia temporal del juego: la carpeta
del juego (con fotos) no se modifica.
Necesita:  pip install pyinstaller pillow bsdiff4
"""
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

import caras
import parche

HERE = os.path.dirname(os.path.abspath(__file__))
GAME = os.path.normpath(os.path.join(HERE, ".."))
PRIVATE = "--con-fotos" in sys.argv
if PRIVATE:
    PATCH = os.path.join(HERE, "parche", "privado", parche.PATCH_NAME)
    DIST = os.path.join(HERE, "dist", "privado")
    ZIP = os.path.join(DIST, "EditorPCBasket_2026-27_con_fotos.zip")
else:
    PATCH = os.path.join(HERE, "parche", parche.PATCH_NAME)
    DIST = os.path.join(HERE, "dist")
    ZIP = os.path.join(DIST, "EditorPCBasket_2026-27.zip")

LEEME = """EDITOR PC BASKET 4.5 - ACTUALIZACIÓN TEMPORADA 2026-27
=====================================================

INSTALAR
1. Descomprime este zip donde quieras.
2. Abre EditorPCBasket.exe.
   (Si Windows avisa de "aplicación desconocida": "Más información" > "Ejecutar de todas formas".)
3. El editor te ofrece instalar la actualización: di que sí y elige la carpeta de
   tu PC Basket 4.5 (la que tiene BASKET45.EXE). También puedes usar el botón
   "Instalar actualización 2026-27", arriba a la izquierda.
4. Empieza una liga NUEVA en el juego.

Antes de cambiar nada se guarda una copia de cada archivo original (.BAK).
El botón "Restaurar copia de seguridad" deja el juego como estaba.

Necesitas tu propia copia de PC Basket 4.5: este paquete NO incluye el juego,
solo el editor y las diferencias (parche) respecto a los archivos originales.

AVISO LEGAL
{disclaimer}
"""


def public_patch():
    """Parche sin fotos: copia los archivos del juego a una carpeta temporal, pone en
    negro los retratos de todos los jugadores y crea el parche desde ahí."""
    with tempfile.TemporaryDirectory() as tmp:
        for name in parche.FILES + ["CAMPO800.BIN"]:
            for f in (name, name + ".BAK"):
                if os.path.exists(os.path.join(GAME, f)):
                    shutil.copy2(os.path.join(GAME, f), os.path.join(tmp, f))
                    os.chmod(os.path.join(tmp, f), 0o666)
        n, m = caras.blank_player_photos(tmp)
        print(f"Sin fotos: {n} retratos del partido y {m} caras pequeñas en negro")
        # quien tenga instalada la versión con fotos recibe esta como actualización
        extra = {}
        private = os.path.join(HERE, "parche", "privado", parche.PATCH_NAME)
        if os.path.exists(private):
            extra = {e["name"]: {e["new_sha256"]} for e in parche.read_manifest(private)["files"]}
        return parche.create(tmp, PATCH, extra_prev=extra)


def main():
    os.chdir(HERE)
    os.makedirs(os.path.dirname(PATCH), exist_ok=True)
    if PRIVATE and "--sin-parche" not in sys.argv:
        faces = caras.Faces(os.path.join(GAME, "CARAS.BIN"), os.path.join(GAME, "CAMPO800.BIN"))
        if not any(faces.state(i) == "foto" for i in range(caras.LOGO_BASE)):
            sys.exit("La carpeta del juego no tiene ninguna foto de jugador: la versión privada "
                     "saldría sin fotos y se perdería la buena. No se construye.")
    if "--sin-parche" not in sys.argv:
        m = parche.create(GAME, PATCH) if PRIVATE else public_patch()
        print(f"Parche {'CON FOTOS (privado)' if PRIVATE else 'público, sin fotos'}: "
              f"{len(m['files'])} archivos, {os.path.getsize(PATCH) // 1024} KB")
    if not os.path.exists(PATCH):
        sys.exit(f"Falta {PATCH}")

    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
                    "--onefile", "--windowed", "--name", "EditorPCBasket",
                    "--distpath", DIST,
                    "--add-data", f"{PATCH}{os.pathsep}.",
                    "--add-data", f"sonidos{os.pathsep}sonidos",
                    "--exclude-module", "numpy",
                    "editor.py"], check=True)

    import editor  # para copiar el mismo aviso legal
    os.makedirs(os.path.dirname(ZIP), exist_ok=True)
    with zipfile.ZipFile(ZIP, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(os.path.join(DIST, "EditorPCBasket.exe"), "EditorPCBasket.exe")
        z.writestr("LEEME.txt", LEEME.format(disclaimer=editor.DISCLAIMER)
                   .replace("\n", "\r\n").encode("utf-8-sig"))
    shutil.rmtree("build", ignore_errors=True)
    for f in ("EditorPCBasket.spec",):
        if os.path.exists(f):
            os.remove(f)
    print(f"\nListo: {ZIP} ({os.path.getsize(ZIP) // 1024 // 1024} MB)")


if __name__ == "__main__":
    main()
