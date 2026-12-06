import CRUD
import Index


def test_create_index():
    CRUD.create({"id": 1, "age": 22})
    CRUD.create({"id": 2, "age": 25})

    Index.create_index("age")

    assert "age" in Index.indexes

    assert Index.read_index("age", 22) == [
        {"id": 1, "age": 22}
    ]


def test_index_locations_are_relative_to_partition_dir():
    CRUD.create({"id": 1, "age": 22})

    location = Index.get_location(1)

    assert not location[0].is_absolute()
    assert (Index.PARTITION_DIR / location[0]).is_file()
    assert Index.read_index("id", 1) == [
        {"id": 1, "age": 22}
    ]


def test_multiple_documents_same_value():
    CRUD.create({"id": 1, "age": 22})
    CRUD.create({"id": 2, "age": 22})
    CRUD.create({"id": 3, "age": 25})

    Index.create_index("age")

    documents = Index.read_index("age", 22)

    assert {doc["id"] for doc in documents} == {1, 2}


def test_index_value_not_found():
    Index.create_index("age")

    assert Index.read_index("age", 999) == []


def test_index_after_create():
    Index.create_index("age")

    CRUD.create({"id": 1, "age": 22})

    assert Index.read_index("age", 22) == [
        {"id": 1, "age": 22}
    ]


def test_index_after_update():
    CRUD.create({"id": 1, "age": 22})

    Index.create_index("age")

    CRUD.update(1, {"age": 25})

    assert Index.read_index("age", 22) == []

    assert Index.read_index("age", 25) == [
        {"id": 1, "age": 25}
    ]


def test_index_after_delete():
    CRUD.create({"id": 1, "age": 22})

    Index.create_index("age")

    CRUD.delete(1)

    assert Index.read_index("age", 22) == []


def test_index_missing_field():
    CRUD.create({"id": 1, "age": 22})
    CRUD.create({"id": 2, "nom": "Bob"})

    Index.create_index("age")

    assert Index.read_index("age", 22) == [
        {"id": 1, "age": 22}
    ]


def test_index_persistence():
    CRUD.create({"id": 1, "age": 22})

    Index.create_index("age")

    CRUD.update(1, {"age": 25})
    CRUD.create({"id": 2, "age": 30})

    # Simulation d'un redémarrage

    Index.indexes.clear()
    Index.load_indexes()

    assert "age" in Index.indexes

    assert Index.read_index("age", 22) == []

    assert Index.read_index("age", 25) == [
        {"id": 1, "age": 25}
    ]

    assert Index.read_index("age", 30) == [
        {"id": 2, "age": 30}
    ]


def test_index_compaction():
    CRUD.create({"id": 1, "age": 22})

    Index.create_index("age")

    for age in range(23, 100):
        CRUD.update(1, {"age": age})

    fichier = Index.INDEX_DIR / "age.pkl"

    taille_avant = fichier.stat().st_size

    Index.compact_indexes()

    taille_apres = fichier.stat().st_size

    assert taille_apres < taille_avant

    Index.indexes.clear()
    Index.load_indexes()

    assert Index.read_index("age", 99) == [
        {"id": 1, "age": 99}
    ]
