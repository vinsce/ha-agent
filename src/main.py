import argparse
import logging
import sys

from agent import CommandRunner, MetricsCollector, MQTTAgent
from config import AgentConfig

logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s [%(levelname)5s] %(name)10s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
    force=True,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="Homelab-Agent")
    parser.add_argument(
        "-c",
        "--config",
        default="config.yaml",
        help="Configuration file path",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    config = AgentConfig.load(args.config)

    with MQTTAgent(config, CommandRunner(), MetricsCollector(config.metrics)) as agent:
        agent.start()
