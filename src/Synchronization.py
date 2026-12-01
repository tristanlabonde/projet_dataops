import json
import logging

from CRUD import (
    create,
    read,
    update,
    delete,
    charger,
    sauvegarder
)

from Index import (
    DOSSIER_INDEX,
    indexes,
    create_index
)

from Replication import (
    get_last_seq,
    save_last_seq,
    fetch_operations
)

from Validation import (
    verifier_document,
    verifier_modifications,
    verifier_champ_index,
    verifier_creation_index,
    ValidationError
)

from Concurrency import lock


logger = logging.getLogger(__name__)


class ReplicationConflict(Exception):
    def __init__(self, detail):
        self.detail = detail
        super().__init__(detail)


def documents_identiques(document1, document2):
    return (
        json.dumps(document1, sort_keys=True)
        == json.dumps(document2, sort_keys=True)
    )


def appliquer_snapshot(payload):
    documents = payload["documents"]
    champs = payload["indexes"]

    indexes.clear()

    sauvegarder(documents)

    for champ in champs:
        create_index(champ)

    for chemin in DOSSIER_INDEX.glob("*.pkl"):
        if chemin.stem not in champs:
            chemin.unlink()


def appliquer_create(document):
    verifier_document(document, indexes)

    document_existant = read(document["id"])

    if documents_identiques(document_existant, document):
        return

    if not create(document):
        raise ReplicationConflict("Conflit de création")


def appliquer_update(id, modifications):
    verifier_modifications(id, modifications, indexes)

    document = read(id)

    if document is None:
        raise ReplicationConflict("Document manquant")

    nouveau_document = document.copy()
    nouveau_document.update(modifications)

    if documents_identiques(document, nouveau_document):
        return

    if not update(id, modifications):
        raise ReplicationConflict("Conflit de modification")


def appliquer_delete(id):
    if read(id) is not None:
        if not delete(id):
            raise ReplicationConflict("Conflit de suppression")


def appliquer_create_index(champ):
    verifier_champ_index(champ)

    if champ not in indexes:
        verifier_creation_index(champ, charger())

        create_index(champ)


def appliquer_operation(entree):
    with lock.gen_wlock():
        seq = entree["seq"]
        operation = entree["operation"]
        payload = entree["payload"]

        last_seq = get_last_seq()

        # Opération déjà appliquée
        if seq <= last_seq:
            return last_seq

        # Une opération précédente est manquante
        if seq != last_seq + 1:
            raise ReplicationConflict({
                "message": "Opération manquante",
                "expected": last_seq + 1,
                "received": seq
            })

        if operation == "snapshot":
            appliquer_snapshot(payload)

        elif operation == "create":
            appliquer_create(payload)

        elif operation == "update":
            appliquer_update(
                payload["id"],
                payload["modifications"]
            )

        elif operation == "delete":
            appliquer_delete(payload["id"])

        elif operation == "create_index":
            appliquer_create_index(payload["champ"])

        else:
            raise ValidationError("Opération inconnue")

        save_last_seq(seq)

        return seq


def synchroniser(stop_event):
    while not stop_event.is_set():
        try:
            with lock.gen_rlock():
                last_seq = get_last_seq()

            operations = fetch_operations(last_seq)

            for entree in operations:
                if stop_event.is_set():
                    break

                appliquer_operation(entree)

            if operations and not stop_event.is_set():
                logger.info("Synchronisation terminée")

        except Exception as erreur:
            logger.warning(
                "Synchronisation impossible : %s",
                erreur
            )

        stop_event.wait(2)