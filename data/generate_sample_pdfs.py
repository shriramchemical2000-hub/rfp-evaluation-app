"""
Generates four fictional supplier RFP response PDFs for the same synthetic
procurement request (a mid-size manufacturer replacing its plant maintenance
scheduling system). Each proposal deliberately varies in strengths,
weaknesses, price, schedule, evidence quality, and missing information, per
the project brief. No real supplier or confidential data is used - all
company names, people, and figures are fictional.

Run: python data/generate_sample_pdfs.py
"""

import os
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.lib import colors
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, ListFlowable, ListItem
)

OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sample_pdfs")
os.makedirs(OUT_DIR, exist_ok=True)

styles = getSampleStyleSheet()
styles.add(ParagraphStyle(name="SectionHeading", parent=styles["Heading2"],
                           spaceBefore=14, spaceAfter=6, textColor=colors.HexColor("#1F3B57")))
styles.add(ParagraphStyle(name="ProposalTitle", parent=styles["Title"],
                           textColor=colors.HexColor("#1F3B57")))
BODY = styles["BodyText"]


def bullets(items):
    return ListFlowable(
        [ListItem(Paragraph(i, BODY), leftIndent=10) for i in items],
        bulletType="bullet", start="-",
    )


def build_pdf(filename, title, subtitle, sections, price_table_data, price_note):
    doc = SimpleDocTemplate(
        os.path.join(OUT_DIR, filename), pagesize=letter,
        topMargin=0.75 * inch, bottomMargin=0.75 * inch,
        leftMargin=0.85 * inch, rightMargin=0.85 * inch,
    )
    story = [
        Paragraph(title, styles["ProposalTitle"]),
        Paragraph(subtitle, styles["Italic"]),
        Spacer(1, 16),
    ]

    for heading, body in sections:
        story.append(Paragraph(heading, styles["SectionHeading"]))
        if isinstance(body, list):
            for item in body:
                if isinstance(item, tuple) and item[0] == "bullets":
                    story.append(bullets(item[1]))
                else:
                    story.append(Paragraph(item, BODY))
                    story.append(Spacer(1, 4))
        else:
            story.append(Paragraph(body, BODY))

    story.append(Paragraph("Price Table and Assumptions", styles["SectionHeading"]))
    table = Table(price_table_data, hAlign="LEFT", colWidths=[2.6 * inch, 1.6 * inch, 2.4 * inch])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F3B57")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F2F5F8")]),
    ]))
    story.append(table)
    story.append(Spacer(1, 6))
    story.append(Paragraph(price_note, BODY))

    doc.build(story)
    print(f"Created {filename}")


# ---------------------------------------------------------------------------
# RFP context shared across all four proposals (kept short, referenced by each)
# ---------------------------------------------------------------------------
RFP_CONTEXT = (
    "In response to RFP-2026-MTX-014 issued by Meridian Industrial Group for a cloud-based "
    "plant maintenance scheduling and work-order platform covering four manufacturing sites."
)

