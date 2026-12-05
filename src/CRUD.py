import json
from Index import (
    FICHIER,
    refresh_indexes,
    indexes,
    read_index,
    insert_into_indexes,
    remove_from_indexes,
    get_position,
    latest_documents
)

def charger():
    return [
        document
        for document, position in latest_documents().values()
    ]

def sauvegarder(documents):
    temporaire = FICHIER.with_suffix(".tmp")

    with open(temporaire, "w", encoding="utf-8") as fichier:
        for document in documents:
            fichier.write(json.dumps(document) + "\n")

    temporaire.replace(FICHIER)

    refresh_indexes()

def compact():
    documents = charger()

    sauvegarder(documents)

def create(document):
    if "_deleted" in document:
        return False
    if read(document["id"]) is not None:
        return False

    position = append_document(document)

    insert_into_indexes(document, position)

    return True

def read(id):
    if "id" in indexes:
        resultats = read_index("id", id)
        return resultats[0] if resultats else None

    resultat = latest_documents().get(id)

    return resultat[0] if resultat else None

def search(champ, valeur):
    if champ in indexes:
        return read_index(champ, valeur)

    return [
        document
        for document in charger()
        if champ in document and document[champ] == valeur
    ]


def update(id, modifications):
    if "_deleted" in modifications:
        return False
    document = read(id)

    if document is None:
        return False

    if "id" in modifications and modifications["id"] != id:
        return False

    ancienne_position = get_position(id)

    if ancienne_position is None:
        return False

    nouveau_document = document.copy()
    nouveau_document.update(modifications)

    nouvelle_position = append_document(nouveau_document)

    remove_from_indexes(document, ancienne_position)

    insert_into_indexes(nouveau_document, nouvelle_position)

    return True

def delete(id):
    document = read(id)

    if document is None:
        return False

    position = get_position(id)

    if position is None:
        return False

    append_document({
        "id": id,
        "_deleted": True
    })

    remove_from_indexes(document, position)

    return True


def append_document(document):
    with open(FICHIER, "ab") as fichier:
        position = fichier.tell()

        ligne = json.dumps(document) + "\n"

        fichier.write(ligne.encode("utf-8"))

    return position