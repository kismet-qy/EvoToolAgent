"""Generate flight_knowledge_200.json, .md, and .pdf from templates.

Usage:
  python scripts/generate_rag_scale_sources.py
"""

import json
import os
import sys
import random

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

random.seed(42)

# ── Templates ──────────────────────────────────────────────────────────────────

ROUTES = [
    ("Shanghai Hongqiao", "Beijing Capital", "SHA-PEK"),
    ("Shanghai Hongqiao", "Chengdu Tianfu", "SHA-CTU"),
    ("Beijing Capital", "Guangzhou Baiyun", "PEK-CAN"),
    ("Shenzhen Baoan", "Shanghai Hongqiao", "SZX-SHA"),
    ("Harbin Taiping", "Shanghai Hongqiao", "HRB-SHA"),
    ("Xian Xianyang", "Shanghai Hongqiao", "XIY-SHA"),
    ("Guangzhou Baiyun", "Beijing Capital", "CAN-PEK"),
    ("Chengdu Tianfu", "Shenzhen Baoan", "CTU-SZX"),
]

AIRCRAFT = ["A320neo", "A321", "A330-300", "B737-800", "B787-9", "ARJ21"]

CABIN_TEMPLATES = [
    ["economy", "premium_economy", "business"],
    ["economy", "premium_economy"],
    ["economy", "business"],
    ["economy"],
]

BAGGAGE_TEMPLATES = [
    "经济舱免费托运20kg，手提7kg；高级经济舱25kg；商务舱30kg、手提2件共14kg。超重按全价票1.5%收费。",
    "经济舱免费托运20kg，手提7kg。超重按全价票1.5%收费。",
    "经济舱免费托运23kg，手提7kg；商务舱32kg、手提2件共14kg。",
]

MEAL_TEMPLATES = [
    "经济舱简餐和饮品；商务舱中西式正餐、甜点和全程饮品。",
    "经济舱简餐；高级经济舱正餐。全程无酒精饮品。",
    "仅提供饮品和点心。无正餐服务。",
    "经济舱简餐；商务舱米其林主厨定制晚餐、红酒和甜点。",
    "经济舱正餐和饮品；全舱提供中式热餐。",
    "经济舱无餐食，仅提供饮品。",
]

DELAY_TEMPLATES = [
    "延误2小时内提供小食；2-4小时提供餐食；4小时以上提供住宿并协助改签或全额退票。",
    "延误2小时以上提供小食；4小时以上提供住宿。可改签同天同航线其他航班。",
    "延误2小时内提供饮品；2-4小时提供餐食；4小时以上提供住宿。晚间航班延误超3小时可免费取消。",
    "延误2小时以上提供餐食；4小时以上提供住宿。冬季该航线延误风险较高，建议购买延误险。",
]

UPGRADE_TEMPLATES = [
    "支持经济舱升高级经济舱（补差价约300元），经济舱升商务舱（补差价约800元）。",
    "仅支持经济舱升高级经济舱（补差价约300元）。无商务舱配置。",
    "支持经济舱升商务舱（补差价约1000元）。宽体机商务舱体验更佳。",
    "暂不支持升舱。",
    "支持经济舱升高级经济舱（补差价约350元），经济舱升商务舱（补差价约900元）。升舱后行李额度和餐食按新舱位标准执行。",
]

REFUND_TEMPLATES = [
    "全价票起飞前24小时以上退票收5%手续费，24小时内收10%。折扣票收20%-50%。3折以下不可退票。",
    "全价票退票规则同上。傍晚航班起飞前2小时内退票收30%手续费。",
    "全价票退票收5%-10%手续费。折扣票3折以下仅退机建费和燃油附加费。",
    "全价票退票收5%手续费。早班航班起飞前退票免手续费（提前48小时以上）。",
]


def _fmt_time(hour: int, minute: int = 0) -> str:
    return f"2099-12-31 {hour:02d}:{minute:02d}"


