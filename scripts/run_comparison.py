"""Request a paired investigation and export the API's comparison."""

import argparse
import csv
import json
from getpass import getpass
from pathlib import Path
from urllib.parse import quote

import httpx

API = "http://localhost:8000/api/v1/"
REPORTS = Path(__file__).resolve().parents[1] / "reports"
COLUMNS = (
    "case_id",
    "run_id",
    "framework",
    "status",
    "llm_mode",
    "elapsed_ms",
    "tool_count",
    "llm_count",
    "tokens",
    "review_priority",
    "recommended_route",
    "human_review_required",
)


def request_comparison(case_id: str) -> dict:
    with httpx.Client(base_url=API, timeout=300, trust_env=False) as client:
        login = client.post(
            "auth/login",
            json={"username": "analyst", "password": getpass("Analyst password: ")},
        )
        login.raise_for_status()
        token = login.json()["access_token"]
        response = client.post(
            f"cases/{quote(case_id, safe='')}/compare",
            headers={"Authorization": f"Bearer {token}"},
        )
        response.raise_for_status()
        return response.json()


def write_reports(data: dict, directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    name = "comparison_" + quote(data["comparison_id"], safe="")
    (directory / f"{name}.json").write_text(
        json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    rows = []
    for run in data["runs"]:
        values = {**run, **(run["result"] or {})}
        rows.append([values.get(key) for key in COLUMNS])
    with (directory / f"{name}.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(COLUMNS)
        writer.writerows(rows)

    lines = [
        f"# Comparison {data['comparison_id']}",
        "",
        "| " + " | ".join(COLUMNS) + " |",
        "|" + "---|" * len(COLUMNS),
    ]
    for row in rows:
        cells = ["—" if v is None else str(v).replace("|", r"\|") for v in row]
        lines.append("| " + " | ".join(cells) + " |")
    summary = json.dumps(data["agreement"], indent=2)
    lines.extend(["", "## Agreement", "", "```json", summary, "```"])
    (directory / f"{name}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Saved {directory / name}.{{json,csv,md}}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case-id", default="BFS-FRD-1001")
    args = parser.parse_args()
    try:
        write_reports(request_comparison(args.case_id), REPORTS)
    except httpx.HTTPError as exc:
        parser.exit(1, f"Comparison request failed: {exc}\n")


if __name__ == "__main__":
    main()
