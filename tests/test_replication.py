import pytest

import CRUD
import Index
import Replication
import Synchronization


def test_initial_snapshot():
    documents = [{"id": 1, "nom": "Alice"}]

    Replication.initialiser_journal(
        documents,
        ["id", "nom"]
    )

    assert Replication.get_operations(0) == [
        {
            "seq": 1,
            "operation": "snapshot",
            "payload": {
                "documents": documents,
                "indexes": ["id", "nom"]
            }
        }
    ]


def test_sequence_numbers():
    Replication.initialiser_journal([], ["id"])

    Replication.replicate_create({"id": 1})
    Replication.replicate_update(1, {"age": 25})
    Replication.replicate_delete(1)

    operations = Replication.get_operations(0)

    assert [op["seq"] for op in operations] == [
        1, 2, 3, 4
    ]


def test_get_missing_operations():
    Replication.initialiser_journal([], ["id"])

    Replication.replicate_create({"id": 1})
    Replication.replicate_create({"id": 2})

    operations = Replication.get_operations(2)

    assert len(operations) == 1
    assert operations[0]["seq"] == 3
    assert operations[0]["payload"] == {"id": 2}


def test_journal_persistence():
    Replication.initialiser_journal([], ["id"])

    Replication.replicate_create({"id": 1})

    operations = Replication.get_operations(0)

    # Simulation d'un redémarrage du Leader

    Replication.journal.clear()

    Replication.initialiser_journal([], ["id"])

    assert Replication.get_operations(0) == operations

    Replication.replicate_create({"id": 2})

    assert Replication.get_operations(0)[-1]["seq"] == 3


def test_apply_snapshot():
    Replication.initialiser_journal(
        [{"id": 1, "nom": "Alice"}],
        ["id", "nom"]
    )

    snapshot = Replication.get_operations(0)[0]

    Synchronization.appliquer_operation(snapshot)

    assert CRUD.read(1) == {
        "id": 1,
        "nom": "Alice"
    }

    assert "nom" in Index.indexes
    assert Replication.get_last_seq() == 1


def test_duplicate_operation(database):
    Replication.initialiser_journal([], ["id"])

    Replication.replicate_create({"id": 1})

    snapshot, operation = Replication.get_operations(0)

    Synchronization.appliquer_operation(snapshot)
    Synchronization.appliquer_operation(operation)

    partition_dir = database / "partitions"
    contenu_avant = {
        fichier.name: fichier.read_bytes()
        for fichier in partition_dir.glob("documents_*.jsonl")
    }

    # Application de la même opération une deuxième fois

    Synchronization.appliquer_operation(operation)

    contenu_apres = {
        fichier.name: fichier.read_bytes()
        for fichier in partition_dir.glob("documents_*.jsonl")
    }
    assert contenu_apres == contenu_avant
    assert Replication.get_last_seq() == 2


def test_missing_sequence():
    Replication.initialiser_journal([], ["id"])

    Replication.replicate_create({"id": 1})

    operation = Replication.get_operations(1)[0]

    # On essaie d'appliquer la séquence 2 sans la séquence 1

    with pytest.raises(Synchronization.ReplicationConflict):
        Synchronization.appliquer_operation(operation)

    assert Replication.get_last_seq() == 0
    assert CRUD.charger() == []


def test_resynchronization():
    Replication.initialiser_journal([], ["id"])

    Replication.replicate_create({"id": 1, "age": 22})

    # Synchronisation initiale du Follower

    for operation in Replication.get_operations(0):
        Synchronization.appliquer_operation(operation)

    assert Replication.get_last_seq() == 2

    # Nouvelles opérations pendant l'absence du Follower

    Replication.replicate_update(1, {"age": 25})
    Replication.replicate_create({"id": 2, "age": 30})
    Replication.replicate_create_index("age")
    Replication.replicate_delete(2)

    # Simulation d'un redémarrage du Follower

    Index.indexes.clear()
    Index.load_indexes()

    # Récupération des opérations manquantes

    last_seq = Replication.get_last_seq()

    for operation in Replication.get_operations(last_seq):
        Synchronization.appliquer_operation(operation)

    assert Replication.get_last_seq() == 6

    assert CRUD.read(1) == {"id": 1, "age": 25}
    assert CRUD.read(2) is None

    assert Index.read_index("age", 25) == [
        {"id": 1, "age": 25}
    ]

    assert Index.read_index("age", 30) == []