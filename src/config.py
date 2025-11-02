import logging
import os
import platform
import socket
from typing import Literal, Self

import psutil
import yaml
from pydantic import BaseModel, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)


class MQTTConfig(BaseModel):
    host: str
    port: int = 1883
    user: str | None = None
    password: str | None = None
    discovery_prefix: str = "homeassistant"
    topic_prefix: str = "homelab"
    retain: bool = True
    publish_interval: int = 60


class DeviceConfig(BaseModel):
    identifiers: list[str] = []
    name: str = Field(default_factory=socket.getfqdn)
    model: str = Field(
        default_factory=lambda: f"{platform.system()} {platform.release()}"
    )
    manufacturer: str = "Homelab"
    network_interface: str | None = None

    @model_validator(mode="after")
    def extend_identifiers(self) -> Self:
        if self.identifiers is None:
            self.identifiers = []

        self.identifiers.append(socket.getfqdn())

        if self.network_interface:
            for addr in psutil.net_if_addrs()[self.network_interface]:
                if addr.family in [
                    socket.AddressFamily.AF_INET,
                    socket.AddressFamily.AF_PACKET,
                ]:
                    self.identifiers.append(addr.address)

        logger.debug("Device identifiers: %s", self.identifiers)
        return self


class HAMetricConfig(BaseModel, frozen=True):
    icon: str | None = None
    state_class: str | None = None
    unit: str | None = None


class MetricConfig(BaseModel, frozen=True):
    name: str
    mqtt_topic: str
    type: Literal["shell"] = "shell"
    command: str
    ha: HAMetricConfig = Field(default_factory=HAMetricConfig)


class CommandConfig(BaseModel, frozen=True):
    name: str
    mqtt_topic: str
    type: Literal["shell"] = "shell"
    command: str


class AgentConfig(BaseSettings):
    model_config = SettingsConfigDict(env_nested_delimiter="__", env_prefix="AGENT_")

    mqtt: MQTTConfig
    device: DeviceConfig = Field(default_factory=DeviceConfig)
    metrics: list[MetricConfig] = []
    commands: list[CommandConfig] = []

    @classmethod
    def load(cls, yaml_path: str | None = None) -> "AgentConfig":
        cfg_data = {}
        if yaml_path and os.path.exists(yaml_path):
            with open(yaml_path, mode="r") as f:
                cfg_data = yaml.safe_load(f) or {}
        else:
            msg = f"Invalid config file: {yaml_path}"
            logger.error(msg)
            raise Exception(msg)

        return cls(**cfg_data)
