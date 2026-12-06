import CRUD
import Index


def test_create():
    document = {
        "id": 1,
        "nom": "Alice",
        "age": 22
    }

    assert CRUD.create(document) is True
    assert CRUD.read(1) == document


def test_create_duplicate():
    assert CRUD.create({"id": 1}) is True
    assert CRUD.create({"id": 1}) is False


def test_read_not_found():
    assert CRUD.read(999) is None


def test_read_all():
    CRUD.create({"id": 1})
    CRUD.create({"id": 2})
    CRUD.create({"id": 3})

    documents = CRUD.charger()

    assert len(documents) == 3


def test_update():
    CRUD.create({
        "id": 1,
        "nom": "Alice",
        "age": 22
    })

    assert CRUD.update(1, {"age": 25}) is True

    assert CRUD.read(1) == {
        "id": 1,
        "nom": "Alice",
        "age": 25
    }


def test_update_not_found():
    assert CRUD.update(999, {"age": 25}) is False


def test_delete():
    CRUD.create({"id": 1})

    assert CRUD.delete(1) is True
    assert CRUD.read(1) is None
    assert CRUD.charger() == []


def test_delete_not_found():
    assert CRUD.delete(999) is False


def test_recreate_after_delete():
    CRUD.create({"id": 1, "nom": "Alice"})
    CRUD.delete(1)

    assert CRUD.create({"id": 1, "nom": "Bob"}) is True

    assert CRUD.read(1) == {
        "id": 1,
        "nom": "Bob"
    }


def test_read_without_index():
    CRUD.create({"id": 1, "nom": "Alice"})

    Index.indexes.pop("id")

    assert CRUD.read(1) == {
        "id": 1,
        "nom": "Alice"
    }


def test_documents_are_written_to_id_partitions():
    CRUD.create({"id": 1, "nom": "Alice"})
    CRUD.create({"id": 101, "nom": "Bob"})

    assert (CRUD.PARTITION_DIR / "documents_0001_0100.jsonl").is_file()
    assert (CRUD.PARTITION_DIR / "documents_0101_0200.jsonl").is_file()

    assert CRUD.update(101, {"nom": "Robert"}) is True
    assert CRUD.read(101) == {"id": 101, "nom": "Robert"}


def test_compact(database):
    CRUD.create({"id": 1, "age": 22})
    CRUD.update(1, {"age": 25})

    CRUD.create({"id": 2})
    CRUD.delete(2)

    partition_dir = database / "partitions"
    taille_avant = sum(
        fichier.stat().st_size
        for fichier in partition_dir.glob("documents_*.jsonl")
    )

    CRUD.compact()

    taille_apres = sum(
        fichier.stat().st_size
        for fichier in partition_dir.glob("documents_*.jsonl")
    )

    assert taille_apres < taille_avant
    assert CRUD.charger() == [{"id": 1, "age": 25}]
    assert CRUD.read(1) == {"id": 1, "age": 25}