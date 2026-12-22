import datetime
import pathlib
import requests

DEST = pathlib.Path("backend/kb/sources")
DEST.mkdir(parents=True, exist_ok=True)

FILES = {
    "i4c_handbook_dos_donts.pdf": "https://canarabank.com/UploadedFiles/Pdf/Dos-and-Dont-Book-English.pdf",
    "sancharsaathi_upi_fraud_alert.pdf": "https://www.sancharsaathi.gov.in/SancharSaathiDocuments/KeepYourselfAwareDocuments/UPIFraudAlert.pdf",
    "sancharsaathi_investment_scam.pdf": "https://sancharsaathi.gov.in/SancharSaathiDocuments/KeepYourselfAwareDocuments/InvestmentScam.pdf",
    "unionbank_senior_citizen_guide_v5.pdf": "https://www.unionbankofindia.bank.in/pdf/cyber-security-customer-awareness-guide-vol-v.pdf",
    "ncert_ciet_cyber_awareness_2024.pdf": "https://ciet.ncert.gov.in/storage/app/public/files/17/webinar01/August2024/09082024.pdf",
}

headers = {"User-Agent": "Mozilla/5.0 (research download)"}
lines = ["# Source documents", "", "| file | url | downloaded |", "|---|---|---|"]
failed = []
today = datetime.date.today().isoformat()

for name, url in FILES.items():
    try:
        r = requests.get(url, headers=headers, timeout=60)
        r.raise_for_status()
        if not r.content.startswith(b"%PDF"):
            raise ValueError("response is not a PDF")
        (DEST / name).write_bytes(r.content)
        lines.append(f"| {name} | {url} | {today} |")
        print("OK  ", name, len(r.content) // 1024, "KB")
    except Exception as exc:
        failed.append(name)
        print("FAIL", name, "-", type(exc).__name__)

(DEST / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
if failed:
    print("\nDownload these manually in your browser and save them with the same names:", failed)