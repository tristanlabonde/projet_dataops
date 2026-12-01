import json

from contextlib import asynccontextmanager
from secrets import compare_digest
from threading import Thread, Event
import socket

from fastapi import FastAPI, HTTPException, Header, Query, Body, Path
from fastapi.responses import JSONResponse


from CRUD import (
    create,
    read,
    update,
    delete,
    charger,
    compact
)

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
    replicate_create_index,
    initialiser_journal,
    get_operations
)

from Synchronization import synchroniser

from Validation import (
    ValidationError,
    verifier_document,
    verifier_modifications,
    verifier_champ_index,
    verifier_creation_index,
    verifier_valeur
)

from Concurrency import lock


# Initialisation de l'application

@asynccontextmanager
async def lifespan(app: FastAPI):
    FICHIER.touch(exist_ok=True)

    load_indexes()

    if "id" not in indexes:
        create_index("id")

    stop_event = Event()
    thread = None

    if IS_LEADER:
        initialiser_journal(
            charger(),
            list(indexes.keys())
        )
    else:
        thread = Thread(
            target=synchroniser,
            args=(stop_event,),
            daemon=True
        )

        thread.start()

    try:
        yield

    finally:
        stop_event.set()

        if thread is not None:
            thread.join(timeout=4)


app = FastAPI(
    title="NoSQL Database",
    description="""
Base de données NoSQL documentaire distribuée.

Fonctionnalités :
- CRUD sur des documents JSON.
- Indexation avec des BTree.
- Stockage persistant JSONL.
- Compactage des documents et des index.
- Réplication asynchrone Leader-Followers en Full Pull.

Les écritures clientes doivent passer par le Leader.
Les documents sont répliqués automatiquement sur les Followers.
    """,
    version="1.0.0",
    lifespan=lifespan,
    openapi_tags=[
        {
            "name": "Health",
            "description": "État de l'instance."
        },
        {
            "name": "Documents",
            "description": "Gestion des documents JSON."
        },
        {
            "name": "Index",
            "description": "Création et utilisation des index BTree."
        },
        {
            "name": "Compactage",
            "description": "Optimisation du stockage local."
        },
        {
            "name": "Réplication",
            "description": "Communication interne Leader-Followers."
        }
    ]
)

@app.middleware("http")
async def ajouter_identite_instance(request, call_next):
    response = await call_next(request)

    response.headers["X-Pod-Name"] = socket.gethostname()
    response.headers["X-Role"] = ROLE

    return response

# Gestion des erreurs

@app.exception_handler(ValidationError)
async def validation_error_handler(request, exc):
    return JSONResponse(
        status_code=400,
        content={"detail": str(exc)}
    )


# Authentification et rôles

def verifier_leader():
    if not IS_LEADER:
        raise HTTPException(
            status_code=403,
            detail="Les écritures doivent passer par le leader"
        )


def verifier_token(token):
    if not REPLICATION_TOKEN or not compare_digest(
        token.encode("utf-8"),
        REPLICATION_TOKEN.encode("utf-8")
    ):
        raise HTTPException(
            status_code=403,
            detail="Token de réplication invalide"
        )


# Health

# Health

@app.get(
    "/health",
    tags=["Health"],
    summary="Vérifier l'état de l'instance"
)
def health():
    """
    Retourne l'état et le rôle de l'instance interrogée.
    """
    return {
        "status": "ok",
        "role": ROLE
    }


# CRUD

@app.get(
    "/documents",
    tags=["Documents"],
    summary="Lister les documents"
)
def get_documents():
    """
    Retourne tous les documents actifs de l'instance.

    Les documents supprimés et les anciennes versions
    ne sont pas retournés.
    """
    with lock.gen_rlock():
        return charger()


@app.get(
    "/documents/{id}",
    tags=["Documents"],
    summary="Récupérer un document",
    responses={
        404: {"description": "Document introuvable"}
    }
)
def get_document(
    id: int = Path(
        description="Identifiant du document",
        examples=[1]
    )
):
    """
    Recherche un document à partir de son identifiant unique.
    """
    with lock.gen_rlock():
        document = read(id)

        if document is None:
            raise HTTPException(
                status_code=404,
                detail="Document introuvable"
            )

        return document


