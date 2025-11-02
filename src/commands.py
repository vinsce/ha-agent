import logging
import subprocess
from typing import Any

from config import CommandConfig

logger = logging.getLogger(__name__)


class CommandRunner:
    def run(self, command: CommandConfig, payload: Any):
        cmd = command.command
        try:
            # Ignoring payload for now
            logger.info("Executing command: %s", cmd)
            subprocess.run(["/bin/sh", "-c", cmd], check=True)
            logger.info("Command executed: %s", cmd)
        except Exception:
            logger.error("Command execution failed", exc_info=True)
            raise
