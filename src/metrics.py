import subprocess
import logging
from typing import Any

from config import MetricConfig

logger = logging.getLogger(__name__)


class MetricsCollector:
    def __init__(self, metrics: list[MetricConfig]):
        self.metrics = metrics

    def collect(self) -> dict[MetricConfig, Any]:
        logger.debug("Collecting metrics...")
        results = {}
        for metric in self.metrics:
            try:
                output = (
                    subprocess.check_output(
                        metric.command, shell=True, stderr=subprocess.DEVNULL
                    )
                    .decode()
                    .strip()
                )
                results[metric] = output
            except Exception:
                logger.error(
                    "Failed to collect metric '%s' with command '%s'",
                    metric.name,
                    metric.command,
                    exc_info=True,
                )
                results[metric] = None

        logger.debug("%d metrics collected.", len(results))
        return results
