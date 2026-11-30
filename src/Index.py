import json
import pickle
from pathlib import Path
from BTrees.OOBTree import OOBTree

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"

FICHIER = DATA_DIR / "documents.jsonl"
DOSSIER_INDEX = DATA_DIR / "indexes"

indexes = {}

DATA_DIR.mkdir(parents=True, exist_ok=True)
DOSSIER_INDEX.mkdir(parents=True, exist_ok=True)

def save_index(champ):
    DOSSIER_INDEX.mkdir(exist_ok=True)

    chemin = DOSSIER_INDEX / f"{champ}.pkl"
    temporaire = chemin.with_suffix(".tmp")

    with open(temporaire, "wb") as fichier:
        pickle.dump(indexes[champ], fichier)

    temporaire.replace(chemin)

def compact_indexes():
    for champ in indexes:
        save_index(champ)

def load_indexes():
    DOSSIER_INDEX.mkdir(exist_ok=True)

    indexes.clear()

    for chemin in DOSSIER_INDEX.glob("*.pkl"):
        with open(chemin, "rb") as fichier:
            taille = chemin.stat().st_size

            tree = pickle.load(fichier)

            while fichier.tell() < taille:
                operation, cle, position = pickle.load(fichier)

                apply_index_change(
                    tree, operation, cle, position
                )

            indexes[chemin.stem] = tree

def append_index_change(champ, operation, cle, position):
    with open(DOSSIER_INDEX / f"{champ}.pkl", "ab") as fichier:
        pickle.dump((operation, cle, position), fichier)

def apply_index_change(tree, operation, cle, position):
    if operation == "insert":
        if cle not in tree:
            tree[cle] = []

        if position not in tree[cle]:
            tree[cle].append(position)
            return True

    elif operation == "remove":
        if cle in tree and position in tree[cle]:
            tree[cle].remove(position)

            if not tree[cle]:
                del tree[cle]

            return True

    else:
        raise ValueError(f"Operation inconnue : {operation}")

    return False

def create_index(champ):
    tree = OOBTree()

    for document, position in latest_documents().values():
        if champ in document:
            cle = document[champ]

            if cle not in tree:
                tree[cle] = []

            tree[cle].append(position)

    indexes[champ] = tree
    save_index(champ)

    return tree

def read_index(champ, valeur):
    index = indexes[champ]

    positions = index.get(valeur, [])
    documents = []

    with open(FICHIER, "rb") as fichier:
        for position in positions:
            fichier.seek(position)

            ligne = fichier.readline()

            documents.append(json.loads(ligne))

    return documents

def insert_into_indexes(document, position):
    for champ, tree in indexes.items():
        if champ not in document:
            continue

        cle = document[champ]

        if apply_index_change(tree, "insert", cle, position):
            append_index_change(champ, "insert", cle, position)

def refresh_indexes():
    for champ in list(indexes.keys()):
        create_index(champ)

def remove_from_indexes(document, position):
    for champ, tree in indexes.items():
        if champ not in document:
            continue

        cle = document[champ]

        if apply_index_change(tree, "remove", cle, position):
            append_index_change(champ, "remove", cle, position)

def get_position(id):
    if "id" in indexes:
        positions = indexes["id"].get(id, [])
        return positions[0] if positions else None

    resultat = latest_documents().get(id)

    return resultat[1] if resultat else None

def latest_documents():
    documents = {}

    if not FICHIER.exists():
        return documents

    with open(FICHIER, "rb") as fichier:
        while True:
            position = fichier.tell()
            ligne = fichier.readline()

            if not ligne:
                break

            if not ligne.strip():
                continue

            document = json.loads(ligne)

            if document.get("_deleted") is True:
                documents.pop(document["id"], None)
            else:
                documents[document["id"]] = (document, position)

    return documents