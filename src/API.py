import json
import re
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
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


# Health

@app.get("/health")
def health():
    return {"status": "ok"}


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
    with lock.gen_wlock():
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

        if not create(document):
            raise HTTPException(
                status_code=409,
                detail="Cet identifiant existe déjà"
            )

        return document


@app.patch("/documents/{id}")
def update_document(id: int, modifications: dict):
    with lock.gen_wlock():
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

        if read(id) is None:
            raise HTTPException(
                status_code=404,
                detail="Document introuvable"
            )

        verifier_valeurs_indexees(modifications)

        if not update(id, modifications):
            raise HTTPException(
                status_code=409,
                detail="Modification impossible"
            )

        return read(id)


@app.delete("/documents/{id}")
def delete_document(id: int):
    with lock.gen_wlock():
        if not delete(id):
            raise HTTPException(
                status_code=404,
                detail="Document introuvable"
            )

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
    with lock.gen_wlock():
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", champ) or champ == "_deleted":
            raise HTTPException(
                status_code=400,
                detail="Nom d'index invalide"
            )

        if champ in indexes:
            raise HTTPException(
                status_code=409,
                detail="Cet index existe déjà"
            )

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