@app.post(
    "/documents",
    tags=["Documents"],
    summary="Créer un document",
    status_code=201,
    responses={
        400: {"description": "Document invalide"},
        403: {"description": "Écriture réservée au Leader"},
        409: {"description": "Identifiant déjà utilisé"}
    }
)
def create_document(
    document: dict = Body(
        ...,
        openapi_examples={
            "personne": {
                "summary": "Créer une personne",
                "value": {
                    "id": 1,
                    "nom": "Alice",
                    "age": 22,
                    "ville": "Bordeaux"
                }
            },
            "produit": {
                "summary": "Créer un produit",
                "value": {
                    "id": 2,
                    "nom": "Ordinateur",
                    "prix": 899.99,
                    "stock": 10
                }
            },
            "document_imbrique": {
                "summary": "Document avec des objets imbriqués",
                "value": {
                    "id": 3,
                    "nom": "Bob",
                    "adresse": {
                        "ville": "Paris",
                        "codePostal": "75001"
                    },
                    "langages": ["Python", "Java"]
                }
            }
        }
    )
):
    """
    Crée un document JSON de structure libre.

    Contraintes :
    - Le champ `id` est obligatoire, entier et unique.
    - Le champ `_deleted` est réservé au moteur de stockage.
    - Les valeurs indexées doivent être compatibles avec
      les index existants.

    L'opération est ensuite enregistrée dans le journal
    de réplication.
    """
    verifier_leader()

    with lock.gen_wlock():
        verifier_document(document, indexes)

        if not create(document):
            raise HTTPException(
                status_code=409,
                detail="Cet identifiant existe déjà"
            )

        replicate_create(document)

        return document


@app.patch(
    "/documents/{id}",
    tags=["Documents"],
    summary="Modifier un document",
    responses={
        400: {"description": "Modifications invalides"},
        403: {"description": "Écriture réservée au Leader"},
        404: {"description": "Document introuvable"},
        409: {"description": "Modification impossible"}
    }
)
def update_document(
    id: int = Path(
        description="Identifiant du document à modifier",
        examples=[1]
    ),
    modifications: dict = Body(
        ...,
        openapi_examples={
            "modifier": {
                "summary": "Modifier un champ existant",
                "value": {
                    "age": 25
                }
            },
            "ajouter": {
                "summary": "Ajouter un nouveau champ",
                "value": {
                    "profession": "Développeur"
                }
            },
            "multiple": {
                "summary": "Modifier plusieurs champs",
                "value": {
                    "age": 26,
                    "ville": "Paris"
                }
            }
        }
    )
):
    """
    Modifie partiellement un document existant.

    Les champs absents de la requête sont conservés.
    De nouveaux champs peuvent être ajoutés.

    L'identifiant du document ne peut pas être modifié.
    """
    verifier_leader()

    with lock.gen_wlock():
        verifier_modifications(id, modifications, indexes)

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

        replicate_update(id, modifications)

        return read(id)


@app.delete(
    "/documents/{id}",
    tags=["Documents"],
    summary="Supprimer un document",
    responses={
        403: {"description": "Écriture réservée au Leader"},
        404: {"description": "Document introuvable"}
    }
)
def delete_document(
    id: int = Path(
        description="Identifiant du document à supprimer",
        examples=[1]
    )
):
    """
    Effectue une suppression logique du document.

    Un tombstone est ajouté au fichier JSONL.
    Les anciennes données seront physiquement supprimées
    lors du prochain compactage.
    """
    verifier_leader()

    with lock.gen_wlock():
        if not delete(id):
            raise HTTPException(
                status_code=404,
                detail="Document introuvable"
            )

        replicate_delete(id)

        return {
            "message": "Document supprimé",
            "id": id
        }


# Gestion des index

@app.get(
    "/indexes",
    tags=["Index"],
    summary="Lister les index"
)
def get_indexes():
    """
    Retourne les noms des champs actuellement indexés.

    L'index sur le champ `id` est créé automatiquement
    au démarrage.
    """
    with lock.gen_rlock():
        return {"indexes": list(indexes.keys())}


