"""Creates LARGE, FICTIONAL demo documents (Word, Excel, CSV) in documents/.

The company ("Brightline Services"), people, customers and figures are all invented.
A fixed random seed makes the files identical on every run, so test questions keep
the same answers.

    uv run python scripts/make_demo_docs.py
    uv run python -m ingestion.run          # then index them
"""
from __future__ import annotations

import csv
import random
from datetime import date, datetime, timedelta
from pathlib import Path

import docx
import openpyxl
from docx.shared import Pt
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

OUT = Path(__file__).resolve().parent.parent / "documents"
COMPANY = "Brightline Services"
rng = random.Random(20260101)

FIRST = ["Aarav", "Priya", "Rohan", "Ananya", "Vikram", "Sneha", "Arjun", "Kavya", "Rahul", "Meera", "Karan",
         "Divya", "Aditya", "Pooja", "Siddharth", "Neha", "Manish", "Ritu", "Nikhil", "Shreya", "James", "Emily",
         "Michael", "Sarah", "David", "Laura", "Daniel", "Olivia", "Carlos", "Maria", "Jose", "Ana", "Miguel",
         "Lucia", "Grace", "Paolo", "Joy", "Mark", "Kim", "Ryan", "Fatima", "Omar", "Leila", "Hassan", "Chen",
         "Wei", "Mei", "Tom", "Hannah", "Ben"]
LAST = ["Sharma", "Patel", "Iyer", "Reddy", "Nair", "Gupta", "Mehta", "Singh", "Kapoor", "Rao", "Joshi", "Das",
        "Smith", "Johnson", "Brown", "Miller", "Davis", "Garcia", "Martinez", "Lopez", "Santos", "Reyes", "Cruz",
        "Bautista", "Mendoza", "Khan", "Ali", "Hussain", "Wang", "Li", "Zhang", "Taylor", "Wilson", "Clark",
        "Lewis", "Walker", "Hall", "Young", "King", "Wright"]
SITES = ["Noida", "Bengaluru", "Manila", "Cebu", "Dallas", "Phoenix", "Mexico City"]
DEPTS = {
    "Customer Support": ["Support Associate", "Senior Support Associate", "Team Lead", "Quality Analyst", "Operations Manager"],
    "Technical Support": ["Technical Support Engineer", "Senior Technical Engineer", "L3 Specialist", "Team Lead", "Support Manager"],
    "Sales": ["Sales Executive", "Account Executive", "Senior Account Manager", "Sales Manager"],
    "Collections": ["Collections Agent", "Senior Collections Agent", "Collections Supervisor"],
    "Workforce Management": ["WFM Analyst", "Real-Time Analyst", "WFM Manager"],
    "Human Resources": ["HR Generalist", "Recruiter", "HR Business Partner", "HR Manager"],
    "IT": ["Service Desk Analyst", "Systems Administrator", "Network Engineer", "Security Analyst", "IT Manager"],
    "Finance": ["Accounts Executive", "Financial Analyst", "Payroll Specialist", "Finance Manager"],
    "Training": ["Trainer", "Senior Trainer", "Training Manager"],
    "Quality Assurance": ["QA Analyst", "Senior QA Analyst", "QA Manager"],
}
CLIENTS = ["Northwind Telecom", "Bluepeak Bank", "Orion Health", "Summit Retail", "Vertex Insurance",
           "Harbor Energy", "Cobalt Airlines", "Maple Utilities", "Zenith Streaming", "Atlas Logistics"]


def person() -> str:
    return f"{rng.choice(FIRST)} {rng.choice(LAST)}"


def rand_date(start: date, end: date) -> date:
    return start + timedelta(days=rng.randrange((end - start).days + 1))


# ======================================================================= Word
def add_table(d, header: list[str], rows: list[list]):
    t = d.add_table(rows=1, cols=len(header))
    t.style = "Light Grid Accent 1"
    for cell, text in zip(t.rows[0].cells, header):
        cell.text = text
    for row in rows:
        for cell, text in zip(t.add_row().cells, row):
            cell.text = str(text)
    d.add_paragraph()


