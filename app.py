from dotenv import load_dotenv
load_dotenv()

import os
from fastapi import FastAPI, Request, Form, Query
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, desc, asc
from datetime import datetime, date
from typing import Optional
from database import Base, engine, SessionLocal, JobListing, ApplicationPacket
import scraper
import packet_builder
import emailer

Base.metadata.create_all(bind=engine)

app = FastAPI()
app.mount("/output", StaticFiles(directory="output"), name="output")

# HTML Template
BASE_HTML = """
<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <title>JobPilot // Ruth Michelle</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <script src="https://unpkg.com/htmx.org@1.9.10"></script>
    <style>
        .terminal {{ font-family: 'JetBrains Mono', 'Fira Code', monospace; }}
        .card {{ @apply bg-gray-900 border border-gray-700 p-4; }}
        .btn {{ @apply px-3 py-1 text-sm border rounded hover:bg-gray-700; }}
        .btn-primary {{ @apply bg-white text-black; }}
        .btn-danger {{ @apply border-red-500 text-red-400 hover:bg-red-900/20; }}
        .btn-success {{ @apply border-green-500 text-green-400 hover:bg-green-900/20; }}
        .btn-info {{ @apply border-blue-500 text-blue-400 hover:bg-blue-900/20; }}
        table {{ width: 100%; border-collapse: collapse; }}
        th, td {{ @apply p-2 text-left border-b border-gray-800; }}
        th {{ @apply bg-gray-900 text-gray-300 font-normal; }}
        tr:hover {{ @apply bg-gray-800/50; }}
        .modal {{ @apply fixed inset-0 bg-black/80 flex items-center justify-center z-50; }}
        .modal-content {{ @apply bg-gray-900 border border-gray-700 p-6 w-full max-w-2xl max-h-[80vh] overflow-y-auto; }}
    </style>
</head>
<body class="bg-black text-white terminal p-4 md:p-8">
    {content}
    <script>
        // HTMX config for modals
        document.body.addEventListener('htmx:afterSwap', (e) => {{
            if (e.detail.target.id === 'modal-container') {{
                e.detail.target.querySelector('textarea')?.focus();
            }}
        }});
    </script>
</body>
</html>
"""

def render_header():
    return f"""
    <header class="mb-8 border-b border-gray-800 pb-4">
        <div class="flex justify-between items-start">
            <div>
                <h1 class="text-2xl font-bold tracking-wide">JobPilot</h1>
                <p class="text-gray-400">Ruth Michelle // michellemcobora00@gmail.com</p>
                <p class="text-gray-500 text-sm">Nairobi, Kenya // BA Sociology (CUEA)</p>
            </div>
            <div class="flex gap-2">
                <button hx-post="/scrape" hx-target="#job-table-body" hx-swap="innerHTML"
                        class="btn btn-primary">Run Scraper Now</button>
                <button hx-get="/metrics" hx-target="#metrics-bar" hx-swap="innerHTML"
                        class="btn btn-info">Refresh Metrics</button>
            </div>
        </div>
    </header>
"""

def render_metrics(db):
    applied_today = db.query(ApplicationPacket).filter(
        ApplicationPacket.submitted_at.isnot(None),
        func.date(ApplicationPacket.submitted_at) == date.today()
    ).count()
    discovered = db.query(JobListing).filter(JobListing.status == "discovered").count()
    queued = db.query(JobListing).filter(JobListing.status == "queued_approval").count()
    applied_total = db.query(JobListing).filter(JobListing.status == "applied").count()

    return f"""
    <div id="metrics-bar" class="grid grid-cols-4 gap-4 mb-8">
        <div class="card"><div class="text-gray-400 text-sm">Daily Target</div><div class="text-2xl font-bold">{applied_today} / 10</div></div>
        <div class="card"><div class="text-gray-400 text-sm">Discovered</div><div class="text-2xl font-bold">{discovered}</div></div>
        <div class="card"><div class="text-gray-400 text-sm">Queued Approval</div><div class="text-2xl font-bold">{queued}</div></div>
        <div class="card"><div class="text-gray-400 text-sm">Applied / Int.</div><div class="text-2xl font-bold">{applied_total}</div></div>
    </div>
    """

