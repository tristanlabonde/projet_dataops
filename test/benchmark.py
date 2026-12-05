import argparse
import json
import time
from pathlib import Path

from CRUD import partition_path, read


RESULT_FILE = Path(__file__).resolve().parents[1] / "result.txt"
SOURCE_FILE = RESULT_FILE.parent / "documents.json"


def read_without_partitioning(document_id):
    with SOURCE_FILE.open(encoding="utf-8") as file:
        documents = json.load(file)
    for document in documents:
        if document["id"] == document_id:
            return document
    return None


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Compare une lecture JSON avec et sans partitionnement."
    )
    parser.add_argument(
        "--id", type=int, default=1000, help="identifiant à rechercher (défaut : 1000)"
    )
    parser.add_argument(
        "--iterations",
        type=int,
        default=1000,
        help="nombre de lectures à effectuer (défaut : 1000)",
    )
    args = parser.parse_args()

    if args.iterations < 1:
        parser.error("--iterations doit être supérieur ou égal à 1")

    partition_file = partition_path(args.id)
    if not partition_file.exists():
        parser.error(f"partition absente : {partition_file}")

    start = time.perf_counter()
    unpartitioned_document = None
    for _ in range(args.iterations):
        unpartitioned_document = read_without_partitioning(args.id)
    unpartitioned_elapsed = time.perf_counter() - start

    start = time.perf_counter()
    partitioned_document = None
    for _ in range(args.iterations):
        partitioned_document = read(args.id)
    partitioned_elapsed = time.perf_counter() - start

    if unpartitioned_document is None or partitioned_document is None:
        result = f"Aucun document trouvé avec l'identifiant {args.id}."
        exit_code = 1
    elif unpartitioned_document != partitioned_document:
        result = "Erreur : les résultats sans partition et avec partition diffèrent."
        exit_code = 1
    else:
        source_bytes = SOURCE_FILE.stat().st_size
        partition_bytes = partition_file.stat().st_size
        unpartitioned_read_bytes = source_bytes * args.iterations
        partitioned_read_bytes = partition_bytes * args.iterations
        reduction = 100 * (1 - partition_bytes / source_bytes)

        result = (
            f"Document lu : {partitioned_document}"
            f"\nPartition sélectionnée : {partition_file.relative_to(RESULT_FILE.parent)}"
            f"\nNombre de lectures : {args.iterations}"
            f"\n\nSans partitionnement : {source_bytes} octets/lecture, "
            f"{unpartitioned_read_bytes} octets au total, "
            f"{unpartitioned_elapsed:.6f} secondes"
            f"\nAvec partitionnement : {partition_bytes} octets/lecture, "
            f"{partitioned_read_bytes} octets au total, "
            f"{partitioned_elapsed:.6f} secondes"
            f"\nRéduction du volume lu par requête : {reduction:.2f} %"
        )
        exit_code = 0

    RESULT_FILE.write_text(result + "\n", encoding="utf-8")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