def employee_handbook(path: Path):
    d = docx.Document()
    d.styles["Normal"].font.size = Pt(11)
    d.add_heading(f"{COMPANY} Employee Handbook (DEMO)", 0)
    d.add_paragraph("Fictional demo document. Version 4.2, effective 1 April 2026. Owner: Human Resources. "
                    f"Applies to all employees of {COMPANY} at every site: {', '.join(SITES)}.")

    d.add_heading("1. About the company", 1)
    d.add_paragraph(f"{COMPANY} provides customer experience, technical support, sales and collections services "
                    f"for {len(CLIENTS)} enterprise clients from {len(SITES)} delivery centres. Our values are "
                    "Customer First, Ownership, Integrity, Continuous Learning and One Team.")
    d.add_heading("2. Working hours and shifts", 1)
    d.add_paragraph("The standard working week is 45 hours including a 60-minute meal break per shift, over five days. "
                    "Operations run 24x7, so shifts are assigned by Workforce Management (WFM) two weeks in advance.")
    add_table(d, ["Shift", "Timing (local)", "Allowance"], [
        ["Morning", "06:00 - 15:00", "None"],
        ["General", "09:00 - 18:00", "None"],
        ["Evening", "14:00 - 23:00", "INR 150 / USD 4 per shift"],
        ["Night", "21:00 - 06:00", "INR 400 / USD 10 per shift plus free transport"],
        ["Split", "07:00 - 11:00 and 16:00 - 21:00", "INR 250 / USD 6 per shift"],
    ])
    d.add_paragraph("Shift swaps must be requested in the WFM tool at least 48 hours before the shift and approved "
                    "by both team leads. A maximum of 4 swaps per month is allowed.")
    d.add_heading("3. Attendance and punctuality", 1)
    d.add_paragraph("Employees must log in to the telephony system within 3 minutes of shift start. Three late logins "
                    "in a calendar month count as one half-day of unplanned absence. Unplanned absence above 3% of "
                    "scheduled hours in a quarter triggers a performance conversation with the team lead.")
    d.add_paragraph("No-call-no-show (absence without informing the team lead before shift start) for 3 consecutive "
                    "shifts is treated as job abandonment.")
    d.add_heading("4. Leave", 1)
    add_table(d, ["Leave type", "Entitlement per year", "Carry-over", "Approval"], [
        ["Earned leave", "18 days (accrued 1.5 per month)", "Up to 30 days", "Team lead, 14 days notice"],
        ["Casual leave", "8 days", "Not carried over", "Team lead, 1 day notice"],
        ["Sick leave", "10 days", "Not carried over", "Medical certificate above 2 days"],
        ["Maternity leave", "26 weeks paid", "-", "HR, 8 weeks notice"],
        ["Paternity leave", "10 working days", "-", "HR, within 3 months of birth"],
        ["Bereavement leave", "5 days", "-", "Team lead"],
        ["Marriage leave", "5 days (once)", "-", "HR, 30 days notice"],
        ["Volunteering day", "2 days", "-", "Manager"],
    ])
    d.add_paragraph("Leave blackout periods apply during client peak seasons (for retail clients: 15 November to "
                    "5 January). Leave in a blackout period needs approval from the Operations Manager.")
    d.add_heading("5. Compensation and payroll", 1)
    d.add_paragraph("Salaries are paid on the last working day of each month. Payslips are available in the HR portal "
                    "from the 28th. Payroll queries must be raised by the 5th of the following month.")
    add_table(d, ["Component", "Description"], [
        ["Basic salary", "50% of fixed pay"],
        ["House rent allowance", "40% of basic salary"],
        ["Performance incentive", "Up to 15% of monthly fixed pay, based on the scorecard"],
        ["Attendance bonus", "INR 1,500 / USD 40 for 100% attendance in a month"],
        ["Referral bonus", "INR 15,000 / USD 400 per hire who completes 90 days"],
        ["Language premium", "10% of fixed pay for certified second-language agents"],
    ])
    d.add_heading("6. Performance management", 1)
    d.add_paragraph("Agents are measured on a monthly scorecard. Ratings are given twice a year (April and October) "
                    "on a 5-point scale. Promotion requires two consecutive ratings of 4 or above and at least 12 "
                    "months in the current role.")
    add_table(d, ["Metric", "Weight", "Target"], [
        ["Quality score", "30%", "90% or above"],
        ["Customer satisfaction (CSAT)", "25%", "85% or above"],
        ["Average handle time (AHT)", "15%", "Within 10% of the client target"],
        ["First contact resolution (FCR)", "15%", "75% or above"],
        ["Schedule adherence", "15%", "92% or above"],
    ])
    d.add_heading("7. Code of conduct", 1)
    for text in [
        "Treat customers and colleagues with respect; harassment and discrimination are never tolerated.",
        "Do not accept gifts above INR 2,000 / USD 25 in value from clients or vendors.",
        "Declare any conflict of interest to HR within 7 days of becoming aware of it.",
        "Mobile phones are not allowed on the production floor; store them in the lockers provided.",
        "Customer data must never be written down, photographed or copied outside approved systems.",
    ]:
        d.add_paragraph(text, style="List Bullet")
    d.add_heading("8. Disciplinary process", 1)
    d.add_paragraph("Minor breaches: verbal warning, then written warning, then final written warning within a "
                    "rolling 12 months. Gross misconduct (fraud, data theft, violence, harassment) may lead to "
                    "immediate termination after an investigation completed within 15 working days.")
    d.add_heading("9. Travel and expenses", 1)
    add_table(d, ["Expense", "Limit", "Notes"], [
        ["Domestic flight", "Economy class", "Booked through the travel desk only"],
        ["Hotel (metro city)", "INR 6,500 / USD 150 per night", "Including taxes"],
        ["Hotel (other city)", "INR 4,500 / USD 110 per night", "Including taxes"],
        ["Meals", "INR 1,200 / USD 50 per day", "Itemised receipts required"],
        ["Local taxi", "Actuals", "App-based taxis preferred"],
    ])
    d.add_paragraph("Expense claims must be submitted within 30 days of the trip. Claims are reimbursed with the next "
                    "payroll if approved by the 20th of the month.")
    d.add_heading("10. Exit process", 1)
    d.add_paragraph("Notice period: 30 days for associates, 60 days for team leads and above. Unused earned leave is "
                    "paid out at exit up to 30 days. Full and final settlement is paid within 45 days of the last "
                    "working day, after assets are returned.")
    d.save(path)


