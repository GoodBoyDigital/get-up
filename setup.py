"""py2app build configuration for Get Up.

Build a standalone .app bundle:

    pip install py2app
    python build_icon.py
    python setup.py py2app

The result lands in `dist/Get Up.app`.
"""

from setuptools import setup

APP = ["get_up.py"]
DATA_FILES = []
OPTIONS = {
    "argv_emulation": False,
    "iconfile": "icon.icns",
    "plist": {
        "CFBundleName": "Get Up",
        "CFBundleDisplayName": "Get Up",
        "CFBundleIdentifier": "com.getup.menubar",
        "CFBundleVersion": "1.0.0",
        "CFBundleShortVersionString": "1.0.0",
        # Menu bar / accessory app — no Dock icon, no app switcher entry.
        "LSUIElement": True,
        "NSHumanReadableCopyright": "",
    },
    "packages": ["rumps"],
}

setup(
    app=APP,
    name="Get Up",
    data_files=DATA_FILES,
    options={"py2app": OPTIONS},
    setup_requires=["py2app"],
)
