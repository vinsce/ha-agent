# ha-agent
A simple Home Assistant Agent for arbitrary metrics collection and commands execution from/to remote hosts.

A configuration file is used to define metrics and commands. The agent uses MQTT and autodiscovery capabilities to automatically create entities on Home Assistant.

## Setup and execution
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -U -r requirements.txt
```

```bash
cp config.sample.yaml config.yaml
python3 src/main.py -c config.yaml
```

## Configuration
- [Sample configuration](config.sample.yaml)
- [Configuration model](src/config.py)
