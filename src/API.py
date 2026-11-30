import json
import re
from contextlib import asynccontextmanager
from secrets import compare_digest

from fastapi import FastAPI, HTTPException, Header
from readerwriterlock import rwlock

from CRUD import create, read, update, delete, charger, compact
from Index import (
    FICHIER,
    load_indexes,
    create_index,
    indexes,
    read_index,
    compact_indexes
)

from Config import ROLE, IS_LEADER, REPLICATION_TOKEN

from Replication import (
    replicate_create,
    replicate_update,
    replicate_delete,
    replicate_create_index
)


lock = rwlock.RWLockFair()


@asynccontextmanager
async def lifespan(app: FastAPI):
    FICHIER.touch(exist_ok=True)

    load_indexes()

    if "id" not in indexes:
        create_index("id")

    yield


app = FastAPI(
    title="NoSQL Database",
    lifespan=lifespan
)


# Vérification des valeurs indexées

def verifier_valeur(valeur):
    if type(valeur) not in (int, float, str):
        raise HTTPException(
            status_code=400,
            detail="Une valeur indexée doit être un nombre ou une chaîne"
        )


def verifier_valeurs_indexees(document):
    for champ, tree in indexes.items():
        if champ not in document:
            continue

        valeur = document[champ]

        verifier_valeur(valeur)

        try:
            tree.get(valeur)
        except TypeError:
            raise HTTPException(
                status_code=400,
                detail=f"Type incompatible avec l'index {champ}"
            )


# Vérification des documents

def verifier_document(document):
    if type(document.get("id")) is not int:
        raise HTTPException(
            status_code=400,
            detail="Le document doit posséder un id entier"
        )

    if "_deleted" in document:
        raise HTTPException(
            status_code=400,
            detail="Le champ _deleted est réservé"
        )

    verifier_valeurs_indexees(document)


def verifier_modifications(id, modifications):
    if "_deleted" in modifications:
        raise HTTPException(
            status_code=400,
            detail="Le champ _deleted est réservé"
        )

    if "id" in modifications:
        if type(modifications["id"]) is not int or modifications["id"] != id:
            raise HTTPException(
                status_code=400,
                detail="Impossible de modifier l'identifiant"
            )

    verifier_valeurs_indexees(modifications)


# Vérification des index

def verifier_champ_index(champ):
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", champ) or champ == "_deleted":
        raise HTTPException(
            status_code=400,
            detail="Nom d'index invalide"
        )


def creer_index_local(champ):
    for document in charger():
        if champ in document:
            verifier_valeur(document[champ])

    try:
        create_index(champ)
    except TypeError:
        raise HTTPException(
            status_code=400,
            detail="Les valeurs du champ ne sont pas comparables"
        )


# Vérification des rôles et de la réplication

def verifier_leader():
    if not IS_LEADER:
        raise HTTPException(
            status_code=403,
            detail="Les écritures doivent passer par le leader"
        )


def verifier_replication(token):
    if IS_LEADER:
        raise HTTPException(
            status_code=403,
            detail="Endpoint réservé aux followers"
        )

    if not REPLICATION_TOKEN or not compare_digest(
        token.encode("utf-8"),
        REPLICATION_TOKEN.encode("utf-8")
    ):
        raise HTTPException(
            status_code=403,
            detail="Token de réplication invalide"
        )


def verifier_resultat_replication(failures):
    if failures:
        raise HTTPException(
            status_code=503,
            detail={
                "message": "Opération effectuée localement, réplication incomplète",
                "failures": failures
            }
        )


def documents_identiques(document1, document2):
    return (
        json.dumps(document1, sort_keys=True)
        == json.dumps(document2, sort_keys=True)
    )


# Replication - CREATE

@app.post("/replication/create", status_code=201)
def replication_create(
    document: dict,
    x_replication_token: str = Header(default="")
):
    verifier_replication(x_replication_token)

    with lock.gen_wlock():
        verifier_document(document)

        document_existant = read(document["id"])

        if documents_identiques(document_existant, document):
            return document

        if not create(document):
            raise HTTPException(
                status_code=409,
                detail="Conflit de réplication"
            )

        return document


# Replication - UPDATE