# ---------------------------------------------------------------------------
# 1. Apex Systems - strong technical design and security; higher price; moderate schedule
# ---------------------------------------------------------------------------
build_pdf(
    filename="Apex_Systems_Proposal.pdf",
    title="Apex Systems - RFP Response",
    subtitle=RFP_CONTEXT,
    sections=[
        ("Executive Summary", [
            "Apex Systems proposes a purpose-built maintenance scheduling platform on a "
            "microservices architecture, designed for high-availability manufacturing "
            "environments. Our understanding of Meridian's requirement centers on unifying "
            "work-order management across four sites while meeting strict uptime and data "
            "residency requirements.",
        ]),
        ("Proposed Solution and Implementation Approach", [
            "The solution is built on a containerized microservices architecture (Kubernetes), "
            "with a dedicated integration layer supporting OPC-UA and MQTT connections to "
            "existing SCADA and CMMS systems. The platform scales horizontally per site and "
            "supports offline-first mobile work-order execution for technicians on the plant floor.",
            ("bullets", [
                "REST and event-driven (Kafka) integration options for ERP and SCADA systems",
                "Horizontal auto-scaling validated up to 50,000 work orders/month per site",
                "Multi-region deployment option for data residency compliance",
            ]),
        ]),
        ("Timeline, Team Structure, and Milestones", [
            "Total implementation: 22 weeks from contract signature to go-live across all four "
            "sites, phased two sites at a time to reduce cutover risk.",
            ("bullets", [
                "Weeks 1-3: Discovery and integration design workshops",
                "Weeks 4-10: Core platform configuration and Site 1 & 2 integration build",
                "Weeks 11-14: Site 1 & 2 UAT and go-live",
                "Weeks 15-19: Site 3 & 4 integration build",
                "Weeks 20-22: Site 3 & 4 UAT and go-live",
            ]),
            "Team: 1 Engagement Lead, 2 Integration Engineers, 1 Solutions Architect, "
            "1 QA Lead, and a dedicated Security Engineer for the compliance workstream.",
        ]),
        ("Security, Compliance, and Risk Controls", [
            "Apex Systems maintains ISO 27001 and SOC 2 Type II certifications, renewed annually "
            "(most recent SOC 2 report dated March 2026, available under NDA). All data is "
            "encrypted at rest (AES-256) and in transit (TLS 1.3). Role-based access control "
            "and full audit logging are standard on all environments.",
            ("bullets", [
                "Annual third-party penetration testing with remediation SLAs",
                "Configurable data residency: EU, US, or APAC hosting regions",
                "Full audit trail export for compliance reporting",
            ]),
            "Key risk identified: integration with Meridian's legacy SCADA historian (version "
            "7.2) may require a custom adapter; a 2-week discovery spike is included in the "
            "timeline above to scope this before Site 1 build begins.",
        ]),
        ("Support Model, Relevant Experience, and References", [
            "24/7 follow-the-sun support with a 1-hour critical-severity response SLA. Apex has "
            "delivered similar multi-site maintenance platforms for three other discrete "
            "manufacturing clients in the past four years, including a five-site automotive "
            "parts manufacturer in 2024.",
            "References available on request; case study summaries can be shared under NDA "
            "during vendor due diligence.",
        ]),
    ],
    price_table_data=[
        ["Item", "Cost", "Notes"],
        ["Implementation (one-time)", "$186,000", "Covers all 4 sites, phased delivery"],
        ["Annual platform license", "$94,000/yr", "Includes all 4 sites, unlimited users"],
        ["24/7 premium support", "$21,000/yr", "1-hour critical SLA"],
        ["Year 1 total", "$301,000", "Implementation + license + support"],
    ],
    price_note=(
        "Assumptions: pricing assumes standard SCADA integration scope; the legacy historian "
        "adapter (if required after discovery) is quoted separately and is not included above. "
        "Prices are in USD and valid for 90 days from proposal date."
    ),
)

