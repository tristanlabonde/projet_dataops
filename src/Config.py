import os

ROLE = os.getenv("ROLE", "leader")
IS_LEADER = ROLE == "leader"

REPLICATION_TOKEN = os.getenv("REPLICATION_TOKEN", "")
LEADER_URL = os.getenv("LEADER_URL", "http://leader:8000")