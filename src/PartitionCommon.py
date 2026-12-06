from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
PARTITION_DIR = DATA_DIR / "partitions"
PARTITION_SIZE = 100


def get_file_path_by_id(id):
    start = ((id - 1) // PARTITION_SIZE) * PARTITION_SIZE + 1
    end = start + PARTITION_SIZE - 1
    return PARTITION_DIR / f"documents_{start:04d}_{end:04d}.jsonl"