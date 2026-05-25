"""Build RAG index for 200-record corpus directly from JSON source.

Usage:
  python scripts/build_rag_scale_index.py

Builds one chunk per flight record. Does NOT use the PDF chunker — the
existing 20-record PDF ingestion path (scripts/build_rag_index.py) is unchanged.
"""

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


def main():
    json_path = os.path.join(
        os.path.dirname(__file__), "..", "data", "rag_sources", "flight_knowledge_200.json"
    )
    output_dir = os.path.join(os.path.dirname(__file__), "..", "data", "rag_index")
    output_path = os.path.join(output_dir, "flight_chunks_200.json")

    os.makedirs(output_dir, exist_ok=True)

    if not os.path.exists(json_path):
        print(f"ERROR: JSON source not found: {json_path}")
        print("Run: python scripts/generate_rag_scale_sources.py")
        sys.exit(1)

    print(f"Loading: {json_path}")
    with open(json_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    flights = data.get("flights", [])
    print(f"  Flight records: {len(flights)}")

    # ── Sanity: expect 200 records ──
    if len(flights) < 200:
        print(f"ERROR: scale index incomplete: expected 200 records, got {len(flights)}")
        sys.exit(1)

    # ── Build one chunk per flight record ──
    chunks: list[dict] = []
    for i, f in enumerate(flights):
        fn = f.get("flight_no", "")
        route = f.get("route", "")

        text = (
            f"{fn}: {route}\n"
            f"Aircraft: {f.get('aircraft_type', '')} | "
            f"Departure: {f.get('departure_time', '')} | "
            f"Arrival: {f.get('arrival_time', '')}\n"
            f"Terminal: {f.get('terminal', '')} | Gate: {f.get('gate', '')}\n"
            f"Cabin Classes: {', '.join(f.get('cabin_classes', []))}\n"
            f"Baggage Rule: {f.get('baggage_rule', '')}\n"
            f"Meal Service: {f.get('meal_service', '')}\n"
            f"Delay Policy: {f.get('delay_policy_note', '')}\n"
            f"Upgrade Note: {f.get('upgrade_note', '')}\n"
            f"Refund Note: {f.get('refund_note', '')}"
        )

        chunk_id = f"flight_knowledge_200_p001_c{i + 1:03d}"

        chunks.append({
            "chunk_id": chunk_id,
            "source_file": "flight_knowledge_200.pdf",
            "page": i + 1,
            "text": text,
            "flight_no": fn,
            "route": route,
            "aircraft_type": f.get("aircraft_type", ""),
            "origin": f.get("origin", ""),
            "destination": f.get("destination", ""),
            "cabin_classes": f.get("cabin_classes", []),
            "meal_service": f.get("meal_service", ""),
            "_tags": f.get("_tags", {}),
        })

    # ── Flight_no stats ──
    all_fns = sorted({c["flight_no"] for c in chunks if c["flight_no"]})
    fn_count = len(all_fns)
    min_fn = all_fns[0] if all_fns else "N/A"
    max_fn = all_fns[-1] if all_fns else "N/A"

    print(f"  Chunks built: {len(chunks)}")
    print(f"  Unique flight_nos: {fn_count}")
    print(f"  Flight_no range: {min_fn} .. {max_fn}")
    print(f"  Sample: {all_fns[:5]} ... {all_fns[-3:]}")

    # ── Sanity: one chunk per record ──
    if len(chunks) != 200:
        print(f"ERROR: expected 200 chunks, got {len(chunks)}")
        sys.exit(1)

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(chunks, f, ensure_ascii=False, indent=2)

    print(f"Index saved: {output_path}")
    print(f"  Chunk count: {len(chunks)} | Flight count: {fn_count}")


if __name__ == "__main__":
    main()
