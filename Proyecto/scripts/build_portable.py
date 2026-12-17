"""Compilar y empaquetar el portable desde cualquier carpeta, sin publicar."""
from __future__ import annotations
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys


def copy_legal_files(repository: Path, bundle: Path) -> None:
    """Conservar licencia y avisos originales junto al ejecutable distribuido."""
    for name in ("LICENSE", "COPYRIGHT", "THIRD_PARTY_NOTICES.md"):
        source = repository / name
        if not source.is_file():
            raise FileNotFoundError(f"Falta el aviso de distribución: {source}")
    notices = repository / "LICENSES"
    if not notices.is_dir() or not any(notices.rglob("*")):
        raise FileNotFoundError(f"Faltan las licencias de terceros: {notices}")
    for name in ("LICENSE", "COPYRIGHT", "THIRD_PARTY_NOTICES.md"):
        shutil.copy2(repository / name, bundle / name)
    shutil.copytree(notices, bundle / "LICENSES", dirs_exist_ok=True)
    # El inventario se enlaza desde THIRD_PARTY_NOTICES.md y conserva sus hashes.
    inventory = Path("Proyecto/docs/licencias/inventario.json")
    destination = bundle / inventory
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(repository / inventory, destination)


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser()
    parser.add_argument("--dist-dir", type=Path, default=root.parent / "Programa")
    parser.add_argument("--work-dir", type=Path, default=root / "build")
    parser.add_argument("--no-zip", action="store_true")
    args = parser.parse_args()
    dist = args.dist_dir.resolve()
    work = args.work_dir.resolve()
    venv = root / ".venv/Scripts/python.exe"
    python = str(venv) if venv.is_file() else sys.executable
    cmd = [python, "-m", "PyInstaller", "--clean", "-y", "--distpath", str(dist),
           "--workpath", str(work), str(root / "scripts/EditorPDFPortable.spec")]
    print("Compilando el ejecutable portable...", flush=True)
    proc = subprocess.run(cmd, cwd=root)
    if proc.returncode:
        return proc.returncode
    bundle = dist / "EditorPDFPortable"
    exe = bundle / "EditorPDFPortable.exe"
    if not exe.is_file():
        print("No se encontró el ejecutable de salida.", file=sys.stderr)
        return 1
    # El paquete distribuido sólo expone el .exe: el usuario final no necesita lanzadores .bat.
    stale_bat = bundle / "Abrir_EditorPortable.bat"
    if stale_bat.exists():
        stale_bat.unlink()
    ico = root / "data/app_icon.ico"
    if ico.is_file():
        shutil.copy2(ico, bundle / "app_icon.ico")
    (bundle / "portable.txt").write_text(
        "Modo portátil activo: las preferencias se guardan en EditorPDFData\\settings.ini.\n",
        encoding="utf-8",
    )
    copy_legal_files(root.parent, bundle)
    print(f"Ejecutable generado: {exe}")
    if not args.no_zip:
        archive = shutil.make_archive(str(dist / "EditorPDFPortable"), "zip", str(dist), "EditorPDFPortable")
        print(f"Paquete generado: {archive}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