def generate_flight(index: int) -> dict:
    route_idx = index % len(ROUTES)
    origin, dest, route_code = ROUTES[route_idx]
    route_str = f"{origin} -> {dest}"

    ac = AIRCRAFT[index % len(AIRCRAFT)]

    # Departure times: 6:00 to 21:30, spaced by ~5 min per flight
    base_hour = 6 + (index * 5 // 60) % 16
    base_min = (index * 5) % 60
    dep_hour = base_hour
    dep_min = base_min
    flight_duration_min = 120 + (index % 7) * 30  # 2h to 5h
    arr_total_min = dep_hour * 60 + dep_min + flight_duration_min
    arr_hour = arr_total_min // 60 % 24
    arr_min = arr_total_min % 60

    departure = _fmt_time(dep_hour, dep_min)
    arrival = _fmt_time(arr_hour, arr_min)

    terminal = f"T{(index % 3) + 1}"
    gate_num = 10 + (index % 40)
    gate = f"B{gate_num}" if index % 2 == 0 else f"C{gate_num}"

    # Flight number: MU + 3 digits
    flight_no = f"MU{100 + index:03d}"

    cabins = CABIN_TEMPLATES[index % len(CABIN_TEMPLATES)]
    baggage = BAGGAGE_TEMPLATES[index % len(BAGGAGE_TEMPLATES)]
    meal = MEAL_TEMPLATES[index % len(MEAL_TEMPLATES)]
    delay = DELAY_TEMPLATES[index % len(DELAY_TEMPLATES)]
    upgrade = UPGRADE_TEMPLATES[index % len(UPGRADE_TEMPLATES)]
    refund = REFUND_TEMPLATES[index % len(REFUND_TEMPLATES)]

    # Extra notes for special patterns
    is_widebody = ac in ("A330-300", "B787-9")
    has_no_meal = "无正餐" in meal or "无餐食" in meal or "仅提供饮品" in meal
    has_delay_risk = "延误风险较高" in delay
    has_upgrade_disabled = "不支持升舱" in upgrade or "暂不支持" in upgrade

    return {
        "flight_no": flight_no,
        "route": route_str,
        "origin": origin,
        "destination": dest,
        "departure_time": departure,
        "arrival_time": arrival,
        "aircraft_type": ac,
        "terminal": terminal,
        "gate": gate,
        "cabin_classes": cabins,
        "baggage_rule": baggage,
        "meal_service": meal,
        "delay_policy_note": delay,
        "upgrade_note": upgrade,
        "refund_note": refund,
        "_tags": {
            "is_widebody": is_widebody,
            "has_no_meal": has_no_meal,
            "has_delay_risk": has_delay_risk,
            "has_upgrade_disabled": has_upgrade_disabled,
        }
    }


def gen_markdown(flights: list[dict]) -> str:
    lines: list[str] = []
    lines.append("# Offline Flight Knowledge Base — 200 Simulated Records")
    lines.append("")
    lines.append("> **Disclaimer**: These are simulated scale-demo flight records, not real-time flight data.")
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


def main():
    flights = [generate_flight(i) for i in range(200)]

    data = {
        "meta": {
            "title": "Offline Flight Knowledge Base — 200 Simulated Records (Scale Demo)",
            "version": "V2.0",
            "generated_at": "2026-05-25",
            "disclaimer": "These are simulated scale-demo flight records, not real-time flight data.",
        },
        "flights": flights,
    }

    base_dir = os.path.join(os.path.dirname(__file__), "..", "data", "rag_sources")
    os.makedirs(base_dir, exist_ok=True)

    # JSON
    json_path = os.path.join(base_dir, "flight_knowledge_200.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"JSON: {json_path} ({len(flights)} records)")

    # MD
    md_path = os.path.join(base_dir, "flight_knowledge_200.md")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(gen_markdown(flights))
    print(f"MD:   {md_path}")

    # PDF
    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import mm
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
        from reportlab.lib import colors
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont

        font_name = "Helvetica"
        try:
            for fp in ["C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/simsun.ttc",
                        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc"]:
                if os.path.exists(fp):
                    pdfmetrics.registerFont(TTFont("CJK", fp))
                    font_name = "CJK"
                    break
        except Exception:
            pass

        pdf_path = os.path.join(base_dir, "flight_knowledge_200.pdf")
        doc = SimpleDocTemplate(pdf_path, pagesize=A4,
                              leftMargin=20*mm, rightMargin=20*mm,
                              topMargin=15*mm, bottomMargin=15*mm)
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle("Title", parent=styles["Title"], fontName=font_name)
        h2_style = ParagraphStyle("H2", parent=styles["Heading2"], fontName=font_name)
        body_style = ParagraphStyle("Body", parent=styles["Normal"], fontName=font_name,
                                   fontSize=7, leading=10)

        story = []
        story.append(Paragraph("Offline Flight Knowledge Base — 200 Simulated Records", title_style))
        story.append(Spacer(1, 5*mm))
        story.append(Paragraph("<i>Scale-demo flight records. Not real-time data.</i>", body_style))
        story.append(Spacer(1, 5*mm))

        # Summary table (just first 30)
        table_data = [["#", "Flight", "Route", "Departure", "Aircraft", "Gate"]]
        for i, f in enumerate(flights[:30], 1):
            table_data.append([
                str(i), f["flight_no"], f["route"], f["departure_time"],
                f["aircraft_type"], f["gate"],
            ])
        t = Table(table_data, hAlign="LEFT")
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1a5276")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTSIZE", (0, 0), (-1, -1), 6),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ]))
        story.append(t)
        story.append(Spacer(1, 5*mm))

        for f in flights:
            story.append(Paragraph(f"{f['flight_no']} — {f['route']}", h2_style))
            details = (
                f"Aircraft: {f['aircraft_type']} | "
                f"Departure: {f['departure_time']} | Arrival: {f['arrival_time']}<br/>"
                f"Terminal: {f['terminal']} | Gate: {f['gate']}<br/>"
                f"Cabin: {', '.join(f['cabin_classes'])}<br/>"
                f"Baggage: {f['baggage_rule']}<br/>"
                f"Meal: {f['meal_service']}<br/>"
                f"Delay: {f['delay_policy_note']}<br/>"
                f"Upgrade: {f['upgrade_note']}<br/>"
                f"Refund: {f['refund_note']}"
            )
            story.append(Paragraph(details, body_style))
            story.append(Spacer(1, 1.5*mm))
        doc.build(story)
        print(f"PDF:  {pdf_path}")
    except Exception as e:
        print(f"PDF skipped: {e}")

    # Stats
    wide_count = sum(1 for f in flights if f["_tags"]["is_widebody"])
    no_meal_count = sum(1 for f in flights if f["_tags"]["has_no_meal"])
    delay_count = sum(1 for f in flights if f["_tags"]["has_delay_risk"])
    no_upgrade_count = sum(1 for f in flights if f["_tags"]["has_upgrade_disabled"])
    print(f"Stats: {len(flights)} total | widebody={wide_count} | no_meal={no_meal_count} | "
          f"delay_risk={delay_count} | no_upgrade={no_upgrade_count}")


if __name__ == "__main__":
    main()
