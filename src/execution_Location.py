import os
import sys
import logging

logger = logging.getLogger("mnemosyne")

def resolve_install_path():
    """
    Resolves the root installation path of the application.

    - If the application is running as a PyInstaller bundle (`sys.frozen` is True),
      it returns the directory *above* the executable.
    - Otherwise, it returns the directory *above* this script file.

    Returns:
        str: Absolute path to the project root directory.
    """
    if getattr(sys, 'frozen', False):
        # Running from a bundled .exe (e.g., PyInstaller)
        base_path = os.path.dirname(sys.executable)
        logger.debug("Detected PyInstaller bundle. Base path: %s", base_path)
    else:
        # Running from source
        base_path = os.path.dirname(os.path.abspath(__file__))
        logger.debug("Running from source. Base path: %s", base_path)

    root_path = os.path.abspath(os.path.join(base_path, ".."))
    logger.debug("Resolved install path: %s", root_path)
    return root_path
