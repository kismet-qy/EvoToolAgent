"""Generate flight_knowledge_20.pdf and .md from the JSON source.

Usage:
  python scripts/generate_rag_sources.py
"""

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


def gen_markdown(flights: list[dict]) -> str:
    lines: list[str] = []
    lines.append("# Offline Flight Knowledge Base — 20 Simulated Records")
    lines.append("")
    lines.append("> **Disclaimer**: These are simulated offline demo flight records, not real-time flight data.")
    lines.append("> Do not use for actual travel planning.")
    lines.append("")
    lines.append("| # | Flight | Route | Departure | Arrival | Aircraft | Terminal | Gate | Cabins |")
    lines.append("|---|---|---|---|---|---|---|---|---|")
    for i, f in enumerate(flights, 1):
        cabins = ", ".join(f.get("cabin_classes", []))
        lines.append(
            f"| {i} | {f['flight_no']} | {f['route']} | {f['departure_time']} | "
            f"{f['arrival_time']} | {f['aircraft_type']} | {f['terminal']} | "
            f"{f['gate']} | {cabins} |"
        )
    lines.append("")
    lines.append("---")
    lines.append("")
    for f in flights:
        lines.append(f"## {f['flight_no']} — {f['route']}")
        lines.append("")
        lines.append(f"- **Aircraft**: {f['aircraft_type']}")
        lines.append(f"- **Departure**: {f['departure_time']}  |  **Arrival**: {f['arrival_time']}")
        lines.append(f"- **Terminal**: {f['terminal']}  |  **Gate**: {f['gate']}")
        lines.append(f"- **Cabin Classes**: {', '.join(f['cabin_classes'])}")
        lines.append(f"- **Baggage Rule**: {f['baggage_rule']}")
        lines.append(f"- **Meal Service**: {f['meal_service']}")
        lines.append(f"- **Delay Policy**: {f['delay_policy_note']}")
        lines.append(f"- **Upgrade Note**: {f['upgrade_note']}")
        lines.append(f"- **Refund Note**: {f['refund_note']}")
        lines.append("")
    return "\n".join(lines) + "\n"


def gen_pdf(flights: list[dict], output_path: str):
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    from reportlab.lib import colors
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    # Try to register a CJK font
    font_name = "Helvetica"
    try:
        font_paths = [
            "C:/Windows/Fonts/msyh.ttc",
            "C:/Windows/Fonts/simsun.ttc",
            "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        ]
        for fp in font_paths:
            if os.path.exists(fp):
                pdfmetrics.registerFont(TTFont("CJK", fp))
                font_name = "CJK"
                break
    except Exception:
        pass

    doc = SimpleDocTemplate(output_path, pagesize=A4,
                          leftMargin=20*mm, rightMargin=20*mm,
                          topMargin=15*mm, bottomMargin=15*mm)

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("Title", parent=styles["Title"], fontName=font_name)
    h2_style = ParagraphStyle("H2", parent=styles["Heading2"], fontName=font_name)
    body_style = ParagraphStyle("Body", parent=styles["Normal"], fontName=font_name,
                               fontSize=8, leading=12)

    story = []
    story.append(Paragraph("Offline Flight Knowledge Base — 20 Simulated Records", title_style))
    story.append(Spacer(1, 5*mm))
    story.append(Paragraph("<i>Disclaimer: These are simulated offline demo flight records, not real-time flight data. Do not use for actual travel planning.</i>", body_style))
    story.append(Spacer(1, 5*mm))

    # Summary table
    table_data = [["#", "Flight", "Route", "Departure", "Aircraft", "Gate"]]
    for i, f in enumerate(flights, 1):
        table_data.append([
            str(i), f["flight_no"], f["route"], f["departure_time"],
            f["aircraft_type"], f["gate"],
        ])
    t = Table(table_data, hAlign="LEFT")
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1a5276")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, -1), 7),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#ebf5fb")]),
    ]))
    story.append(t)
    story.append(Spacer(1, 10*mm))

    for f in flights:
        story.append(Paragraph(f"{f['flight_no']} — {f['route']}", h2_style))
        details = (
            f"Aircraft: {f['aircraft_type']} | "
            f"Departure: {f['departure_time']} | Arrival: {f['arrival_time']}<br/>"
            f"Terminal: {f['terminal']} | Gate: {f['gate']}<br/>"
            f"Cabin Classes: {', '.join(f['cabin_classes'])}<br/>"
            f"Baggage Rule: {f['baggage_rule']}<br/>"
            f"Meal Service: {f['meal_service']}<br/>"
            f"Delay Policy: {f['delay_policy_note']}<br/>"
            f"Upgrade Note: {f['upgrade_note']}<br/>"
            f"Refund Note: {f['refund_note']}"
        )
        story.append(Paragraph(details, body_style))
        story.append(Spacer(1, 2*mm))

    doc.build(story)


def main():
    src = os.path.join(os.path.dirname(__file__), "..", "data", "rag_sources", "flight_knowledge_20.json")
    with open(src, "r", encoding="utf-8") as f:
        data = json.load(f)
    flights = data["flights"]

    base = os.path.join(os.path.dirname(__file__), "..", "data", "rag_sources")

    # MD
    md_path = os.path.join(base, "flight_knowledge_20.md")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(gen_markdown(flights))
    print(f"Markdown written: {md_path}")

    # PDF
    pdf_path = os.path.join(base, "flight_knowledge_20.pdf")
    gen_pdf(flights, pdf_path)
    print(f"PDF written: {pdf_path}")


if __name__ == "__main__":
    main()
