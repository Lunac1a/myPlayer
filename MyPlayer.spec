"""Windows single-file build. Run with python -m PyInstaller MyPlayer.spec."""
from pathlib import Path

from PyQt6.QtGui import QImage

art = Path(SPECPATH) / "UI" / "sunset.png"
icon = Path(workpath) / "app.ico"
if not QImage(str(art)).scaled(256, 256).save(str(icon), "ICO"):
    raise RuntimeError(f"Cannot build icon from {art}")

app = Analysis(
    ["main.py"],
    datas=[(str(art), "UI")],
    excludes=["setuptools", "distutils"],
)

# All windows use QWidget's raster paint engine. Revisit this if adding
# QOpenGLWidget or Qt Quick. Keep the Windows platform and all image plugins.
app.binaries = [
    entry for entry in app.binaries
    if Path(entry[0]).name.lower() != "opengl32sw.dll"
]
# No QTranslator is installed. These catalogs aren't fonts or text codecs.
app.datas = [
    entry for entry in app.datas
    if not Path(entry[0]).match("PyQt6/Qt6/translations/*.qm")
]

exe = EXE(
    PYZ(app.pure), app.scripts, app.binaries, app.datas,
    name="MyPlayer-Windows-x64",
    icon=str(icon), console=False, upx=False,
)