def render_filters():
    return """
    <div class="flex flex-wrap gap-4 mb-6">
        <form hx-get="/jobs" hx-target="#job-table-body" hx-swap="innerHTML" class="flex flex-wrap gap-4">
            <div>
                <label class="text-gray-400 text-sm block mb-1">Status</label>
                <select name="status" class="bg-gray-900 border border-gray-700 rounded px-2 py-1">
                    <option value="all">All</option>
                    <option value="discovered">Discovered</option>
                    <option value="queued_approval">Queued Approval</option>
                    <option value="applied">Applied</option>
                    <option value="skipped">Skipped</option>
                </select>
            </div>
            <div>
                <label class="text-gray-400 text-sm block mb-1">Sort</label>
                <select name="sort" class="bg-gray-900 border border-gray-700 rounded px-2 py-1">
                    <option value="deadline">Nearest Deadline</option>
                    <option value="score">Highest Match Score</option>
                </select>
            </div>
            <div class="flex items-end">
                <button type="submit" class="btn btn-primary">Filter</button>
            </div>
        </form>
    </div>
    """

def render_job_row(job):
    deadline_str = job.deadline.strftime("%Y-%m-%d") if job.deadline else "N/A"
    salary = job.estimated_salary or "—"
    apply_link = ""
    if job.apply_method == "email":
        apply_link = f'<a href="mailto:{job.apply_target}" class="text-blue-400 underline text-sm">📧 {job.apply_target}</a>'
    else:
        apply_link = f'<a href="{job.apply_target}" target="_blank" class="text-blue-400 underline text-sm">🔗 Portal</a>'

    status_class = {
        "discovered": "text-gray-400",
        "queued_approval": "text-yellow-400",
        "applied": "text-green-400",
        "skipped": "text-red-400"
    }.get(job.status, "text-gray-400")

    return f"""
    <tr>
        <td>
            <div class="font-medium">{job.title}</div>
            <div class="text-sm text-gray-400">{job.company}</div>
        </td>
        <td class="text-sm">{job.location}</td>
        <td class="text-sm">{deadline_str}</td>
        <td class="text-sm">{salary}</td>
        <td class="font-mono text-lg font-bold { 'text-green-400' if job.match_score >= 60 else 'text-yellow-400' if job.match_score >= 30 else 'text-red-400' }">{job.match_score:.0f}</td>
        <td class="text-sm">{apply_link}</td>
        <td class="flex gap-1">
            <button hx-post="/jobs/{job.id}/build" hx-target="#job-table-body" hx-swap="innerHTML"
                    class="btn btn-info text-xs" {'disabled' if job.status != 'discovered' else ''}>Generate</button>
            <button hx-get="/jobs/{job.id}/preview" hx-target="#modal-container" hx-swap="innerHTML"
                    class="btn btn-success text-xs">Preview</button>
            <button hx-post="/jobs/{job.id}/approve" hx-target="#job-table-body" hx-swap="innerHTML"
                    class="btn btn-danger text-xs" {'disabled' if job.status != 'queued_approval' else ''}>Approve</button>
            <button hx-post="/jobs/{job.id}/skip" hx-target="#job-table-body" hx-swap="innerHTML"
                    class="btn text-gray-400 hover:bg-gray-700 text-xs">Skip</button>
        </td>
    </tr>
    """

@app.get("/", response_class=HTMLResponse)
async def index(request: Request, status: str = "all", sort: str = "deadline"):
    db = SessionLocal()

    query = db.query(JobListing)
    if status != "all":
        query = query.filter(JobListing.status == status)

    if sort == "score":
        query = query.order_by(desc(JobListing.match_score))
    else:
        query = query.order_by(JobListing.deadline.asc().nullslast())

    jobs = query.limit(50).all()

    content = render_header()
    content += render_metrics(db)
    content += render_filters()
    content += """
    <div id="job-table-container">
        <table>
            <thead>
                <tr>
                    <th class="w-1/3">Title / Company</th>
                    <th>Location</th>
                    <th>Deadline</th>
                    <th>Salary</th>
                    <th class="w-16">Match</th>
                    <th class="w-48">Apply Via</th>
                    <th class="w-64">Actions</th>
                </tr>
            </thead>
            <tbody id="job-table-body">
    """
    for job in jobs:
        content += render_job_row(job)
    content += """
            </tbody>
        </table>
    </div>
    <div id="modal-container"></div>
    """

    db.close()
    return BASE_HTML.format(content=content)

