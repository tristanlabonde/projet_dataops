import pytest

import CRUD
import Index
import Replication
import Synchronization


@pytest.fixture(autouse=True)
def database(tmp_path, monkeypatch):
    data_dir = tmp_path / "data"
    indexes_dir = data_dir / "indexes"
    documents_file = data_dir / "documents.jsonl"

    leader_dir = tmp_path / "leader"

    indexes_dir.mkdir(parents=True)
    leader_dir.mkdir()
    documents_file.touch()

    # Redirection des fichiers du moteur de stockage

    monkeypatch.setattr(CRUD, "FICHIER", documents_file)

    monkeypatch.setattr(Index, "FICHIER", documents_file)
    monkeypatch.setattr(Index, "DATA_DIR", data_dir)
    monkeypatch.setattr(Index, "DOSSIER_INDEX", indexes_dir)

    monkeypatch.setattr(
        Synchronization,
        "DOSSIER_INDEX",
        indexes_dir
    )

    # Redirection des fichiers de réplication

    monkeypatch.setattr(
        Replication,
        "JOURNAL_FILE",
        leader_dir / "replication.jsonl"
    )

    monkeypatch.setattr(
        Replication,
        "STATE_FILE",
        data_dir / "replication_state.json"
    )

    # Initialisation

    Index.indexes.clear()
    Replication.journal.clear()

    Index.create_index("id")

    yield data_dir

    # Nettoyage

    Index.indexes.clear()
    Replication.journal.clear()