def it_security_policy(path: Path):
    d = docx.Document()
    d.add_heading(f"{COMPANY} Information Security Policy (DEMO)", 0)
    d.add_paragraph("Fictional demo document. Policy ID ISP-001, version 3.0, approved by the CISO on 10 February 2026. "
                    "Reviewed every 12 months.")
    sections = [
        ("Purpose and scope", "This policy protects the confidentiality, integrity and availability of client and "
         f"company information. It applies to all employees, contractors and vendors with access to {COMPANY} systems."),
        ("Roles and responsibilities", "The CISO owns this policy. Site IT managers enforce it locally. Every employee "
         "must complete security awareness training within 7 days of joining and every 6 months after that."),
        ("Acceptable use", "Company devices are for business use. Installing unapproved software, using personal "
         "cloud storage, or connecting personal USB storage devices is prohibited. Social media use is blocked on "
         "production floor systems."),
        ("Clean desk and screen", "Screens lock automatically after 5 minutes of inactivity. Users must lock screens "
         "(Windows + L) whenever they leave their desk. No paper is allowed on the production floor."),
        ("Remote work", "Remote work requires the company VPN with multi-factor authentication, a company-managed "
         "laptop, a private room, and a wired or WPA2/WPA3-secured home network. Public Wi-Fi is not allowed."),
        ("Email security", "Suspicious emails must be reported with the Report Phish button. External emails are "
         "tagged [EXTERNAL]. Auto-forwarding to external addresses is blocked."),
        ("Backups", "Critical servers are backed up daily with 35-day retention; file shares weekly with 12-week "
         "retention. Restore tests are performed quarterly."),
        ("Vendor security", "Vendors handling client data must sign a data processing agreement and provide an "
         "ISO 27001 certificate or SOC 2 Type II report every year."),
    ]
    for i, (title, text) in enumerate(sections, 1):
        d.add_heading(f"{i}. {title}", 1)
        d.add_paragraph(text)
    d.add_heading(f"{len(sections) + 1}. Passwords and authentication", 1)
    add_table(d, ["Account type", "Minimum length", "Expiry", "MFA", "Lockout"], [
        ["Standard user", "12 characters", "90 days", "Required for email and VPN", "5 failed attempts, 30 minutes"],
        ["Privileged / admin", "16 characters", "60 days", "Always required", "3 failed attempts, manual unlock"],
        ["Service account", "24 characters", "365 days", "Not applicable", "Monitored, no lockout"],
        ["Client application", "As per client policy", "As per client", "As per client", "As per client"],
    ])
    d.add_heading(f"{len(sections) + 2}. Data classification", 1)
    add_table(d, ["Class", "Examples", "Handling"], [
        ["Public", "Marketing brochures, website content", "No restrictions"],
        ["Internal", "Org charts, internal announcements", "Employees only"],
        ["Confidential", "Client contracts, salary data, process documents", "Need-to-know, encrypted in transit"],
        ["Restricted", "Card numbers, health records, national IDs, passwords", "Encrypted at rest and in transit, "
         "access logged, never stored on endpoints"],
    ])
    d.add_heading(f"{len(sections) + 3}. Security incident response", 1)
    d.add_paragraph("Report any suspected incident to the Security Operations Centre (SOC) within 1 hour of noticing it, "
                    "through the IT portal category 'Security Incident' or the SOC hotline extension 7777.")
    add_table(d, ["Severity", "Example", "Response time", "Client notification"], [
        ["SEV-1", "Confirmed data breach, ransomware", "15 minutes, 24x7", "Within 24 hours"],
        ["SEV-2", "Malware on a single device, lost laptop", "1 hour", "Within 72 hours if client data involved"],
        ["SEV-3", "Phishing email reported, policy violation", "4 business hours", "Not required"],
        ["SEV-4", "Suspicious activity, no impact", "1 business day", "Not required"],
    ])
    d.add_heading(f"{len(sections) + 4}. Access reviews", 1)
    d.add_paragraph("Managers review their team's access to client systems every quarter. Access of leavers is "
                    "removed within 4 hours of exit; access of movers within 2 business days of the role change.")
    d.add_heading(f"{len(sections) + 5}. Exceptions and violations", 1)
    d.add_paragraph("Exceptions need written CISO approval, are valid for at most 6 months and are recorded in the risk "
                    "register. Violations are handled under the disciplinary process in the Employee Handbook.")
    d.save(path)


