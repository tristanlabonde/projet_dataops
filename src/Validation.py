import re


class ValidationError(ValueError):
    pass


def verifier_valeur(valeur):
    if type(valeur) not in (int, float, str):
        raise ValidationError(
            "Une valeur indexée doit être un nombre ou une chaîne"
        )


def verifier_valeurs_indexees(document, indexes):
    for champ, tree in indexes.items():
        if champ not in document:
            continue

        valeur = document[champ]

        verifier_valeur(valeur)

        try:
            tree.get(valeur)
        except TypeError:
            raise ValidationError(
                f"Type incompatible avec l'index {champ}"
            )


def verifier_document(document, indexes):
    if type(document.get("id")) is not int:
        raise ValidationError(
            "Le document doit posséder un id entier"
        )

    if "_deleted" in document:
        raise ValidationError(
            "Le champ _deleted est réservé"
        )

    verifier_valeurs_indexees(document, indexes)


def verifier_modifications(id, modifications, indexes):
    if "_deleted" in modifications:
        raise ValidationError(
            "Le champ _deleted est réservé"
        )

    if "id" in modifications:
        if type(modifications["id"]) is not int or modifications["id"] != id:
            raise ValidationError(
                "Impossible de modifier l'identifiant"
            )

    verifier_valeurs_indexees(modifications, indexes)


def verifier_champ_index(champ):
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", champ) or champ == "_deleted":
        raise ValidationError("Nom d'index invalide")


def verifier_creation_index(champ, documents):
    types = set()

    for document in documents:
        if champ not in document:
            continue

        valeur = document[champ]

        verifier_valeur(valeur)

        if isinstance(valeur, str):
            types.add("string")
        else:
            types.add("number")

    if len(types) > 1:
        raise ValidationError(
            "Les valeurs du champ ne sont pas comparables"
        )