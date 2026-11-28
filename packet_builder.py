import os
import json
import argparse
import subprocess
from datetime import datetime
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from pypdf import PdfWriter, PdfReader
from database import SessionLocal, JobListing, ApplicationPacket

with open("ruth_profile.json", "r") as f:
    PROFILE = json.load(f)

OUTPUT_DIR = "output"
DOCS_DIR = "docs"
MAX_PACKET_BYTES = 2 * 1024 * 1024

os.makedirs(OUTPUT_DIR, exist_ok=True)


def default_cover_letter(job: JobListing) -> str:
    return (
        f"Date: {datetime.now().strftime('%B %d, %Y')}\n\n"
        f"Hiring Manager,\n"
        f"{job.company}\n\n"
        f"RE: APPLICATION FOR {job.title.upper()}\n\n"
        f"Dear Hiring Manager,\n\n"
        f"I am writing to express my strong interest in the {job.title} position at {job.company}. "
        f"As a Bachelor of Arts in Sociology graduate from The Catholic University of Eastern Africa (CUEA) "
        f"with experience in operations, data evaluation, and client support, I am eager to contribute to your team.\n\n"
        f"Sincerely,\n"
        f"{PROFILE['full_name']}"
    )


def create_cv_pdf(job: JobListing, filename: str):
    c = canvas.Canvas(filename, pagesize=letter)
    c.setFont("Helvetica-Bold", 16)
    c.drawString(50, 750, PROFILE["full_name"])
    c.setFont("Helvetica", 11)
    c.drawString(50, 732, f"Email: {PROFILE['email']} | Phone: {PROFILE.get('phone', '0700572977')} | Location: {PROFILE['location']}")
    c.line(50, 722, 550, 722)

    c.setFont("Helvetica-Bold", 13)
    c.drawString(50, 695, "Education")
    edu = PROFILE["education"][0]
    c.setFont("Helvetica", 11)
    c.drawString(50, 677, f"{edu['degree']} - {edu['status']}")

    c.setFont("Helvetica-Bold", 13)
    c.drawString(50, 642, "Experience")
    y = 622
    for exp in PROFILE["experience"]:
        c.setFont("Helvetica-Bold", 11)
        c.drawString(50, y, f"{exp['role']} at {exp['company']}")
        y -= 18
        c.setFont("Helvetica", 10)
        for h in exp["highlights"]:
            c.drawString(68, y, f"- {h}")
            y -= 14
        y -= 8

    c.setFont("Helvetica-Bold", 13)
    c.drawString(50, y, "Referees")
    y -= 18
    c.setFont("Helvetica", 10)
    for ref in PROFILE["referees"]:
        c.drawString(50, y, f"{ref['name']} | {ref['organization']} | Tel: {ref['phone']}")
        y -= 15
    c.save()


def create_cover_letter_pdf(cl_text: str, filename: str):
    c = canvas.Canvas(filename, pagesize=letter)
    text_obj = c.beginText(50, 750)
    text_obj.setFont("Helvetica", 11)
    text_obj.setLeading(16)
    for raw_line in cl_text.splitlines():
        words = raw_line.split(" ")
        line = ""
        for w in words:
            if len(line) + len(w) + 1 <= 85:
                line = f"{line} {w}".strip()
            else:
                text_obj.textLine(line)
                line = w
        text_obj.textLine(line)
    c.drawText(text_obj)
    c.save()


def enforce_size_limit(pdf_path: str, max_bytes: int = MAX_PACKET_BYTES) -> float:
    size_bytes = os.path.getsize(pdf_path)
    if size_bytes > max_bytes:
        tmp_path = f"{pdf_path}.compressed.pdf"
        subprocess.run(
            [
                "gs", "-sDEVICE=pdfwrite", "-dCompatibilityLevel=1.4",
                "-dPDFSETTINGS=/ebook", "-dNOPAUSE", "-dQUIET", "-dBATCH",
                f"-sOutputFile={tmp_path}", pdf_path,
            ],
            check=True,
        )
        os.replace(tmp_path, pdf_path)
        size_bytes = os.path.getsize(pdf_path)
    return round(size_bytes / (1024 * 1024), 2)


def build_packet(job_id: int, cl_text: str | None = None, include_kcse: bool = True):
    db = SessionLocal()
    job = db.query(JobListing).filter(JobListing.id == job_id).first()
    if not job:
        db.close()
        print(f"Job ID {job_id} not found.")
        return None

    final_cl_text = cl_text.strip() if cl_text and cl_text.strip() else default_cover_letter(job)
    cv_path = os.path.join(OUTPUT_DIR, f"cv_{job_id}.pdf")
    cl_path = os.path.join(OUTPUT_DIR, f"cl_{job_id}.pdf")
    create_cv_pdf(job, cv_path)
    create_cover_letter_pdf(final_cl_text, cl_path)

    safe_company = "".join(ch if ch.isalnum() or ch in ("_", "-") else "_" for ch in job.company)
    packet_path = os.path.join(OUTPUT_DIR, f"packet_{job_id}_{safe_company}.pdf")
    writer = PdfWriter()

    ordered_files = [
        cl_path,
        cv_path,
        os.path.join(DOCS_DIR, "degree_certificate.pdf"),
        os.path.join(DOCS_DIR, "academic_transcripts.pdf"),
    ]
    if include_kcse:
        ordered_files.append(os.path.join(DOCS_DIR, "kcse_certificate.pdf"))
    ordered_files.append(os.path.join(DOCS_DIR, "national_id.pdf"))

    for pdf_file in ordered_files:
        if os.path.exists(pdf_file):
            reader = PdfReader(pdf_file)
            for page in reader.pages:
                writer.add_page(page)

    with open(packet_path, "wb") as f:
        writer.write(f)

    final_mb = enforce_size_limit(packet_path)

    packet = db.query(ApplicationPacket).filter(ApplicationPacket.job_id == job.id).order_by(ApplicationPacket.id.desc()).first()
    if packet:
        packet.tailored_cv_path = cv_path
        packet.cover_letter_text = final_cl_text
        packet.merged_pdf_path = packet_path
    else:
        packet = ApplicationPacket(
            job_id=job.id,
            tailored_cv_path=cv_path,
            cover_letter_text=final_cl_text,
            merged_pdf_path=packet_path,
        )
        db.add(packet)

    job.status = "queued_approval"
    db.commit()
    db.close()
    print(f"Packet built: {packet_path} ({final_mb} MB)")
    return packet_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--job-id", type=int, required=True)
    args = parser.parse_args()
    build_packet(args.job_id)
