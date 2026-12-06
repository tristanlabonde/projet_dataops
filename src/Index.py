import json
import pickle
from BTrees.OOBTree import OOBTree
from PartitionCommon import DATA_DIR, PARTITION_DIR

INDEX_DIR = DATA_DIR / "indexes"

indexes = {}

DATA_DIR.mkdir(parents=True, exist_ok=True)
INDEX_DIR.mkdir(parents=True, exist_ok=True)

def save_index(field):
    INDEX_DIR.mkdir(exist_ok=True)

    path = INDEX_DIR / f"{field}.pkl"
    tmp = path.with_suffix(".tmp")

    with open(tmp, "wb") as file:
        pickle.dump(indexes[field], file)

    tmp.replace(path)

def compact_indexes():
    for field in indexes:
        save_index(field)

def load_indexes():
    INDEX_DIR.mkdir(exist_ok=True)

    indexes.clear()

    for path in INDEX_DIR.glob("*.pkl"):
        with open(path, "rb") as file:
            taille = path.stat().st_size

            tree = pickle.load(file)

            while file.tell() < taille:
                operation, key, location = pickle.load(file)

                apply_index_change(
                    tree, operation, key, location
                )

            indexes[path.stem] = tree

def append_index_change(field, operation, key, location):
    with open(INDEX_DIR / f"{field}.pkl", "ab") as file:
        pickle.dump((operation, key, location), file)

def apply_index_change(tree, operation, key, location):
    if operation == "insert":
        if key not in tree:
            tree[key] = []

        if location not in tree[key]:
            tree[key].append(location)
            return True

    elif operation == "remove":
        if key in tree and location in tree[key]:
            tree[key].remove(location)

            if not tree[key]:
                del tree[key]

            return True

    else:
        raise ValueError(f"Operation inconnue : {operation}")

    return False

def create_index(field):
    tree = OOBTree()

    for document, location in latest_documents().values():
        if field in document:
            key = document[field]

            if key not in tree:
                tree[key] = []

            tree[key].append(location)

    indexes[field] = tree
    save_index(field)

    return tree

def read_index(field, value):
    index = indexes[field]

    locations = index.get(value, [])
    documents = []

    for file_path, position in locations:
        with open(PARTITION_DIR / file_path, "rb") as file:
            file.seek(position)

            line = file.readline()

            documents.append(json.loads(line))

    return documents

def insert_into_indexes(document, location):
    for field, tree in indexes.items():
        if field not in document:
            continue

        key = document[field]

        if apply_index_change(tree, "insert", key, location):
            append_index_change(field, "insert", key, location)

def refresh_indexes():
    for field in list(indexes.keys()):
        create_index(field)

def remove_from_indexes(document, location):
    for field, tree in indexes.items():
        if field not in document:
            continue

        key = document[field]

        if apply_index_change(tree, "remove", key, location):
            append_index_change(field, "remove", key, location)

def get_location(id):
    if "id" in indexes:
        locations = indexes["id"].get(id, [])
        return locations[0] if locations else None

    result = latest_documents().get(id)

    return result[1] if result else None

def latest_documents():
    documents = {}

    if not PARTITION_DIR.is_dir():
        return documents

    for file_path in PARTITION_DIR.glob("documents_*.jsonl"):
        with open(file_path, "rb") as file:
            while True:
                position = file.tell()
                line = file.readline()

                if not line:
                    break

                if not line.strip():
                    continue

                document = json.loads(line)

                if document.get("_deleted") is True:
                    documents.pop(document["id"], None)
                else:
                    relative_path = file_path.relative_to(PARTITION_DIR)
                    documents[document["id"]] = (
                        document,
                        (relative_path, position)
                    )

    return documents