@app.post(
    "/indexes/{champ}",
    tags=["Index"],
    summary="Créer un index BTree",
    status_code=201,
    responses={
        400: {"description": "Champ ou valeurs incompatibles"},
        403: {"description": "Création réservée au Leader"},
        409: {"description": "Index déjà existant"}
    }
)
def add_index(
    champ: str = Path(
        description="Nom du champ à indexer",
        examples=["age"]
    )
):
    """
    Crée un index BTree sur un champ des documents.

    Les valeurs présentes doivent être :
    - Des nombres entiers ou flottants.
    - Ou des chaînes de caractères.

    Les nombres et les chaînes ne peuvent pas être
    mélangés dans un même index.

    Les documents ne possédant pas ce champ sont ignorés.
    """
    verifier_leader()

    with lock.gen_wlock():
        verifier_champ_index(champ)

        if champ in indexes:
            raise HTTPException(
                status_code=409,
                detail="Cet index existe déjà"
            )

        verifier_creation_index(champ, charger())

        create_index(champ)

        replicate_create_index(champ)

        return {
            "message": "Index créé",
            "champ": champ
        }


# Recherche indexée

@app.get(
    "/search",
    tags=["Index"],
    summary="Rechercher des documents via un index",
    responses={
        400: {"description": "Valeur JSON ou type invalide"},
        404: {"description": "Index inexistant"}
    }
)
def search(
    champ: str = Query(
        ...,
        description="Nom du champ indexé",
        examples=["age"]
    ),
    valeur: str = Query(
        ...,
        description="Valeur recherchée au format JSON",
        openapi_examples={
            "entier": {
                "summary": "Nombre entier",
                "value": "22"
            },
            "flottant": {
                "summary": "Nombre flottant",
                "value": "899.99"
            },
            "chaine": {
                "summary": "Chaîne de caractères",
                "value": '"Alice"'
            }
        }
    )
):
    """
    Recherche les documents correspondant exactement
    à une valeur indexée.

    Le champ doit préalablement posséder un index.

    Exemples :
    - champ = age, valeur = 22
    - champ = nom, valeur = "Alice"

    Les chaînes de caractères doivent être entourées
    de guillemets JSON.
    """
    with lock.gen_rlock():
        if champ not in indexes:
            raise HTTPException(
                status_code=404,
                detail="Index inexistant"
            )

        try:
            valeur = json.loads(valeur)
        except json.JSONDecodeError:
            raise ValidationError(
                "La valeur doit être au format JSON"
            )

        verifier_valeur(valeur)

        try:
            return read_index(champ, valeur)
        except TypeError:
            raise ValidationError(
                "Type incompatible avec l'index"
            )


# Compactage

@app.post(
    "/compact",
    tags=["Compactage"],
    summary="Compacter les documents"
)
def compact_documents():
    """
    Réécrit le fichier JSONL en conservant uniquement
    les documents actifs.

    Supprime les anciennes versions et les tombstones.
    Reconstruit les index à partir des nouvelles positions.

    Cette opération concerne uniquement l'instance interrogée.
    """
    with lock.gen_wlock():
        compact()

        return {"message": "Documents et index compactés"}


@app.post(
    "/compact/indexes",
    tags=["Compactage"],
    summary="Compacter les index"
)
def compact_indexes_endpoint():
    """
    Réécrit les fichiers d'index à partir des BTree
    actuellement chargés en mémoire.

    Supprime l'historique des modifications incrémentales
    des index sans modifier les documents.

    Cette opération concerne uniquement l'instance interrogée.
    """
    with lock.gen_wlock():
        compact_indexes()

        return {"message": "Index compactés"}


# Réplication

@app.get(
    "/replication/log",
    tags=["Réplication"],
    summary="Récupérer les opérations de réplication",
    responses={
        403: {"description": "Token invalide ou instance non Leader"}
    }
)
def replication_log(
    after: int = Query(
        default=0,
        ge=0,
        description="Dernière séquence appliquée par le Follower"
    ),
    x_replication_token: str = Header(
        default="",
        description="Token partagé de réplication"
    )
):
    """
    Retourne toutes les opérations de réplication
    postérieures à la séquence indiquée.

    Cet endpoint est utilisé par les Followers
    pour leur synchronisation automatique.

    Une séquence égale à 0 permet de récupérer
    l'intégralité du journal, snapshot initial compris.
    """
    verifier_leader()
    verifier_token(x_replication_token)

    with lock.gen_rlock():
        return get_operations(after)