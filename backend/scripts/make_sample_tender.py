"""Generate the fictional sample tender PDF (5 pages, one topic area per page).

Usage: python scripts/make_sample_tender.py sample/sample_tender.pdf
All names, numbers and references are fictional.
"""
import sys

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer

PAGES = [
    [
        ("h", "SAMPLE MUNICIPAL CORPORATION (FICTIONAL)"),
        ("h", "Notice Inviting Tender No. SMC/IT/2026-27/014"),
        ("p", "Tender for Supply, Installation and Three-Year Warranty of 50 Desktop Computers."),
        ("p", "Estimated contract value: Rs 38,50,000 (Rupees Thirty Eight Lakh Fifty Thousand only)."),
        ("p", "Last date and time for online bid submission: 15 December 2026, 3:00 PM."),
        ("p", "Technical bids will be opened on 16 December 2026, 11:00 AM."),
        ("p", "This is a fictional document created for a hackathon demo. It has no legal effect."),
    ],
    [
        ("h", "Section 2: Eligibility Criteria"),
        ("p", "2.1 The bidder must be a registered firm with valid GST registration and PAN."),
        ("p", "2.2 The bidder must hold a valid Udyam registration certificate."),
        ("p", "2.3 The bidder must have a minimum average annual turnover of Rs 50,00,000 "
              "(Rupees Fifty Lakh) during the last three financial years."),
        ("p", "2.4 The bidder must have at least 3 years of experience in supply of IT hardware."),
        ("p", "2.5 The bidder must have completed at least one similar order of value not less than "
              "Rs 20,00,000 in the last five years."),
    ],
    [
        ("h", "Section 3: Earnest Money Deposit and Bid Security"),
        ("p", "3.1 Bidders shall submit an Earnest Money Deposit (EMD) of Rs 77,000, being 2 percent "
              "of the estimated contract value."),
        ("p", "3.2 The EMD shall be submitted by online transfer or demand draft before the bid "
              "submission deadline."),
        ("p", "3.3 Bids without a valid EMD shall be rejected without further notice."),
        ("p", "3.4 MSEs with valid Udyam registration may claim exemption from EMD, subject to "
              "submission of the registration certificate."),
    ],
    [
        ("h", "Section 4: Documents to be Submitted"),
        ("p", "The following documents must be uploaded with the technical bid:"),
        ("p", "(a) GST registration certificate; (b) PAN card; (c) Udyam registration certificate; "
              "(d) CA-certified turnover certificate for the last three financial years; "
              "(e) Experience certificates for similar orders; "
              "(f) Manufacturer authorisation certificate (OEM authorisation) for the quoted brand; "
              "(g) Signed declaration of no blacklisting."),
    ],
    [
        ("h", "Section 5: Commercial Terms"),
        ("p", "5.1 Delivery and installation shall be completed within 30 days of the purchase order."),
        ("p", "5.2 Liquidated damages of 0.5 percent of the order value per week of delay shall apply, "
              "up to a maximum of 10 percent."),
        ("p", "5.3 Payment shall be made within 30 days of acceptance of the goods, subject to "
              "satisfactory installation."),
        ("p", "5.4 A performance security of 5 percent of the order value is required within "
              "14 days of the purchase order."),
        ("p", "5.5 The corporation may cancel the tender at any stage without assigning any reason."),
    ],
]


def build(path: str) -> None:
    styles = getSampleStyleSheet()
    doc = SimpleDocTemplate(path, pagesize=A4, title="Sample Tender (fictional)")
    story = []
    for i, page in enumerate(PAGES):
        for kind, text in page:
            story.append(Paragraph(text, styles["Heading2" if kind == "h" else "BodyText"]))
            story.append(Spacer(1, 10))
        if i < len(PAGES) - 1:
            story.append(PageBreak())
    doc.build(story)


if __name__ == "__main__":
    build(sys.argv[1] if len(sys.argv) > 1 else "sample/sample_tender.pdf")
