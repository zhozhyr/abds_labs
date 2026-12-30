import json
import os
from pathlib import Path

home = Path(os.environ["AIRFLOW_HOME"])
passwords = {os.environ["AIRFLOW_USER"]: os.environ["AIRFLOW_PASSWORD"]}
connections = {
    "energosbyt_ch": {
        "conn_type": "generic",
        "host": os.environ["CLICKHOUSE_INTERNAL_HOST"],
        "port": int(os.environ["CLICKHOUSE_INTERNAL_HTTP_PORT"]),
        "login": os.environ["CLICKHOUSE_USER"],
        "password": os.environ["CLICKHOUSE_PASSWORD"],
        "schema": os.environ["CLICKHOUSE_DATABASE"],
    }
}

(home / "passwords.json").write_text(json.dumps(passwords), encoding="utf-8")
(home / "connections.json").write_text(json.dumps(connections), encoding="utf-8")