def customer_service_sop(path: Path):
    d = docx.Document()
    d.add_heading(f"{COMPANY} Customer Service Standard Operating Procedure (DEMO)", 0)
    d.add_paragraph("Fictional demo document. SOP-CS-014, version 2.3, effective 1 March 2026. Owner: Operations Excellence.")
    d.add_heading("1. Call opening", 1)
    d.add_paragraph("Answer within 3 rings. Greet with: 'Thank you for calling [client brand], my name is [first name]. "
                    "How may I help you today?' Verify the customer with two of: registered phone number, date of birth, "
                    "last 4 digits of the account number, or a one-time passcode.")
    d.add_heading("2. Hold and transfer", 1)
    d.add_paragraph("Ask permission before placing a customer on hold. Maximum hold time is 2 minutes; check back every "
                    "60 seconds. Warm-transfer only: brief the receiving agent before connecting the customer.")
    d.add_heading("3. Call closing", 1)
    d.add_paragraph("Summarise the resolution, confirm any reference number, ask 'Is there anything else I can help you "
                    "with?' and invite the customer to complete the satisfaction survey.")
    d.add_heading("4. Ticket priorities and targets", 1)
    add_table(d, ["Priority", "Definition", "First response", "Resolution target"], [
        ["P1 - Critical", "Service down for many customers, safety or fraud risk", "15 minutes", "4 hours"],
        ["P2 - High", "Single customer fully blocked, billing error above USD 500", "1 hour", "1 business day"],
        ["P3 - Medium", "Feature not working with a workaround", "4 hours", "3 business days"],
        ["P4 - Low", "Question, information request, feedback", "1 business day", "5 business days"],
    ])
    d.add_heading("5. Escalation matrix", 1)
    add_table(d, ["Level", "Who", "When", "Contact"], [
        ["L1", "Support associate", "All new contacts", "Queue"],
        ["L2", "Senior associate / technical engineer", "Not resolved in first contact or needs system access", "L2 queue"],
        ["L3", "Team lead", "Customer asks for a supervisor, or SLA at risk", "Team lead hotline"],
        ["L4", "Operations manager", "P1 incidents, complaints to regulators or social media", "Ops bridge line"],
        ["L5", "Client account director", "Repeat P1, legal threats, media", "Account director (email + phone)"],
    ])
    d.add_heading("6. Complaint handling", 1)
    d.add_paragraph("Log every complaint with category 'Complaint' within 30 minutes of the contact. Acknowledge in writing "
                    "within 24 hours and resolve within 7 calendar days. If not resolved in 7 days, send a holding update "
                    "every 3 days. Complaints mentioning a regulator, ombudsman or lawyer go straight to L4.")
    d.add_heading("7. Refunds and goodwill credits", 1)
    add_table(d, ["Role", "Goodwill credit limit", "Refund limit"], [
        ["Support associate", "USD 25", "USD 100"],
        ["Senior associate", "USD 75", "USD 300"],
        ["Team lead", "USD 200", "USD 1,000"],
        ["Operations manager", "USD 500", "USD 5,000"],
        ["Client approval", "Above USD 500", "Above USD 5,000"],
    ])
    d.add_heading("8. Quality monitoring", 1)
    d.add_paragraph("QA analysts evaluate at least 6 contacts per agent per month: 4 calls, 1 email and 1 chat. "
                    "Fatal errors (failed verification, sharing data with an unverified caller, rudeness, wrong refund) "
                    "score the contact 0%. Agents may dispute an evaluation within 3 business days.")
    d.add_heading("9. Chat and email standards", 1)
    d.add_paragraph("Chat: first response within 30 seconds, no more than 3 concurrent chats, close inactive chats after "
                    "5 minutes with a warning at 3 minutes. Email: respond within 24 hours, use the approved templates, "
                    "and never include full card or account numbers.")
    d.add_heading("10. Client-specific notes", 1)
    add_table(d, ["Client", "Line of business", "Languages", "Special rule"], [
        [c, lob, lang, rule] for c, lob, lang, rule in zip(CLIENTS,
            ["Telecom support", "Banking support", "Healthcare scheduling", "Retail orders", "Claims intake",
             "Billing and outages", "Reservations", "Billing", "Subscriptions", "Shipment tracking"],
            ["English, Hindi", "English", "English, Spanish", "English, Spanish", "English",
             "English", "English, Spanish, Tagalog", "English", "English, Hindi", "English, Spanish"],
            ["Offer the loyalty plan before any cancellation", "Two-factor verification on every call",
             "No medical advice; transfer clinical questions to nurses", "Free return label above USD 50",
             "Record claim number in the first 2 minutes", "Outage calls tagged P1 when more than 100 customers affected",
             "Rebooking fee waived within 24 hours of booking", "Payment plans up to 6 months need L3 approval",
             "Refund only the current billing cycle", "Lost parcel claims after 10 days in transit"])
    ])
    d.save(path)


