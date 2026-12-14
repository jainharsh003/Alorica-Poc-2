"""Creates FICTIONAL sample KB documents (one per supported format) in documents/.

They exist only to test the pipeline end to end before real KB documents arrive.
Replace them with real documents for the actual PoC evaluation.

    uv run python scripts/make_sample_docs.py
"""
from pathlib import Path

import docx
import pymupdf as fitz
import openpyxl

OUT = Path(__file__).resolve().parent.parent / "documents"


def leave_policy_docx(path: Path):
    d = docx.Document()
    d.add_heading("Employee Leave Policy (SAMPLE)", 0)
    d.add_paragraph("Fictional sample document for testing. Policy owner: HR Operations. Effective 1 January 2026.")
    d.add_heading("Annual leave", 1)
    d.add_paragraph("Full-time employees receive 24 days of paid annual leave per calendar year. "
                    "Part-time employees receive leave pro rata to their contracted hours.")
    d.add_paragraph("Up to 5 unused days may be carried over into the next year and must be used by 31 March. "
                    "Any other unused days are forfeited.")
    d.add_heading("Requesting leave", 2)
    d.add_paragraph("Submit requests in the HR portal at least 10 working days in advance. "
                    "Requests of more than 10 consecutive days need approval from the department head.")
    d.add_heading("Sick leave", 1)
    d.add_paragraph("Employees receive 12 days of paid sick leave per year. A medical certificate is required "
                    "for absences longer than 3 consecutive days.")
    d.add_heading("Other leave types", 1)
    t = d.add_table(rows=1, cols=3)
    for cell, text in zip(t.rows[0].cells, ["Leave type", "Entitlement", "Notes"]):
        cell.text = text
    for row in [
        ("Parental leave", "16 weeks paid", "Available to all parents after 6 months of service"),
        ("Bereavement leave", "5 days paid", "Immediate family members"),
        ("Jury duty", "Full pay for the duration", "Provide the court summons to HR"),
        ("Study leave", "Up to 5 days per year", "For approved certifications only"),
    ]:
        cells = t.add_row().cells
        for cell, text in zip(cells, row):
            cell.text = text
    d.save(path)


def it_sla_pdf(path: Path):
    doc = fitz.open()
    pages = [
        "IT Support Service Level Agreement (SAMPLE)\n\n"
        "Fictional sample document for testing.\n\n"
        "1. Scope\nThis SLA covers the internal IT service desk for all employees, including laptops, "
        "email, VPN access and business applications.\n\n"
        "2. Support hours\nThe service desk is staffed Monday to Friday, 08:00 to 20:00 IST. "
        "Priority 1 incidents are handled 24x7 by the on-call engineer.\n\n"
        "3. How to raise a ticket\nRaise tickets through the IT portal or by emailing the service desk. "
        "For Priority 1 incidents, also call the on-call hotline.",
        "4. Response and resolution targets\n\n"
        "Priority 1 (critical, business stopped): response within 15 minutes, resolution within 4 hours.\n"
        "Priority 2 (high, major degradation): response within 1 hour, resolution within 8 business hours.\n"
        "Priority 3 (medium, single user affected): response within 4 business hours, resolution within 3 business days.\n"
        "Priority 4 (low, requests and questions): response within 1 business day, resolution within 5 business days.\n\n"
        "5. Password resets\nSelf-service password resets are available 24x7 in the IT portal. "
        "Accounts lock after 5 failed sign-in attempts and unlock automatically after 30 minutes.\n\n"
        "6. New laptop requests\nNew laptops are delivered within 7 business days of manager approval.",
    ]
    for text in pages:
        page = doc.new_page()
        page.insert_textbox(fitz.Rect(56, 56, 540, 790), text, fontsize=11)
    doc.save(path)


def scanned_expense_pdf(path: Path):
    """A PDF whose page is only an image (like a scan) - exercises OCR."""
    src = fitz.open()
    page = src.new_page()
    page.insert_textbox(
        fitz.Rect(56, 56, 540, 790),
        "Travel and Expense Policy (SAMPLE - scanned copy)\n\n"
        "Domestic travel: economy class only.\n"
        "Daily meal allowance: INR 1,500 per day.\n"
        "Hotel limit: INR 6,000 per night in metro cities.\n"
        "Expense claims must be submitted within 30 days with receipts.\n"
        "Claims above INR 25,000 need finance manager approval.",
        fontsize=13,
    )
    png = page.get_pixmap(dpi=150).tobytes("png")
    out = fitz.open()
    p = out.new_page()
    p.insert_image(p.rect, stream=png)
    out.save(path)