@app.post("/replication/update/{id}")
def replication_update(
    id: int,
    modifications: dict,
    x_replication_token: str = Header(default="")
):
    verifier_replication(x_replication_token)

    with lock.gen_wlock():
        verifier_modifications(id, modifications)

        document = read(id)

        if document is None:
            raise HTTPException(
                status_code=404,
                detail="Document introuvable sur le follower"
            )

        nouveau_document = document.copy()
        nouveau_document.update(modifications)

        if documents_identiques(document, nouveau_document):
            return document

        if not update(id, modifications):
            raise HTTPException(
                status_code=409,
                detail="Conflit de réplication"
            )

        return read(id)


# Replication - DELETE

@app.post("/replication/delete/{id}")
def replication_delete(
    id: int,
    x_replication_token: str = Header(default="")
):
    verifier_replication(x_replication_token)

    with lock.gen_wlock():
        if read(id) is not None:
            if not delete(id):
                raise HTTPException(
                    status_code=409,
                    detail="Conflit de réplication"
                )

        return {
            "message": "Document supprimé",
            "id": id
        }


# Replication - Création d'un index

@app.post("/replication/indexes/{champ}", status_code=201)
def replication_create_index(
    champ: str,
    x_replication_token: str = Header(default="")
):
    verifier_replication(x_replication_token)

    with lock.gen_wlock():
        verifier_champ_index(champ)

        if champ not in indexes:
            creer_index_local(champ)

        return {
            "message": "Index créé",
            "champ": champ
        }


# Health

@app.get("/health")
def health():
    return {
        "status": "ok",
        "role": ROLE
    }


# CRUD

@app.get("/documents")
def get_documents():
    with lock.gen_rlock():
        return charger()


@app.get("/documents/{id}")
def get_document(id: int):
    with lock.gen_rlock():
        document = read(id)

        if document is None:
            raise HTTPException(
                status_code=404,
                detail="Document introuvable"
            )

        return document


@app.post("/documents", status_code=201)
def create_document(document: dict):
    verifier_leader()

    with lock.gen_wlock():
        verifier_document(document)

        if not create(document):
            raise HTTPException(
                status_code=409,
                detail="Cet identifiant existe déjà"
            )

        failures = replicate_create(document)

        verifier_resultat_replication(failures)

        return document


@app.patch("/documents/{id}")
def update_document(id: int, modifications: dict):
    verifier_leader()

    with lock.gen_wlock():
        verifier_modifications(id, modifications)

        if read(id) is None:
            raise HTTPException(
                status_code=404,
                detail="Document introuvable"
            )

        if not update(id, modifications):
            raise HTTPException(
                status_code=409,
                detail="Modification impossible"
            )

        failures = replicate_update(id, modifications)

        verifier_resultat_replication(failures)

        return read(id)


@app.delete("/documents/{id}")
def delete_document(id: int):
    verifier_leader()

    with lock.gen_wlock():
        if not delete(id):
            raise HTTPException(
                status_code=404,
                detail="Document introuvable"
            )

        failures = replicate_delete(id)

        verifier_resultat_replication(failures)

        return {
            "message": "Document supprimé",
            "id": id
        }


# Gestion des index

@app.get("/indexes")
def get_indexes():
    with lock.gen_rlock():
        return {"indexes": list(indexes.keys())}


@app.post("/indexes/{champ}", status_code=201)
def add_index(champ: str):
    verifier_leader()

    with lock.gen_wlock():
        verifier_champ_index(champ)

        if champ in indexes:
            raise HTTPException(
                status_code=409,
                detail="Cet index existe déjà"
            )

        creer_index_local(champ)

        failures = replicate_create_index(champ)

        verifier_resultat_replication(failures)

        return {
            "message": "Index créé",
            "champ": champ
        }


# Recherche indexée

@app.get("/search")
def search(champ: str, valeur: str):
    with lock.gen_rlock():
        if champ not in indexes:
            raise HTTPException(
                status_code=404,
                detail="Index inexistant"
            )

        try:
            valeur = json.loads(valeur)
        except json.JSONDecodeError:
            raise HTTPException(
                status_code=400,
                detail="La valeur doit être au format JSON"
            )

        verifier_valeur(valeur)

        try:
            return read_index(champ, valeur)
        except TypeError:
            raise HTTPException(
                status_code=400,
                detail="Type incompatible avec l'index"
            )


# Compactage

@app.post("/compact")
def compact_documents():
    with lock.gen_wlock():
        compact()

        return {"message": "Documents et index compactés"}


@app.post("/compact/indexes")
def compact_indexes_endpoint():
    with lock.gen_wlock():
        compact_indexes()

        return {"message": "Index compactés"}