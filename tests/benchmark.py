import argparse
import time
from pathlib import Path

from CRUD import read
from Index import FICHIER, load_indexes, create_index, indexes


RESULT_FILE = Path(__file__).resolve().parents[1] / "result.txt"


def benchmark(id, iterations):
    start = time.perf_counter()

    document = None

    for _ in range(iterations):
        document = read(id)

    elapsed = time.perf_counter() - start

    return document, elapsed


def measure_bytes(id):
    if "id" not in indexes:
        return FICHIER.stat().st_size

    positions = indexes["id"].get(id, [])
    total = 0

    with open(FICHIER, "rb") as fichier:
        for position in positions:
            fichier.seek(position)
            total += len(fichier.readline())

    return total


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Compare les lectures avec et sans index."
    )

    parser.add_argument(
        "--id",
        type=int,
        default=1000,
        help="identifiant à rechercher (défaut : 1000)",
    )

    parser.add_argument(
        "--iterations",
        type=int,
        default=1000,
        help="nombre de lectures par mode (défaut : 1000)",
    )

    args = parser.parse_args()

    if args.iterations < 1:
        parser.error("--iterations doit être supérieur ou égal à 1")

    # Chargement et création de l'index si nécessaire
    load_indexes()

    if "id" not in indexes:
        create_index("id")

    # Benchmark avec index
    document_with, elapsed_with = benchmark(
        args.id, args.iterations
    )

    bytes_with = measure_bytes(args.id)

    # Désactivation temporaire de l'index
    id_index = indexes.pop("id")

    # Benchmark sans index
    try:
        document_without, elapsed_without = benchmark(
            args.id, args.iterations
        )

        bytes_without = measure_bytes(args.id)

    finally:
        indexes["id"] = id_index

    # Vérification de la cohérence des résultats
    if document_with != document_without:
        result = "Erreur : les deux lectures retournent des résultats différents."
        exit_code = 1

    elif document_with is None:
        result = f"Aucun document trouvé avec l'identifiant {args.id}."
        exit_code = 1

    else:
        result = f"Document lu : {document_with}"
        exit_code = 0

    result += (
        f"\nNombre de lectures par mode : {args.iterations}"

        f"\n\n--- Sans index ---"
        f"\nTemps total : {elapsed_without:.6f} secondes"
        f"\nTemps moyen : {elapsed_without / args.iterations * 1000:.6f} ms"
        f"\nOctets lus par lecture : {bytes_without}"
        f"\nOctets lus au total : {bytes_without * args.iterations}"

        f"\n\n--- Avec index ---"
        f"\nTemps total : {elapsed_with:.6f} secondes"
        f"\nTemps moyen : {elapsed_with / args.iterations * 1000:.6f} ms"
        f"\nOctets lus par lecture : {bytes_with}"
        f"\nOctets lus au total : {bytes_with * args.iterations}"

        f"\n\n--- Comparaison ---"
        f"\nAccélération : {elapsed_without / elapsed_with:.2f}x"
    )

    if bytes_without > 0:
        reduction = (1 - bytes_with / bytes_without) * 100

        result += (
            f"\nRéduction du volume lu : {reduction:.2f}%"
        )

    RESULT_FILE.write_text(result + "\n", encoding="utf-8")

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())