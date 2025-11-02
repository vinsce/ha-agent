import json
import logging
import signal
import sys
import threading
import time
from abc import ABC, abstractmethod
from typing import Any, Self
from uuid import uuid4

import paho.mqtt.client as mqtt
from paho.mqtt.enums import CallbackAPIVersion
from commands import CommandRunner
from config import AgentConfig, CommandConfig, DeviceConfig, MetricConfig
from metrics import MetricsCollector

logger = logging.getLogger(__name__)


class Agent(ABC):
    def __init__(
        self,
        config: AgentConfig,
        command_runner: CommandRunner,
        metrics_collector: MetricsCollector,
    ):
        self.config = config
        self.runner = command_runner
        self.collector = metrics_collector

    @abstractmethod
    def start(self) -> None: ...

    @abstractmethod
    def stop(self) -> None: ...

    @abstractmethod
    def collect_metrics(self) -> dict[MetricConfig, Any]: ...

    @abstractmethod
    def run_command(self, command: CommandConfig, payload: Any) -> None: ...

    def _on_kill(self, signum, frame) -> None:
        self.stop()

    def __enter__(self) -> Self:
        signal.signal(signal.SIGINT, self._on_kill)
        signal.signal(signal.SIGTERM, self._on_kill)
        return self

    def __exit__(self, exc_type, exc_value, exc_traceback) -> None:
        self.stop


