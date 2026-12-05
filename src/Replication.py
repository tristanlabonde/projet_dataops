import json
import os
import requests

from Index import DATA_DIR
from Config import REPLICATION_TOKEN, LEADER_URL


JOURNAL_FILE = DATA_DIR / "replication.jsonl"
STATE_FILE = DATA_DIR / "replication_state.json"

journal = []


# Journal du Leader

def initialiser_journal(documents, champs):
    JOURNAL_FILE.touch(exist_ok=True)

    journal.clear()

    with open(JOURNAL_FILE, "r", encoding="utf-8") as fichier:
        for ligne in fichier:
            if ligne.strip():
                entree = json.loads(ligne)

                if entree["seq"] != len(journal) + 1:
                    raise ValueError("Journal de réplication incohérent")

                journal.append(entree)

    if not journal:
        append_operation("snapshot", {
            "documents": documents,
            "indexes": champs
        })


def append_operation(operation, payload):
    entree = {
        "seq": len(journal) + 1,
        "operation": operation,
        "payload": payload
    }

    with open(JOURNAL_FILE, "a", encoding="utf-8") as fichier:
        fichier.write(json.dumps(entree) + "\n")
        fichier.flush()
        os.fsync(fichier.fileno())

    journal.append(entree)

    return entree


def get_operations(after):
    return journal[after:]


# Etat du Follower

def get_last_seq():
    if not STATE_FILE.exists():
        return 0

    with open(STATE_FILE, "r", encoding="utf-8") as fichier:
        return json.load(fichier)["last_seq"]


def save_last_seq(seq):
    temporaire = STATE_FILE.with_suffix(".tmp")

    with open(temporaire, "w", encoding="utf-8") as fichier:
        json.dump({"last_seq": seq}, fichier)
        fichier.flush()
        os.fsync(fichier.fileno())

    temporaire.replace(STATE_FILE)


# Récupération des opérations depuis le Leader

def fetch_operations(after):
    response = requests.get(
        f"{LEADER_URL}/replication/log",
        params={"after": after},
        headers={
            "X-Replication-Token": REPLICATION_TOKEN
        },
        timeout=3
    )

    response.raise_for_status()

    return response.json()


# Enregistrement des opérations

def replicate_create(document):
    append_operation("create", document)


def replicate_update(id, modifications):
    append_operation("update", {
        "id": id,
        "modifications": modifications
    })


def replicate_delete(id):
    append_operation("delete", {
        "id": id
    })


def replicate_create_index(champ):
    append_operation("create_index", {
        "champ": champ
    })