# Builds a portable emsim delivery folder: the code (with its openEMS and docs\config_example), an embedded Python
# with all packages and a launcher, so a colleague only unzips and double-clicks emsim.bat.

# =========================================
# Imports and defines
# =========================================

import io
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

EMSIM_DIR = Path(__file__).resolve().parents[1]
DELIVERY_DIR = EMSIM_DIR.parent / "emsim_delivery"
OPENEMS_DIR_NAME = "openEMS"
REQUIREMENTS_PATH = EMSIM_DIR / "docs" / "requirements.txt"
PYTHON_EMBED_URL = "https://www.python.org/ftp/python/{version}/python-{version}-embed-amd64.zip"

LAUNCHER_TEXT = """@echo off
rem Opens the emsim GUI; with arguments it runs headless, e.g. emsim.bat --root C:\\my_antenna --run
echo Starting emsim (the first start on a new PC can take a minute) ...
"%~dp0python\\python.exe" "%~dp0emsim\\emsim.py" %*
"""

README_TEXT = """emsim - antenna simulation with openEMS ({revision})

1. Before extracting: right click the zip > Properties > tick Unblock > OK (else Windows may block the DLLs)
2. Extract to an english only names dir without spaces
3. Create an example project: an empty folder holding a model.xml (copy a model from emsim\\docs\\config_example\\*.xml.)
4. Double-click emsim.bat and load the project folder by adding its path.
5. Documentation: emsim\\docs\\README.md (running emsim) and emsim\\docs\\MODEL_GUIDE.md (writing model.xml)"""

# =========================================
# Classes and functions
# =========================================

def build_delivery():
    """Build the delivery folder from the current emsim working files. It never deletes: an old delivery folder
    must be removed by hand first, so nothing is lost by accident."""
    validate_delivery_dir()
    revision = get_revision()
    copy_code()
    copy_openems()
    install_python()
    install_packages()
    precompile_python()
    write_launcher(revision)
    print(f"Delivery of {revision} ready in {DELIVERY_DIR}")

def validate_delivery_dir():
    """Stop if the delivery folder already exists, since rebuilding into it would mix old and new files."""
    if DELIVERY_DIR.exists():
        sys.exit(f"{DELIVERY_DIR} already exists: remove it first, then run again")

def get_revision():
    """The last commit's REV, marked as modified when the working files differ from it, since the delivery takes
    the working files as they are."""
    subject = run_git(["log", "-1", "--format=%s"])
    revision = subject.split(":")[0]
    if run_git(["status", "--porcelain"]):
        print(f"Warning: uncommitted changes, the delivery is {revision} + those changes")
        revision += " + uncommitted changes"
    return revision

def copy_code():
    """Copy the files git tracks plus new ones it does not ignore, so caches, History and the openEMS folder
    (ignored, copied on its own) stay out."""
    code_dir = DELIVERY_DIR / "emsim"
    file_list = run_git(["ls-files", "--cached", "--others", "--exclude-standard"]).splitlines()
    for relative_path in file_list:
        source = EMSIM_DIR / relative_path
        if not source.is_file():
            continue
        target = code_dir / relative_path
        target.parent.mkdir(parents = True, exist_ok = True)
        shutil.copy2(source, target)
    print(f"Code      : {len(file_list)} files -> {code_dir}")

def copy_openems():
    """Copy openEMS into the code folder, where defines.OPENEMS_DIR looks for it."""
    target = DELIVERY_DIR / "emsim" / OPENEMS_DIR_NAME
    shutil.copytree(EMSIM_DIR / OPENEMS_DIR_NAME, target)
    print(f"openEMS   : -> {target}")

def install_python():
    """Unpack the official embeddable Python of the same version as this one, so the cp wheels match. An embedded
    Python reads its search path only from the ._pth file and does not add the script folder, so the code folder
    and site-packages are listed there."""
    python_dir = DELIVERY_DIR / "python"
    version = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    url = PYTHON_EMBED_URL.format(version = version)
    print(f"Python    : downloading {url}")
    with urllib.request.urlopen(url) as response:
        zipfile.ZipFile(io.BytesIO(response.read())).extractall(python_dir)
    pth_path = python_dir / f"python{sys.version_info.major}{sys.version_info.minor}._pth"
    zip_name = f"python{sys.version_info.major}{sys.version_info.minor}.zip"
    pth_path.write_text(f"{zip_name}\n.\nLib\\site-packages\n..\\emsim\nimport site\n")
    print(f"Python    : {version} -> {python_dir}")

def install_packages():
    """Install the requirements and the openEMS / CSXCAD wheels into the embedded Python with this Python's pip,
    since the embedded one has no pip; the same version means the same wheels."""
    site_packages = DELIVERY_DIR / "python" / "Lib" / "site-packages"
    wheel_tag = f"cp{sys.version_info.major}{sys.version_info.minor}"
    wheels = sorted((EMSIM_DIR / OPENEMS_DIR_NAME / "python").glob(f"*-{wheel_tag}-*.whl"))
    if len(wheels) != 2:
        sys.exit(f"Expected the openEMS and CSXCAD {wheel_tag} wheels in {OPENEMS_DIR_NAME}\\python, found {len(wheels)}")
    command = [sys.executable, "-m", "pip", "install", "--target", str(site_packages), "--only-binary=:all:",
               "--no-warn-script-location", "-r", str(REQUIREMENTS_PATH)] + [str(wheel) for wheel in wheels]
    print(f"Packages  : installing into {site_packages}")
    subprocess.run(command, check = True)

def precompile_python():
    """Compile the packages and the code to .pyc with the embedded Python itself. Otherwise the first start on a
    colleague's PC compiles ~2500 files silently, and the GUI shows only after half a minute or more. checked-hash
    .pyc files match their source by content, not by time, since a zip rounds file times and would void them."""
    python_path = DELIVERY_DIR / "python" / "python.exe"
    folders = [DELIVERY_DIR / "python" / "Lib" / "site-packages", DELIVERY_DIR / "emsim" / "lib"]
    print("Compiling : .pyc for the packages and the code")
    subprocess.run([str(python_path), "-m", "compileall", "-q", "-j", "0", "--invalidation-mode", "checked-hash"]
                   + [str(folder) for folder in folders], check = True)

def write_launcher(revision):
    """Write emsim.bat, which runs the embedded Python from wherever the folder was unzipped, and a short README."""
    (DELIVERY_DIR / "emsim.bat").write_text(LAUNCHER_TEXT)
    (DELIVERY_DIR / "README.txt").write_text(README_TEXT.format(revision = revision))

def run_git(arguments):
    """Run one git command in the emsim folder and return its output."""
    result = subprocess.run(["git"] + arguments, cwd = EMSIM_DIR, capture_output = True, text = True, check = True)
    return result.stdout.strip()

# =========================================
# Main
# =========================================

if __name__ == "__main__":
    build_delivery()
