import argparse
import xml.etree.ElementTree as ET

import requests


NUMERIC_FIELDS = {
    "Score",
    "ViewCount",
    "AnswerCount",
    "CommentCount",
    "FavoriteCount"
}


def convertir_document(row):
    document = {}

    for key, value in row.attrib.items():
        if key.endswith("Id") or key in NUMERIC_FIELDS:
            value = int(value)

        document[key] = value

    document["id"] = document.pop("Id")

    return document


def importer_xml(fichier, url, limite):
    context = ET.iterparse(
        fichier,
        events=("start", "end")
    )

    _, root = next(context)

    importes = 0
    ignores = 0

    with requests.Session() as session:
        for event, row in context:
            if event != "end" or row.tag != "row":
                continue

            document = convertir_document(row)

            response = session.post(
                f"{url}/documents",
                json=document,
                timeout=30
            )

            if response.status_code == 409:
                ignores += 1
            else:
                response.raise_for_status()
                importes += 1

            root.clear()

            total = importes + ignores

            if total % 100 == 0:
                print(f"{total} documents traités")

            if limite > 0 and total >= limite:
                break

    print(f"Documents importés : {importes}")
    print(f"Documents ignorés : {ignores}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()

    parser.add_argument("fichier")
    parser.add_argument("--limit", type=int, default=1000)
    parser.add_argument("--url", default="http://localhost:8080")

    args = parser.parse_args()

    importer_xml(
        args.fichier,
        args.url.rstrip("/"),
        args.limit
    )