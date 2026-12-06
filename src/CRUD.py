import json
from Index import (
    PARTITION_DIR,
    refresh_indexes,
    indexes,
    read_index,
    insert_into_indexes,
    remove_from_indexes,
    get_location,
    latest_documents
)
from PartitionCommon import (
    get_file_path_by_id
)

def charger():
    return [
        document
        for document, location in latest_documents().values()
    ]

def sauvegarder(documents):
    PARTITION_DIR.mkdir(parents=True, exist_ok=True)

    documents_per_file = {}

    for document in documents:
        id = document["id"]
        file_path = get_file_path_by_id(id)
        if file_path not in documents_per_file:
            documents_per_file[file_path] = []

        documents_per_file[file_path].append(document)

    existing_files = set(PARTITION_DIR.glob("documents_*.jsonl"))

    for file_path, documents in documents_per_file.items():
        tmp = file_path.with_suffix(".tmp")

        with open(tmp, "w", encoding="utf-8") as fichier:
            for document in documents:
                fichier.write(json.dumps(document) + "\n")

        tmp.replace(file_path)

    for file_path in existing_files - set(documents_per_file.keys()):
        file_path.unlink()

    refresh_indexes()

def compact():
    documents = charger()

    sauvegarder(documents)


def create(document):
    if "_deleted" in document:
        return False
    if read(document["id"]) is not None:
        return False

    location = append_document(document)

    insert_into_indexes(document, location)

    return True

def read(id):
    if "id" in indexes:
        results = read_index("id", id)
        return results[0] if results else None

    result = latest_documents().get(id)

    return result[0] if result else None

def search(field, value):
    if field in indexes:
        return read_index(field, value)

    return [
        document
        for document in charger()
        if field in document and document[field] == value
    ]


def update(id, modifications):
    if "_deleted" in modifications:
        return False
    document = read(id)

    if document is None:
        return False

    if "id" in modifications and modifications["id"] != id:
        return False

    location = get_location(id)

    if location is None:
        return False

    new_document = document.copy()
    new_document.update(modifications)

    new_location = append_document(new_document)

    remove_from_indexes(document, location)

    insert_into_indexes(new_document, new_location)

    return True

def delete(id):
    document = read(id)

    if document is None:
        return False

    location = get_location(id)

    if location is None:
        return False

    append_document({
        "id": id,
        "_deleted": True
    })

    remove_from_indexes(document, location)

    return True


def append_document(document):
    id = document["id"]
    file_path = get_file_path_by_id(id)
    PARTITION_DIR.mkdir(parents=True, exist_ok=True)

    with open(file_path, "ab") as file:
        position = file.tell()

        line = json.dumps(document) + "\n"

        file.write(line.encode("utf-8"))

    return (file_path.relative_to(PARTITION_DIR), position)