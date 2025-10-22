import os
import sys
import logging
from dotenv import load_dotenv
from src.execution_Location import resolve_install_path

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("mnemosyne")

def load_environment_variables(root_dir):
    """
    Load environment variables from a .env file in the given root directory.
    """
    dotenv_path = os.path.join(root_dir, ".env")
    if not os.path.isfile(dotenv_path):
        logger.warning("No .env file found at expected path: %s", dotenv_path)
    else:
        load_dotenv(dotenv_path)
        logger.info("Loaded environment variables from: %s", dotenv_path)

def main():
    root_dir = resolve_install_path()
    logger.info("Resolved installation root: %s", root_dir)

    load_environment_variables(root_dir)

    try:
        from src.api import launch
        logger.info("Starting Mnemosyne API server...")
        launch()
    except Exception as e:
        logger.exception("Failed to launch Mnemosyne. Error: %s", str(e))
        sys.exit(1)

if __name__ == "__main__":
    main()
