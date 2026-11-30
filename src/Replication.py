import requests

from Config import FOLLOWERS, REPLICATION_TOKEN


def replicate(operation, payload):
    failures = []

    for follower in FOLLOWERS:
        try:
            response = requests.post(
                f"{follower}/replication/{operation}",
                json=payload,
                headers={
                    "X-Replication-Token": REPLICATION_TOKEN
                },
                timeout=3
            )

            response.raise_for_status()

        except requests.RequestException:
            failures.append(follower)

    return failures


def replicate_create(document):
    return replicate("create", document)


def replicate_update(id, modifications):
    return replicate(f"update/{id}", modifications)


def replicate_delete(id):
    return replicate(f"delete/{id}", {})


def replicate_create_index(champ):
    return replicate(f"indexes/{champ}", {})