def rate_card_xlsx(path: Path):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Support Plans"
    ws.append(["Customer Support Plans (SAMPLE)"])
    ws.append([])
    ws.append(["Plan", "Monthly price (USD)", "Channels", "First response time", "Dedicated manager"])
    for row in [
        ("Basic", 499, "Email", "24 hours", "No"),
        ("Standard", 1499, "Email, Chat", "8 hours", "No"),
        ("Premium", 3999, "Email, Chat, Phone", "2 hours", "Yes"),
        ("Enterprise", 9999, "Email, Chat, Phone, On-site", "30 minutes", "Yes"),
    ]:
        ws.append(row)
    ws2 = wb.create_sheet("Escalation Contacts")
    ws2.append(["Level", "Role", "Name", "Email", "When to escalate"])
    for row in [
        (1, "Team Lead", "Priya Sharma", "priya.sharma@example.com", "No response within the target time"),
        (2, "Support Manager", "Daniel Okafor", "daniel.okafor@example.com", "Unresolved after 2 business days"),
        (3, "Head of Customer Success", "Mei Lin", "mei.lin@example.com", "Contract or SLA breach"),
    ]:
        ws2.append(row)
    wb.save(path)


def ops_meeting_vtt(path: Path):
    path.write_text(
        "WEBVTT\n\n"
        "00:00:05.000 --> 00:00:14.000\n<v Priya Sharma>Good morning everyone. Let's start the weekly operations review. "
        "First item is the chat queue backlog.</v>\n\n"
        "00:00:15.000 --> 00:00:31.000\n<v Daniel Okafor>The chat backlog peaked at 340 tickets on Tuesday. "
        "We added two agents to the evening shift and it is back under 50 today.</v>\n\n"
        "00:00:32.000 --> 00:00:47.000\n<v Priya Sharma>Good. Decision: the two extra evening agents stay until the end of the quarter. "
        "Daniel, please share the staffing plan by Friday.</v>\n\n"
        "00:00:48.000 --> 00:01:05.000\n<v Mei Lin>Second item: the customer satisfaction score for November was 87 percent, "
        "up from 82 percent in October. Most complaints were about long hold times on the phone line.</v>\n\n"
        "00:01:06.000 --> 00:01:20.000\n<v Priya Sharma>Action item for Mei: run a callback pilot for the phone line starting 15 January. "
        "We'll review the results in the February meeting.</v>\n\n"
        "00:01:21.000 --> 00:01:30.000\n<v Daniel Okafor>Agreed. Nothing else from my side.</v>\n",
        encoding="utf-8",
    )


def onboarding_txt(path: Path):
    path.write_text(
        "# New Joiner Onboarding Checklist (SAMPLE)\n\n"
        "Fictional sample document for testing.\n\n"
        "## Before day one\n"
        "- The manager raises a laptop request at least 7 business days before the start date.\n"
        "- HR sends the welcome email with the joining kit.\n\n"
        "## First week\n"
        "- Complete the mandatory Information Security training within 5 days of joining.\n"
        "- Complete the Code of Conduct course within 10 days of joining.\n"
        "- Meet your onboarding buddy, who is assigned by your manager.\n\n"
        "## First 90 days\n"
        "- Probation period is 90 days. The probation review meeting is held in week 12.\n",
        encoding="utf-8",
    )


def main():
    OUT.mkdir(exist_ok=True)
    leave_policy_docx(OUT / "HR_Leave_Policy.docx")
    it_sla_pdf(OUT / "IT_Support_SLA.pdf")
    scanned_expense_pdf(OUT / "Travel_Expense_Policy_scanned.pdf")
    rate_card_xlsx(OUT / "Support_Plans_and_Escalations.xlsx")
    ops_meeting_vtt(OUT / "Weekly_Ops_Review_transcript.vtt")
    onboarding_txt(OUT / "Onboarding_Checklist.md")
    print(f"Sample documents written to {OUT}")


if __name__ == "__main__":
    main()