# ---------------------------------------------------------------------------
# 2. BrightPath Tech - lowest price, fast timeline; weak compliance detail, limited experience
# ---------------------------------------------------------------------------
build_pdf(
    filename="BrightPath_Tech_Proposal.pdf",
    title="BrightPath Tech - RFP Response",
    subtitle=RFP_CONTEXT,
    sections=[
        ("Executive Summary", [
            "BrightPath Tech offers a lightweight, fast-to-deploy maintenance scheduling tool "
            "that gets Meridian up and running quickly and affordably. We understand the need "
            "to manage work orders across four sites and believe our platform's simplicity is "
            "an advantage for rapid adoption.",
        ]),
        ("Proposed Solution and Implementation Approach", [
            "A cloud-hosted, single-tenant SaaS application with a web dashboard and a mobile "
            "companion app. Configuration is done through a guided setup wizard rather than "
            "custom integration work, which keeps delivery time short.",
            ("bullets", [
                "CSV import/export for work orders and asset lists",
                "Basic REST API for future integrations (documentation in progress)",
                "Mobile app available on iOS and Android",
            ]),
        ]),
        ("Timeline, Team Structure, and Milestones", [
            "Total implementation: 6 weeks for all four sites simultaneously.",
            ("bullets", [
                "Week 1: Kickoff and account setup",
                "Weeks 2-3: Data import and configuration",
                "Weeks 4-5: User training (remote, self-serve videos plus two live sessions)",
                "Week 6: Go-live across all sites",
            ]),
            "Team: 1 Customer Success Manager and 1 part-time Implementation Specialist "
            "shared across concurrent customer onboardings.",
        ]),
        ("Security, Compliance, and Risk Controls", [
            "BrightPath Tech hosts on a major public cloud provider and encrypts data in "
            "transit. We are in the process of pursuing SOC 2 certification, targeted for "
            "completion within the next 12-18 months.",
            "Formal penetration testing has not yet been performed. Data residency is "
            "currently fixed to a single US region; a multi-region option is on our product "
            "roadmap but not committed to a date.",
        ]),
        ("Support Model, Relevant Experience, and References", [
            "Business-hours email and chat support (Monday-Friday, 8am-6pm ET); a paid add-on "
            "provides extended weekend coverage. BrightPath Tech was founded in 2023 and has "
            "primarily served small distribution and warehousing customers to date; this would "
            "be our first engagement with a multi-site discrete manufacturing client of "
            "Meridian's size.",
            "One reference customer (a regional warehousing company, single site) can be "
            "provided on request.",
        ]),
    ],
    price_table_data=[
        ["Item", "Cost", "Notes"],
        ["Implementation (one-time)", "$18,000", "All 4 sites, guided self-service setup"],
        ["Annual platform license", "$42,000/yr", "Up to 150 users included, all sites"],
        ["Extended support add-on", "$6,000/yr", "Optional weekend coverage"],
        ["Year 1 total", "$66,000", "Implementation + license (support add-on optional)"],
    ],
    price_note=(
        "Assumptions: pricing assumes customer performs data cleanup prior to CSV import and "
        "does not include custom SCADA/ERP integration work, which would be scoped and quoted "
        "separately if required. Prices are in USD."
    ),
)

# ---------------------------------------------------------------------------
# 3. NexaWorks - balanced; strongest implementation plan and support model
# ---------------------------------------------------------------------------
build_pdf(
    filename="NexaWorks_Proposal.pdf",
    title="NexaWorks - RFP Response",
    subtitle=RFP_CONTEXT,
    sections=[
        ("Executive Summary", [
            "NexaWorks proposes a proven maintenance scheduling platform backed by a detailed, "
            "risk-managed implementation plan and an experienced support organization. Our "
            "approach balances solid technical delivery with the change-management support "
            "Meridian's plant teams will need to adopt a new system successfully.",
        ]),
        ("Proposed Solution and Implementation Approach", [
            "A cloud-native platform with configurable workflows for preventive and corrective "
            "maintenance, integrated with common ERP systems (SAP PM, Oracle EAM) via "
            "pre-built connectors, plus a documented API for SCADA/historian integration.",
            ("bullets", [
                "Pre-built SAP PM and Oracle EAM connectors, configurable without custom code",
                "Documented REST API with sandbox environment for integration testing",
                "Role-based mobile app with offline sync for plant-floor technicians",
            ]),
        ]),
        ("Timeline, Team Structure, and Milestones", [
            "Total implementation: 14 weeks, with a detailed RACI and weekly steering "
            "checkpoints built into the plan from day one.",
            ("bullets", [
                "Weeks 1-2: Discovery, RACI sign-off, and integration scoping",
                "Weeks 3-7: Configuration, connector setup, and data migration (2 sites)",
                "Weeks 8-9: UAT, training, and hypercare planning for Sites 1-2",
                "Weeks 10-12: Configuration and migration for Sites 3-4",
                "Weeks 13-14: UAT, training, and phased go-live for Sites 3-4",
            ]),
            "Team: 1 Program Manager (dedicated, full-time for engagement duration), "
            "2 Implementation Consultants, 1 Integration Engineer, 1 Change Management "
            "Specialist for on-site training delivery at each plant.",
        ]),
        ("Security, Compliance, and Risk Controls", [
            "NexaWorks holds ISO 27001 certification and completes annual SOC 2 Type II audits. "
            "Data is encrypted at rest and in transit, with configurable retention policies and "
            "role-based access control. A named risk register is maintained jointly with the "
            "customer throughout delivery, reviewed at each weekly steering checkpoint.",
            ("bullets", [
                "Named security point of contact for the duration of the engagement",
                "Quarterly access reviews included in the support package",
                "Documented rollback plan for each site go-live",
            ]),
        ]),
        ("Support Model, Relevant Experience, and References", [
            "24/5 support with a 2-hour response SLA for high-severity issues, backed by a "
            "named Customer Success Manager and a 30-day hypercare period after each site "
            "go-live with daily check-ins. NexaWorks has implemented this platform at six "
            "multi-site manufacturing customers over the past five years, including two in the "
            "industrial equipment sector comparable in scale to Meridian.",
            "Three references available, including one customer willing to host a site visit "
            "or reference call during vendor evaluation.",
        ]),
    ],
    price_table_data=[
        ["Item", "Cost", "Notes"],
        ["Implementation (one-time)", "$142,000", "All 4 sites, phased, includes change mgmt"],
        ["Annual platform license", "$78,000/yr", "All 4 sites, unlimited users"],
        ["Standard support (24/5)", "$15,000/yr", "2-hour high-severity SLA"],
        ["Year 1 total", "$235,000", "Implementation + license + support"],
    ],
    price_note=(
        "Assumptions: pricing includes standard ERP connector configuration; custom historian "
        "adapters beyond the documented API are out of scope and would be quoted separately. "
        "Prices are in USD and valid for 60 days from proposal date."
    ),
)

