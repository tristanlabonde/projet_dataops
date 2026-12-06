from pathlib import Path
from tempfile import TemporaryDirectory

import CRUD
import Index
import PartitionCommon
import Synchronization

from CRUD import create, read, update, delete, compact
from Index import (
    load_indexes,
    create_index,
    indexes,
    read_index,
    refresh_indexes,
    compact_indexes
)


def main():
    """Démontre les opérations CRUD sur des fichiers de partitions temporaires."""

    with TemporaryDirectory() as dossier:
        Index.PARTITION_DIR = Path(dossier) / "partitions"
        CRUD.PARTITION_DIR = Index.PARTITION_DIR
        PartitionCommon.PARTITION_DIR = Index.PARTITION_DIR
        Index.INDEX_DIR = Path(dossier) / "indexes"
        Synchronization.INDEX_DIR = Index.INDEX_DIR

        load_indexes()

        print("\n--- CREATE ---")

        assert create({"id": 1, "nom": "Paul", "age": 22})
        assert create({"id": 2, "nom": "Alice", "age": 22})
        assert create({"id": 3, "nom": "Thomas", "age": 25})

        print(CRUD.charger())

        # Refus d'un identifiant existant
        assert create({"id": 1, "nom": "Autre"}) is False
        assert create({"id": 101, "nom": "Emma", "age": 29})
        assert read(101)["nom"] == "Emma"

        print("\n--- READ SANS INDEX ---")

        print(read(1))
        assert read(1)["nom"] == "Paul"

        print("\n--- CREATION DES INDEX ---")

        create_index("id")
        create_index("age")
        create_index("nom")

        for champ, tree in indexes.items():
            print(champ, dict(tree))

        print("\n--- READ AVEC INDEX ---")

        print("Recherche par id :", read(2))
        print("Recherche par age :", read_index("age", 22))
        print("Recherche par nom :", read_index("nom", "Thomas"))

        assert len(read_index("age", 22)) == 2

        print("\n--- CREATE AVEC INDEX ---")

        assert create({"id": 4, "nom": "Julie", "age": 25})

        assert len(read_index("age", 25)) == 2

        print(read_index("age", 25))

        print("\n--- UPDATE ---")

        assert update(1, {"age": 23})

        print(read(1))

        assert read(1)["age"] == 23
        assert len(read_index("age", 22)) == 1
        assert read_index("age", 23)[0]["id"] == 1

        # Modification d'identifiant interdite
        assert update(1, {"id": 10}) is False

        print("\n--- DELETE ---")

        assert delete(2)
        assert read(2) is None
        assert delete(2) is False
        assert read_index("age", 22) == []

        print("Documents actifs :", CRUD.charger())

        print("\n--- CONTENU PHYSIQUE DES PARTITIONS ---")

        for file_path in sorted(Index.PARTITION_DIR.glob("documents_*.jsonl")):
            print(file_path.name)
            print(file_path.read_text(encoding="utf-8"))

        print("\n--- LECTURE SANS INDEX ---")

        id_index = indexes.pop("id")

        try:
            assert read(1)["age"] == 23
            assert read(2) is None

            print(read(1))
            print(read(2))

        finally:
            indexes["id"] = id_index

        print("\n--- RECHARGEMENT DES INDEX ---")

        indexes.clear()
        load_indexes()

        assert read(1)["age"] == 23
        assert read(2) is None
        assert read(4)["nom"] == "Julie"

        print("Persistance incrémentale OK")

        print("\n--- RECREATION D'UN DOCUMENT SUPPRIME ---")

        assert create({"id": 2, "nom": "Alice", "age": 30})

        print(read(2))

        assert read_index("age", 30)[0]["id"] == 2

        print("\n--- COMPACTAGE DES INDEX ---")

        taille_avant = sum(
            fichier.stat().st_size
            for fichier in Index.INDEX_DIR.glob("*.pkl")
        )

        compact_indexes()

        taille_apres = sum(
            fichier.stat().st_size
            for fichier in Index.INDEX_DIR.glob("*.pkl")
        )

        print(f"Avant : {taille_avant} octets")
        print(f"Après : {taille_apres} octets")

        load_indexes()

        assert read(1)["age"] == 23
        assert read(2)["age"] == 30

        print("\n--- COMPACTAGE DES DOCUMENTS ---")

        taille_avant = sum(
            file_path.stat().st_size
            for file_path in Index.PARTITION_DIR.glob("documents_*.jsonl")
        )

        compact()

        taille_apres = sum(
            file_path.stat().st_size
            for file_path in Index.PARTITION_DIR.glob("documents_*.jsonl")
        )

        print(f"Avant : {taille_avant} octets")
        print(f"Après : {taille_apres} octets")

        for file_path in sorted(Index.PARTITION_DIR.glob("documents_*.jsonl")):
            print(file_path.name)
            print(file_path.read_text(encoding="utf-8"))

        assert taille_apres < taille_avant
        assert len(CRUD.charger()) == 5

        print("\n--- RECONSTRUCTION DES INDEX ---")

        refresh_indexes()
        load_indexes()

        assert read(1)["age"] == 23
        assert read(2)["age"] == 30
        assert len(read_index("age", 25)) == 2
        assert read_index("age", 22) == []

        print("\n--- ETAT FINAL DES INDEX ---")

        for champ, tree in indexes.items():
            print(champ, dict(tree))

        print("\nTous les tests sont passés !")


if __name__ == "__main__":
    main()