# ======================================================================= Excel
def style_sheet(ws, widths: list[int]):
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F4E78")
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"


def employee_directory(path: Path) -> list[dict]:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Employees"
    header = ["Employee ID", "Full Name", "Department", "Job Title", "Site", "Manager", "Date of Joining",
              "Employment Type", "Shift", "Email", "Status"]
    ws.append(header)
    employees = []
    managers = {d: person() for d in DEPTS}
    for i in range(1, 601):
        dept = rng.choices(list(DEPTS), weights=[30, 18, 10, 8, 5, 5, 8, 5, 5, 6])[0]
        name = person()
        e = {
            "id": f"BLS{10000 + i}", "name": name, "dept": dept, "title": rng.choice(DEPTS[dept]),
            "site": rng.choice(SITES), "manager": managers[dept],
            "doj": rand_date(date(2016, 1, 1), date(2026, 3, 31)),
            "type": rng.choices(["Full-time", "Part-time", "Contract"], weights=[80, 8, 12])[0],
            "shift": rng.choice(["Morning", "General", "Evening", "Night", "Split"]),
            "status": rng.choices(["Active", "On Leave", "Notice Period"], weights=[92, 4, 4])[0],
        }
        e["email"] = f"{name.lower().replace(' ', '.')}{i}@brightline-demo.example"
        employees.append(e)
        ws.append([e["id"], e["name"], e["dept"], e["title"], e["site"], e["manager"], e["doj"], e["type"],
                   e["shift"], e["email"], e["status"]])
    style_sheet(ws, [12, 22, 22, 28, 14, 22, 14, 16, 10, 40, 14])

    ds = wb.create_sheet("Departments")
    ds.append(["Department", "Head", "Headcount", "Cost Centre", "Annual Budget (USD)"])
    for n, dept in enumerate(DEPTS, 1):
        count = sum(1 for e in employees if e["dept"] == dept)
        ds.append([dept, managers[dept], count, f"CC-{100 + n * 10}", count * rng.randrange(14000, 26000, 500)])
    style_sheet(ds, [24, 22, 12, 12, 20])

    ss = wb.create_sheet("Sites")
    ss.append(["Site", "Country", "Address", "Seats", "Site Head", "Opened"])
    countries = {"Noida": "India", "Bengaluru": "India", "Manila": "Philippines", "Cebu": "Philippines",
                 "Dallas": "USA", "Phoenix": "USA", "Mexico City": "Mexico"}
    for s in SITES:
        ss.append([s, countries[s], f"Tower {rng.choice('ABCDE')}, {rng.randint(10, 999)} Demo Business Park, {s}",
                   rng.randrange(300, 2500, 50), person(), rng.randint(2008, 2022)])
    style_sheet(ss, [14, 12, 46, 8, 22, 8])
    wb.save(path)
    return employees


