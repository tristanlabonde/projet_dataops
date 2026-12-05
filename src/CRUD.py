import json
from Index import refresh_indexes, indexes, read_index
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parents[1]
PARTITIONS_DIR = ROOT_DIR / "data" / "partitions"
PARTITION_SIZE = 100


def partition_path(document_id):
    start = ((document_id - 1) // PARTITION_SIZE) * PARTITION_SIZE + 1
    end = start + PARTITION_SIZE - 1
    return PARTITIONS_DIR / f"documents_{start:04d}_{end:04d}.json"


def _charger(fichier):
    try:
        with fichier.open(encoding="utf-8") as file:
            return json.load(file)
    except FileNotFoundError:
        return []


def charger(document_id=None):
    if document_id is not None:
        return _charger(partition_path(document_id))

    documents = []
    for fichier in sorted(PARTITIONS_DIR.glob("documents_*.json")):
        documents.extend(_charger(fichier))
    return documents


def sauvegarder(documents, fichier):
    fichier.parent.mkdir(parents=True, exist_ok=True)
    with fichier.open("w", encoding="utf-8") as file:
        json.dump(documents, file, ensure_ascii=False, indent=2)
        file.write("\n")


    refresh_indexes()

def create(document):
    documents = charger(document["id"])

    for doc in documents:
        if doc["id"] == document["id"]:
            return False

    documents.append(document)
    sauvegarder(documents, partition_path(document["id"]))

    return True

def read(id):
    if "id" in indexes:
        resultats = read_index("id", id)
        return resultats[0] if resultats else None

    for document in charger(id):
        if document["id"] == id:
            return document
    return None


def update(id, modifications):
    documents = charger(id)
    for document in documents:
        if document["id"] == id:
            document.update(modifications)
            sauvegarder(documents, partition_path(id))
            return True
    return False


def delete(id):
    documents = charger(id)
    for document in documents:
        if document["id"] == id:
            documents.remove(document)
            sauvegarder(documents, partition_path(id))
            return True
    return False