# ---------------------------------------------------------------------------
# 4. Orbit Digital - strong experience/references; vague integration plan; medium pricing
# ---------------------------------------------------------------------------
build_pdf(
    filename="Orbit_Digital_Proposal.pdf",
    title="Orbit Digital - RFP Response",
    subtitle=RFP_CONTEXT,
    sections=[
        ("Executive Summary", [
            "Orbit Digital brings over a decade of experience delivering maintenance and "
            "asset management systems to industrial customers. We are confident our team's "
            "track record makes us a low-risk choice for Meridian's four-site rollout.",
        ]),
        ("Proposed Solution and Implementation Approach", [
            "Our platform provides work-order management, preventive maintenance scheduling, "
            "and reporting dashboards. Integration with Meridian's existing systems will be "
            "handled by our integration team using industry-standard approaches, tailored "
            "during the project based on what is discovered on site.",
            ("bullets", [
                "Work-order and preventive maintenance scheduling module",
                "Standard reporting dashboards",
                "Integration approach to be finalized during discovery phase",
            ]),
        ]),
        ("Timeline, Team Structure, and Milestones", [
            "Estimated implementation: approximately 4-5 months, depending on integration "
            "complexity discovered during the project.",
            ("bullets", [
                "Phase 1: Discovery and planning",
                "Phase 2: Build and configuration",
                "Phase 3: Testing and rollout",
            ]),
            "Team: Project Manager and implementation team to be assigned from our delivery "
            "pool based on availability at contract signature.",
        ]),
        ("Security, Compliance, and Risk Controls", [
            "Orbit Digital follows industry-standard security practices, including encryption "
            "and access controls. Our platform has successfully passed customer security "
            "reviews in the past.",
        ]),
        ("Support Model, Relevant Experience, and References", [
            "Orbit Digital has delivered maintenance management systems to over 40 industrial "
            "customers since 2014, including several multi-site manufacturers. Our support "
            "team is available during business hours with an on-call option for critical "
            "issues.",
            ("bullets", [
                "40+ industrial customers served since 2014",
                "Five references available on request, including two multi-site manufacturers",
                "Dedicated account manager assigned post-go-live",
            ]),
            "We would welcome the opportunity to connect Meridian with reference customers "
            "from our automotive and heavy equipment client base.",
        ]),
    ],
    price_table_data=[
        ["Item", "Cost", "Notes"],
        ["Implementation (one-time)", "$110,000", "Estimate; final scope set after discovery"],
        ["Annual platform license", "$68,000/yr", "All 4 sites"],
        ["Business-hours support", "$10,000/yr", "On-call add-on available at extra cost"],
        ["Year 1 total (estimated)", "$188,000", "Implementation + license + support"],
    ],
    price_note=(
        "Assumptions: implementation cost is a preliminary estimate; final pricing will be "
        "confirmed after the discovery phase determines integration complexity. Prices are in "
        "USD."
    ),
)

print("All four sample supplier PDFs generated.")