def sales_transactions(path: Path, employees: list[dict]):
    products = [
        ("PRD-101", "Inbound Voice Support - Standard", "Voice", 18.0),
        ("PRD-102", "Inbound Voice Support - Premium", "Voice", 26.5),
        ("PRD-103", "Outbound Sales Campaign", "Voice", 22.0),
        ("PRD-201", "Chat Support", "Digital", 14.0),
        ("PRD-202", "Email Support", "Digital", 9.5),
        ("PRD-203", "Social Media Care", "Digital", 16.0),
        ("PRD-301", "Technical Helpdesk L1", "Technical", 24.0),
        ("PRD-302", "Technical Helpdesk L2", "Technical", 38.0),
        ("PRD-401", "Collections - Early Stage", "Collections", 20.0),
        ("PRD-402", "Collections - Late Stage", "Collections", 29.0),
        ("PRD-501", "Back Office Processing", "Back Office", 12.0),
        ("PRD-502", "Content Moderation", "Back Office", 15.5),
        ("PRD-601", "Analytics & Reporting Add-on", "Add-on", 4500.0),
        ("PRD-602", "Quality Audit Add-on", "Add-on", 3200.0),
    ]
    reps = [e for e in employees if e["dept"] == "Sales"]
    regions = {"North America": ["Dallas", "Phoenix"], "APAC": ["Manila", "Cebu"], "India": ["Noida", "Bengaluru"],
               "LATAM": ["Mexico City"]}

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Transactions"
    ws.append(["Order ID", "Order Date", "Client", "Region", "Delivery Site", "Product Code", "Product",
               "Category", "Quantity (hours or units)", "Unit Price (USD)", "Discount %", "Net Amount (USD)",
               "Sales Rep", "Payment Status"])
    for i in range(1, 2501):
        p = rng.choice(products)
        region = rng.choice(list(regions))
        qty = rng.randint(1, 3) if p[2] == "Add-on" else rng.randrange(200, 8000, 10)
        disc = rng.choice([0, 0, 0, 5, 7.5, 10, 12.5, 15])
        net = round(qty * p[3] * (1 - disc / 100), 2)
        ws.append([f"SO-2025-{i:05d}", rand_date(date(2025, 1, 1), date(2025, 12, 31)), rng.choice(CLIENTS), region,
                   rng.choice(regions[region]), p[0], p[1], p[2], qty, p[3], disc, net, rng.choice(reps)["name"],
                   rng.choices(["Paid", "Pending", "Overdue"], weights=[78, 15, 7])[0]])
    for row in ws.iter_rows(min_row=2, min_col=2, max_col=2):
        row[0].number_format = "yyyy-mm-dd"
    style_sheet(ws, [16, 12, 20, 15, 14, 12, 34, 12, 12, 12, 10, 16, 22, 14])

    ps = wb.create_sheet("Products")
    ps.append(["Product Code", "Product", "Category", "Unit Price (USD)", "Billing Unit"])
    for p in products:
        ps.append([*p, "per engagement" if p[2] == "Add-on" else "per productive hour"])
    style_sheet(ps, [12, 34, 12, 16, 20])

    ts = wb.create_sheet("Quarterly Targets")
    ts.append(["Region", "Q1 Target (USD)", "Q2 Target (USD)", "Q3 Target (USD)", "Q4 Target (USD)", "Regional Head"])
    for r in regions:
        base = rng.randrange(2_000_000, 6_000_000, 50_000)
        ts.append([r, base, int(base * 1.05), int(base * 1.1), int(base * 1.2), person()])
    style_sheet(ts, [16, 16, 16, 16, 16, 22])
    wb.save(path)


