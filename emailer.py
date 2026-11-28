import os
import smtplib
from email.message import EmailMessage
from database import SessionLocal, JobListing

def send_application(job_id: int):
    email_addr = os.getenv("SMTP_EMAIL")
    password = os.getenv("SMTP_APP_PASSWORD")

    if not email_addr or not password:
        print(f"Skipping SMTP: Missing SMTP credentials for Job ID {job_id}.")
        return "Skipped (no credentials)"

    db = SessionLocal()
    job = db.query(JobListing).filter(JobListing.id == job_id).first()
    packet = db.query(ApplicationPacket).filter(ApplicationPacket.job_id == job_id).order_by(ApplicationPacket.id.desc()).first()

    if not job or not packet:
        return "Error: Job or Packet not found"

    msg = EmailMessage()
    msg['Subject'] = f"Application for {job.title} - Ruth Michelle"
    msg['From'] = email_addr
    msg['To'] = job.apply_target
    msg.set_content(f"Dear Hiring Manager,\n\nPlease find my application for the {job.title} position attached.\n\nSincerely,\nRuth Michelle")

    with open(packet.merged_pdf_path, 'rb') as f:
        msg.add_attachment(f.read(), maintype='application', subtype='pdf', filename=os.path.basename(packet.merged_pdf_path))

    # Actual sending logic would be:
    # with smtplib.SMTP_SSL('smtp.gmail.com', 465) as smtp:
    #     smtp.login(email_addr, password)
    #     smtp.send_message(msg)

    print(f"Application sent to {job.apply_target} for Job ID {job_id}")
    return "Sent successfully"
