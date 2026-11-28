"""Install validated runtime packages for this user's Python/Linux ABI."""
import importlib.metadata as md
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import venv

SOURCE=Path(__file__).resolve().parents[1]
DATA=Path(os.environ.get("XDG_DATA_HOME",Path.home()/".local/share"))
ROOT=DATA/"paypad"
APP=ROOT/"app"
BIN=Path(os.environ.get("XDG_BIN_HOME",Path.home()/".local/bin"))/"paypad"
DESKTOP=DATA/"applications/paypad.desktop"
ICON=DATA/"icons/hicolor/scalable/apps/paypad.svg"
LINKS={BIN:APP/"launch",DESKTOP:APP/"paypad.desktop",ICON:APP/"resources/icons/paypad.svg"}


def owned(path):
    return path.is_symlink() and path.readlink()==LINKS[path]


def validate():
    for p in LINKS:
        if os.path.lexists(p) and not owned(p):
            raise SystemExit(f"Existing file belongs to another installation: {p}")
    if os.path.lexists(APP) and (not APP.is_symlink() or APP.resolve().parent!=ROOT.resolve() or
                                  not (APP/".paypad-release").is_file()):
        raise SystemExit("Existing app directory is not managed by this installer.")


def install():
    ROOT.mkdir(parents=True,mode=0o700,exist_ok=True)
    release=Path(tempfile.mkdtemp(prefix="release-",dir=ROOT))
    old=APP.resolve() if APP.exists() else None
    try:
        for name in ("ui","core","services","controllers","data","resources"):
            shutil.copytree(SOURCE/name,release/name,ignore=shutil.ignore_patterns("__pycache__","*.pyc"))
        (release/"scripts").mkdir()
        shutil.copy2(SOURCE/"scripts/distribute.py", release/"scripts")
        for name in ("main.py","uninstall.sh","pyproject.toml","requirements-lock.txt"):
            shutil.copy2(SOURCE/name,release)
        runtime=release/"venv"
        venv.EnvBuilder(system_site_packages=True,with_pip=False).create(runtime)
        # Copy only the locked runtime distributions. Never copy user data or
        # arbitrary packages from the source environment.
        dest=next((runtime/"lib").glob("python*/site-packages"))
        for line in (SOURCE/"requirements-lock.txt").read_text().splitlines():
            if not line or line.startswith("#"): continue
            name,version=line.split("==")
            dist=md.distribution(name)
            if dist.version!=version:
                raise RuntimeError(f"{name} version differs from runtime snapshot")
            for entry in dist.files or ():
                rel=Path(entry)
                if rel.is_absolute() or ".." in rel.parts or "__pycache__" in rel.parts: continue
                src=Path(dist.locate_file(entry))
                if not src.is_file(): continue
                target=dest/rel
                target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(src,target)
        subprocess.run([runtime/"bin/python","-c","import main, httpx"],cwd=release,check=True)
        launcher=release/"launch"
        launcher.write_text('#!/bin/sh\nexec '+shlex.quote(str(APP/"venv/bin/python"))+' '+shlex.quote(str(APP/"main.py"))+' "$@"\n')
        launcher.chmod(0o700)
        exec_path=str(BIN).replace("\\","\\\\").replace('"','\\"').replace("`","\\`").replace("$","\\$").replace("%","%%")
        (release/"paypad.desktop").write_text('[Desktop Entry]\nType=Application\nName=PayPad\nExec="'+exec_path+'"\nIcon=paypad\nTerminal=false\nStartupNotify=true\nCategories=Development;\n')
        (release/".paypad-release").touch()
        for p,target in LINKS.items():
            p.parent.mkdir(parents=True,exist_ok=True)
            if not owned(p): p.symlink_to(target)
        tmp=release/"switch"
        tmp.symlink_to(release)
        tmp.replace(APP)
    except BaseException:
        if not old:
            for p in LINKS:
                if owned(p): p.unlink()
        shutil.rmtree(release)
        raise
    if old: shutil.rmtree(old)
    print(f"Installed {BIN}")


def uninstall():
    old=APP.resolve() if APP.exists() else None
    for p in LINKS:
        if owned(p): p.unlink()
    if APP.is_symlink(): APP.unlink()
    if old: shutil.rmtree(old)
    print("Removed application files. User data and settings preserved.")


if __name__=="__main__":
    os.umask(0o077)
    validate()
    {"install":install,"uninstall":uninstall}[sys.argv[1]]()