def it_asset_inventory(path: Path, employees: list[dict]):
    models = {
        "Laptop": ["Dell Latitude 5440", "Lenovo ThinkPad T14", "HP EliteBook 840"],
        "Desktop": ["Dell OptiPlex 7010", "HP ProDesk 400", "Lenovo ThinkCentre M70"],
        "Headset": ["Jabra Evolve2 40", "Poly Blackwire 3320", "Logitech H570e"],
        "Monitor": ["Dell P2422H", "LG 24MK600", "HP E24 G5"],
        "Mobile": ["Samsung Galaxy A54", "iPhone 13"],
    }
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Assets"
    ws.append(["Asset Tag", "Asset Type", "Model", "Serial Number", "Assigned To", "Employee ID", "Site",
               "Purchase Date", "Warranty End", "Purchase Cost (USD)", "Condition", "OS / Firmware", "Last Audit"])
    costs = {"Laptop": (850, 1400), "Desktop": (600, 950), "Headset": (60, 180), "Monitor": (150, 320), "Mobile": (300, 900)}
    for i in range(1, 1201):
        kind = rng.choices(list(models), weights=[35, 20, 30, 10, 5])[0]
        e = rng.choice(employees)
        bought = rand_date(date(2020, 1, 1), date(2026, 2, 28))
        model = rng.choice(models[kind])
        if kind in ("Laptop", "Desktop"):
            firmware = rng.choice(["Windows 11 23H2", "Windows 11 24H2", "Windows 10 22H2"])
        elif kind == "Mobile":
            firmware = "Android 14" if "Samsung" in model else "iOS 18"
        else:
            firmware = f"FW {rng.choice(['2.4', '2.6', '3.1'])}"
        ws.append([f"BLS-AST-{i:05d}", kind, model,
                   "".join(rng.choice("ABCDEFGHJKLMNPQRSTUVWXYZ0123456789") for _ in range(10)),
                   e["name"], e["id"], e["site"], bought, bought + timedelta(days=365 * rng.choice([1, 3, 3, 4])),
                   rng.randint(*costs[kind]), rng.choices(["Good", "Fair", "Needs Repair", "Retired"], weights=[70, 20, 6, 4])[0],
                   firmware,
                   rand_date(date(2025, 6, 1), date(2026, 3, 31))])
    for row in ws.iter_rows(min_row=2):
        for c in (row[7], row[8], row[12]):
            c.number_format = "yyyy-mm-dd"
    style_sheet(ws, [16, 10, 22, 14, 22, 12, 14, 12, 12, 12, 13, 18, 12])
    wb.save(path)