class MQTTAgent(Agent):
    def __init__(
        self,
        config: AgentConfig,
        command_runner: CommandRunner,
        metrics_collector: MetricsCollector,
    ):
        super().__init__(config, command_runner, metrics_collector)

        self._client: mqtt.Client | None = None

        base_topic = f"{self.config.mqtt.topic_prefix}/{self.config.device.name}"
        self.availability_topic = f"{base_topic}/availability"
        self.state_topic_base = f"{base_topic}/state"
        self.cmd_topic_base = f"{base_topic}/cmd"

    def start(self) -> None:
        logger.info("Starting agent...")

        client_id = f"ha-agent-{uuid4().hex[:8]}"
        self._client = mqtt.Client(
            client_id=client_id, callback_api_version=CallbackAPIVersion.VERSION2
        )
        if self.config.mqtt.user:
            self.client.username_pw_set(
                self.config.mqtt.user, self.config.mqtt.password
            )

        # Setup callbacks
        self.client.on_connect = self.on_mqtt_connect
        self.client.on_connect_fail = self.on_mqtt_connect_fail
        self.client.on_message = self.on_mqtt_message
        self.client.on_disconnect = self.on_mqtt_disconnect
        self.client.on_publish = self.on_mqtt_publish

        logger.info(
            f"Connecting to {self.config.mqtt.host}:{self.config.mqtt.port} as client='{client_id}' user='{self.config.mqtt.user}'"
        )

        self.client.connect(self.config.mqtt.host, self.config.mqtt.port, keepalive=60)

        self.client.loop_start()
        self.running = True
        self.start_metrics_collection_loop()

    @property
    def client(self) -> mqtt.Client:
        if self._client is None:
            raise AttributeError("MQTT client not initialized")
        return self._client

    def on_mqtt_connect_fail(self, *args) -> None:
        logger.error("MQTT Client connection failed")

    def on_mqtt_publish(self, client: mqtt.Client, *args):
        logger.debug("MQTT Message published")

    def on_mqtt_disconnect(
        self, client: mqtt.Client, userdata, disconnect_flags, reason_code, properties
    ):
        logger.info("MQTT disconnected. Reason: %s", reason_code)

    def on_mqtt_connect(self, *args) -> None:
        logger.info("MQTT Client connected")
        self.client.subscribe(f"{self.cmd_topic_base}/#")
        self.publish_discovery()
        self.publish_availability(True)

    def start_metrics_collection_loop(self, connection_timeout: float = 5) -> None:
        if connection_timeout:
            logger.debug(
                "Waiting for client connection (timeout %ds)", connection_timeout
            )
            while connection_timeout > 0 and not self.client.is_connected():
                time.sleep(0.2)
                connection_timeout = connection_timeout - 0.2

        if not self.client.is_connected():
            raise TimeoutError("Client not connected")

        logger.debug("Starting metrics collection loop")

        while self.running:
            metrics = self.collect_metrics()
            for m, m_value in metrics.items():
                self.client.publish(
                    f"{self.state_topic_base}/{m.mqtt_topic}",
                    m_value,
                    retain=self.config.mqtt.retain,
                )

            time.sleep(self.config.mqtt.publish_interval)

    def publish_discovery(self):
        logger.info("Publishing discovery...")

        # Metrics
        for metric in self.config.metrics:
            metric_topic = f"{self.state_topic_base}/{metric.mqtt_topic}"
            logger.debug(
                "Publishing discovery for metric '%s' (topic '%s')",
                metric.name,
                metric_topic,
            )
            unique_id = (
                f"{self.config.device.name.replace('.', '_')}_{metric.mqtt_topic}"
            )
            cfg = {
                "name": metric.name,
                "state_topic": metric_topic,
                "unique_id": unique_id,
                "unit_of_measurement": metric.ha.unit,
                "icon": metric.ha.icon,
                "state_class": metric.ha.state_class,
                "availability_topic": self.availability_topic,
                "device": self.ha_device_payload(self.config.device),
            }
            topic = f"{self.config.mqtt.discovery_prefix}/sensor/{unique_id}/config"
            self.client.publish(topic, json.dumps(cfg), retain=self.config.mqtt.retain)

        # Commands
        for command in self.config.commands:
            command_topic = f"{self.cmd_topic_base}/{command.mqtt_topic}"
            logger.debug(
                "Publishing discovery for command '%s' (topic '%s')",
                command.name,
                command_topic,
            )
            unique_id = (
                f"{self.config.device.name.replace('.', '_')}_cmd_{command.mqtt_topic}"
            )
            cfg = {
                "name": command.name,
                "command_topic": command_topic,
                "unique_id": unique_id,
                "availability_topic": self.availability_topic,
                "device": self.ha_device_payload(self.config.device),
            }
            topic = f"{self.config.mqtt.discovery_prefix}/button/{unique_id}/config"
            self.client.publish(topic, json.dumps(cfg), retain=self.config.mqtt.retain)

        logger.info("Published discovery.")

    def publish_availability(self, online: bool):
        payload = "online" if online else "offline"
        logger.debug(
            "Publishing availability '%s' to topic '%s'",
            payload,
            self.availability_topic,
        )
        self.client.publish(
            self.availability_topic, payload, retain=self.config.mqtt.retain
        )

    def run_command(self, command: CommandConfig, payload: Any) -> None:
        # Run command in a new thread
        threading.Thread(target=self.runner.run, args=(command, payload)).start()

    def collect_metrics(self) -> dict[MetricConfig, Any]:
        return self.collector.collect()

    def on_mqtt_message(
        self, client: mqtt.Client, userdata, message: mqtt.MQTTMessage
    ) -> None:
        topic = message.topic
        payload = message.payload.decode("utf-8")
        logger.debug("Received message in topic '%s': %s", topic, payload)
        if topic.startswith(f"{self.cmd_topic_base}/"):
            cmd_topic = topic.split(sep="/")[-1]
            for command in self.config.commands:
                if command.mqtt_topic == cmd_topic:
                    self.run_command(command, payload)
                    break
        else:
            logger.warning("Received message in unknown topic: %s", topic)

    def stop(self):
        logger.info("Stopping agent")
        self.running = False
        try:
            self.publish_availability(False)
            self.client.disconnect()
        except Exception:
            pass
        sys.exit(0)

    def ha_device_payload(self, device_cfg: DeviceConfig) -> dict[str, Any]:
        # https://www.home-assistant.io/integrations/sensor.mqtt/#device
        return {
            "identifiers": device_cfg.identifiers,
            "name": device_cfg.name,
            "model": device_cfg.model,
            "manufacturer": device_cfg.manufacturer,
        }
