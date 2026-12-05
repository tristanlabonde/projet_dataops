import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import CRUD


class PartitionedCrudTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.partition_directory = Path(self.temporary_directory.name)
        self.partition_directory_patch = patch.object(
            CRUD, "PARTITIONS_DIR", self.partition_directory
        )
        self.partition_directory_patch.start()
        self.addCleanup(self.partition_directory_patch.stop)
        self.addCleanup(self.temporary_directory.cleanup)

    def write_partition(self, document_id, document):
        path = CRUD.partition_path(document_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps([document]), encoding="utf-8")
        return path

    def test_read_loads_only_the_matching_partition(self):
        target = {"id": 101, "nom": "Cible", "age": 25}
        self.write_partition(101, target)
        self.write_partition(1, {"id": 1, "nom": "Autre", "age": 30})

        with patch.object(CRUD, "_charger", wraps=CRUD._charger) as load:
            self.assertEqual(CRUD.read(101), target)

        load.assert_called_once_with(CRUD.partition_path(101))

    def test_query_without_id_loads_all_partitions(self):
        first = {"id": 1, "nom": "Premier", "age": 20}
        second = {"id": 101, "nom": "Second", "age": 21}
        self.write_partition(1, first)
        self.write_partition(101, second)

        with patch.object(CRUD, "_charger", wraps=CRUD._charger) as load:
            self.assertEqual(CRUD.charger(), [first, second])

        self.assertEqual(load.call_count, 2)

    def test_create_update_and_delete_touch_the_expected_partition(self):
        document = {"id": 250, "nom": "Test", "age": 22}

        CRUD.create(document)
        self.assertEqual(CRUD.read(250), document)
        self.assertTrue(CRUD.update(250, {"age": 23}))
        self.assertEqual(CRUD.read(250)["age"], 23)
        self.assertTrue(CRUD.delete(250))
        self.assertIsNone(CRUD.read(250))
        self.assertEqual(
            [path.name for path in self.partition_directory.iterdir()],
            ["documents_0201_0300.json"],
        )


if __name__ == "__main__":
    unittest.main()
