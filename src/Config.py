import os

ROLE = os.getenv("ROLE", "leader")

IS_LEADER = ROLE == "leader"

FOLLOWERS = [
    url.strip()
    for url in os.getenv("FOLLOWERS", "").split(",")
    if url.strip()
]

REPLICATION_TOKEN = os.getenv("REPLICATION_TOKEN", "")