import pytest

import CRUD
import Index
import PartitionCommon
import Replication
import Synchronization


@pytest.fixture(autouse=True)
def database(tmp_path, monkeypatch):
    data_dir = tmp_path / "data"
    indexes_dir = data_dir / "indexes"
    partition_dir = data_dir / "partitions"

    leader_dir = tmp_path / "leader"

    indexes_dir.mkdir(parents=True)
    leader_dir.mkdir()

    # Redirection des fichiers du moteur de stockage

    monkeypatch.setattr(CRUD, "PARTITION_DIR", partition_dir)
    monkeypatch.setattr(Index, "PARTITION_DIR", partition_dir)
    monkeypatch.setattr(Index, "INDEX_DIR", indexes_dir)
    monkeypatch.setattr(PartitionCommon, "PARTITION_DIR", partition_dir)

    monkeypatch.setattr(
        Synchronization,
        "INDEX_DIR",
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