@app.get("/metrics", response_class=HTMLResponse)
async def metrics():
    db = SessionLocal()
    content = render_metrics(db)
    db.close()
    return content

@app.get("/jobs", response_class=HTMLResponse)
async def jobs_list(status: str = "all", sort: str = "deadline"):
    db = SessionLocal()
    query = db.query(JobListing)
    if status != "all":
        query = query.filter(JobListing.status == status)
    if sort == "score":
        query = query.order_by(desc(JobListing.match_score))
    else:
        query = query.order_by(JobListing.deadline.asc().nullslast())
    jobs = query.limit(50).all()

    content = ""
    for job in jobs:
        content += render_job_row(job)
    db.close()
    return content

@app.post("/scrape", response_class=HTMLResponse)
async def run_scraper():
    import subprocess
    result = subprocess.run([".venv/bin/python", "scraper.py", "--seed-test"],
                          capture_output=True, text=True, cwd="/home/john/projects/jobpilot")
    # Return updated job list
    db = SessionLocal()
    jobs = db.query(JobListing).order_by(JobListing.deadline.asc().nullslast()).limit(50).all()
    content = ""
    for job in jobs:
        content += render_job_row(job)
    db.close()
    return content

@app.post("/jobs/{job_id}/build", response_class=HTMLResponse)
async def build_packet(job_id: int):
    packet_builder.build_packet(job_id)
    return await jobs_list()

@app.get("/jobs/{job_id}/preview", response_class=HTMLResponse)
async def preview_job(job_id: int):
    db = SessionLocal()
    job = db.query(JobListing).filter(JobListing.id == job_id).first()
    packet = db.query(ApplicationPacket).filter(ApplicationPacket.job_id == job_id).order_by(ApplicationPacket.id.desc()).first()
    db.close()

    if not job:
        return "Job not found"

    cl_text = packet.cover_letter_text if packet else "Cover letter not generated yet."
    pdf_link = f"/output/{os.path.basename(packet.merged_pdf_path)}" if packet and packet.merged_pdf_path else "#"

    return f"""
    <div class="modal" onclick="if(event.target===this) document.getElementById('modal-container').innerHTML=''">
        <div class="modal-content">
            <div class="flex justify-between items-start mb-4">
                <h2 class="text-xl font-bold">Preview: {job.title} at {job.company}</h2>
                <button onclick="document.getElementById('modal-container').innerHTML=''" class="text-gray-400 hover:text-white text-2xl">&times;</button>
            </div>
            <div class="space-y-4">
                <div>
                    <label class="block text-gray-400 text-sm mb-1">Cover Letter (editable)</label>
                    <textarea id="cl-text" class="w-full h-64 bg-gray-800 border border-gray-700 rounded p-2 text-white font-mono text-sm">{cl_text}</textarea>
                </div>
                <div class="flex gap-2">
                    <a href="{pdf_link}" target="_blank" class="btn btn-info">View Merged PDF</a>
                    <button hx-post="/jobs/{job_id}/update-letter" hx-include="#cl-text" hx-target="#modal-container" hx-swap="innerHTML"
                            class="btn btn-primary">Save & Rebuild PDF</button>
                </div>
            </div>
        </div>
    </div>
    """

@app.post("/jobs/{job_id}/update-letter", response_class=HTMLResponse)
async def update_letter(job_id: int, cl_text: str = Form(...)):
    packet_builder.build_packet(job_id, cl_text=cl_text)
    return await preview_job(job_id)

@app.post("/jobs/{job_id}/approve", response_class=HTMLResponse)
async def approve_job(job_id: int):
    result = emailer.send_application(job_id)
    db = SessionLocal()
    job = db.query(JobListing).filter(JobListing.id == job_id).first()
    if job:
        job.status = "applied"
        job.submitted_at = datetime.utcnow()
        db.commit()
    db.close()
    return await jobs_list()

@app.post("/jobs/{job_id}/skip", response_class=HTMLResponse)
async def skip_job(job_id: int):
    db = SessionLocal()
    job = db.query(JobListing).filter(JobListing.id == job_id).first()
    if job:
        job.status = "skipped"
        db.commit()
    db.close()
    return await jobs_list()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=False)