# ======================================================================= CSV
def support_tickets(path: Path, employees: list[dict]):
    agents = [e for e in employees if e["dept"] in ("Customer Support", "Technical Support")]
    issues = {
        "Billing": ["Customer charged twice for the monthly plan", "Late fee applied despite payment on time",
                    "Refund not received after 10 days", "Invoice shows wrong tax amount", "Autopay failed with card declined"],
        "Technical": ["Mobile app crashes on login", "Unable to reset password, OTP not received",
                      "Internet connection drops every evening", "Error 503 when submitting the online form",
                      "Smart TV app shows blank screen"],
        "Account": ["Customer wants to update registered address", "Request to close the account",
                    "Account locked after failed logins", "Change of ownership request", "Add authorised user"],
        "Order": ["Order delayed beyond promised date", "Wrong item delivered", "Parcel marked delivered but not received",
                  "Request to cancel order before shipping", "Damaged product on arrival"],
        "Complaint": ["Rude behaviour by previous agent", "Repeated calls without resolution",
                      "Complaint about long wait time on hold", "Unhappy with retention offer", "Escalation to ombudsman threatened"],
    }
    sla_hours = {"P1": 4, "P2": 24, "P3": 72, "P4": 120}
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Ticket ID", "Created At", "Client", "Channel", "Category", "Summary", "Priority", "Status",
                    "Assigned Agent", "Agent Site", "Resolution Hours", "SLA Met", "CSAT (1-5)", "Escalation Level"])
        for i in range(1, 3001):
            cat = rng.choices(list(issues), weights=[28, 30, 15, 20, 7])[0]
            pr = rng.choices(["P1", "P2", "P3", "P4"], weights=[4, 18, 48, 30])[0]
            status = rng.choices(["Resolved", "Closed", "Open", "In Progress", "Pending Customer"], weights=[45, 30, 8, 10, 7])[0]
            agent = rng.choice(agents)
            created = datetime(2025, 7, 1) + timedelta(minutes=rng.randrange(0, 60 * 24 * 270))
            done = status in ("Resolved", "Closed")
            hours = round(rng.uniform(0.3, sla_hours[pr] * 1.6), 1) if done else ""
            w.writerow([f"TCK-{100000 + i}", created.strftime("%Y-%m-%d %H:%M"), rng.choice(CLIENTS),
                        rng.choice(["Voice", "Chat", "Email", "Social"]), cat, rng.choice(issues[cat]), pr, status,
                        agent["name"], agent["site"], hours,
                        ("Yes" if hours <= sla_hours[pr] else "No") if done else "",
                        rng.choices([1, 2, 3, 4, 5], weights=[5, 8, 15, 35, 37])[0] if done else "",
                        "L4" if cat == "Complaint" and pr == "P1" else rng.choices(["L1", "L2", "L3"], weights=[70, 22, 8])[0]])


def training_records(path: Path, employees: list[dict]):
    courses = [
        ("TRN-01", "New Hire Orientation", 8, "Mandatory"), ("TRN-02", "Information Security Awareness", 2, "Mandatory"),
        ("TRN-03", "Data Privacy and PCI-DSS", 3, "Mandatory"), ("TRN-04", "Anti-Harassment (POSH)", 2, "Mandatory"),
        ("TRN-05", "Customer Empathy and Soft Skills", 6, "Role-based"), ("TRN-06", "De-escalation Techniques", 4, "Role-based"),
        ("TRN-07", "CRM Tool Proficiency", 5, "Role-based"), ("TRN-08", "Advanced Troubleshooting", 12, "Role-based"),
        ("TRN-09", "Collections Compliance (FDCPA)", 6, "Role-based"), ("TRN-10", "Team Lead Essentials", 16, "Leadership"),
        ("TRN-11", "Coaching for Performance", 8, "Leadership"), ("TRN-12", "Excel for Analysts", 10, "Optional"),
    ]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Record ID", "Employee ID", "Employee Name", "Department", "Course Code", "Course Name", "Type",
                    "Duration (hours)", "Completion Date", "Score %", "Result", "Trainer", "Certificate Expiry"])
        trainers = [person() for _ in range(12)]
        n = 0
        for e in employees:
            for c in rng.sample(courses, rng.randint(3, 7)):
                n += 1
                score = rng.randint(55, 100)
                done = rand_date(max(e["doj"], date(2024, 1, 1)), date(2026, 3, 31))
                expiry = done + timedelta(days=365) if c[3] == "Mandatory" else ""
                w.writerow([f"TR-{n:06d}", e["id"], e["name"], e["dept"], c[0], c[1], c[3], c[2], done,
                            score, "Pass" if score >= 70 else "Fail", rng.choice(trainers), expiry])


def main():
    OUT.mkdir(exist_ok=True)
    employee_handbook(OUT / "Employee_Handbook_DEMO.docx")
    it_security_policy(OUT / "Information_Security_Policy_DEMO.docx")
    customer_service_sop(OUT / "Customer_Service_SOP_DEMO.docx")
    employees = employee_directory(OUT / "Employee_Directory_DEMO.xlsx")
    sales_transactions(OUT / "Sales_Transactions_2025_DEMO.xlsx", employees)
    it_asset_inventory(OUT / "IT_Asset_Inventory_DEMO.xlsx", employees)
    support_tickets(OUT / "Support_Tickets_DEMO.csv", employees)
    training_records(OUT / "Training_Records_DEMO.csv", employees)
    for p in sorted(OUT.glob("*_DEMO.*")):
        print(f"  {p.name:45} {p.stat().st_size / 1024:8.0f} KB")


if __name__ == "__main__":
    main()
