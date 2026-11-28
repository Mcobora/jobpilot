import sys
import json
import requests
import argparse
from datetime import datetime
from bs4 import BeautifulSoup
from sqlalchemy.orm import Session
from database import SessionLocal, JobListing

# Load Ruth's Profile
with open("ruth_profile.json", "r") as f:
    PROFILE = json.load(f)

TARGET_KEYWORDS = PROFILE.get("target_keywords", [])
EXCLUDED_KEYWORDS = PROFILE.get("excluded_keywords", [])

def calculate_match_score(title, description):
    score = 0
    reason_parts = []

    text = (title + " " + description).lower()

    # Penalize excluded keywords
    for word in EXCLUDED_KEYWORDS:
        if word.lower() in text:
            return 0, f"Contains excluded keyword: {word}"

    # Score based on target keywords
    matches = []
    for word in TARGET_KEYWORDS:
        if word.lower() in text:
            score += 10
            matches.append(word)

    if matches:
        reason_parts.append(f"Matched keywords: {', '.join(matches[:5])}")

    # Sociology degree relevance
    if "sociology" in text or "social work" in text:
        score += 20
        reason_parts.append("Directly relevant to Sociology degree")

    # Cap score at 100
    final_score = min(score, 100)
    return float(final_score), " | ".join(reason_parts)

def fetch_reliefweb_jobs():
    print("Fetching jobs from ReliefWeb...")
    url = "https://api.reliefweb.int/v1/jobs?appname=jobpilot"
    query = {
        "filter": {
            "field": "country.name",
            "value": "Kenya"
        },
        "sort": ["date:desc"],
        "limit": 10,
        "fields": {
            "include": ["title", "body", "url", "source", "how_to_apply", "date"]
        }
    }

    try:
        response = requests.post(url, json=query, timeout=15)
        if response.status_code == 410:
            print("ReliefWeb API v1 decommissioned.")
            return []
        response.raise_for_status()
        data = response.json()

        jobs = []
        for item in data.get("data", []):
            fields = item.get("fields", {})

            # Parse deadline from date.closing if available
            deadline = None
            if "date" in fields and "closing" in fields["date"]:
                try:
                    deadline = datetime.fromisoformat(fields["date"]["closing"].replace("Z", "+00:00"))
                except:
                    pass

            job = {
                "external_id": f"reliefweb-{item['id']}",
                "title": fields.get("title"),
                "company": fields.get("source", [{}])[0].get("name", "NGO/Agency"),
                "location": "Kenya",
                "source": "ReliefWeb",
                "apply_method": "url",
                "apply_target": fields.get("url"),
                "description": fields.get("body", ""),
                "deadline": deadline
            }
            jobs.append(job)
        return jobs
    except Exception as e:
        print(f"Error fetching ReliefWeb: {e}")
        return []

def fetch_myjobmag_jobs():
    print("Fetching jobs from MyJobMag Kenya RSS...")
    url = "https://www.myjobmag.co.ke/jobsxml.xml"
    try:
        response = requests.get(url, timeout=15)
        response.raise_for_status()
        response.encoding = 'utf-8'
        soup = BeautifulSoup(response.content, "lxml-xml")

        jobs = []
        for item in soup.find_all("item"):
            title = item.find("title").text if item.find("title") else ""
            link = item.find("link").text if item.find("link") else ""
            desc = item.find("description").text if item.find("description") else ""

            # Simple deduplication ID
            ext_id = f"myjobmag-{hash(link)}"

            jobs.append({
                "external_id": ext_id,
                "title": title,
                "company": "Company via MyJobMag",
                "location": "Kenya",
                "source": "MyJobMag",
                "apply_method": "url",
                "apply_target": link,
                "description": desc,
                "deadline": None # RSS usually doesn't have structured deadline
            })
        return jobs
    except Exception as e:
        print(f"Error fetching MyJobMag: {e}")
        return []

def seed_test_data(db: Session):
    print("Seeding test data...")
    test_jobs = [
        {
            "external_id": "test-1",
            "title": "NGO Program Assistant",
            "company": "Global Outreach Kenya",
            "location": "Nairobi, Kenya",
            "source": "Manual Seed",
            "apply_method": "email",
            "apply_target": "hr@globaloutreachkenya.org",
            "description": "Seeking a Program Assistant with a Sociology background to support community development initiatives in Nairobi. Must have 0-2 years experience.",
            "deadline": datetime(2026, 12, 15)
        },
        {
            "external_id": "test-2",
            "title": "Administrative Assistant",
            "company": "Nairobi Tech Hub",
            "location": "Westlands, Nairobi",
            "source": "Manual Seed",
            "apply_method": "url",
            "apply_target": "https://nairobitid.co.ke/careers/apply/42",
            "description": "General office administration, front office management, and data entry. Sociology degree is an added advantage.",
            "deadline": datetime(2026, 12, 10)
        },
        {
            "external_id": "test-3",
            "title": "Customer Service Representative",
            "company": "E-Commerce Solutions Ltd",
            "location": "Nairobi, Kenya",
            "source": "Manual Seed",
            "apply_method": "email",
            "apply_target": "jobs@ecomsolutions.co.ke",
            "description": "Handling customer inquiries via phone and email. Requires excellent communication skills and a customer-centric approach.",
            "deadline": datetime(2026, 12, 20)
        }
    ]

    for tj in test_jobs:
        existing = db.query(JobListing).filter(JobListing.external_id == tj["external_id"]).first()
        score, reason = calculate_match_score(tj["title"], tj["description"])

        if existing:
            # Update existing
            for key, value in tj.items():
                setattr(existing, key, value)
            existing.match_score = score
            existing.match_reason = reason
        else:
            # Create new
            listing = JobListing(**tj)
            listing.match_score = score
            listing.match_reason = reason
            db.add(listing)
    db.commit()

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed-test", action="store_true", help="Insert sample vacancies for testing")
    args = parser.parse_args()

    db = SessionLocal()

    if args.seed_test:
        seed_test_data(db)

    all_jobs = []

    # Try fetching live data
    rw_jobs = fetch_reliefweb_jobs()
    mjm_jobs = fetch_myjobmag_jobs()

    all_jobs.extend(rw_jobs)
    all_jobs.extend(mjm_jobs)

    if not all_jobs and not args.seed_test:
        print("No live jobs found and --seed-test not used. Consider using --seed-test.")
        return

    new_count = 0
    for job_data in all_jobs:
        # Check if exists
        existing = db.query(JobListing).filter(JobListing.external_id == job_data["external_id"]).first()
        if existing:
            continue

        score, reason = calculate_match_score(job_data["title"], job_data["description"])

        # We only save jobs with some relevance (score > 0)
        if score > 0:
            listing = JobListing(**job_data)
            listing.match_score = score
            listing.match_reason = reason
            db.add(listing)
            new_count += 1

    db.commit()
    print(f"Added {new_count} new job listings to the database.")

    # Print Summary Table
    print("\n--- Discovered Jobs (Sorted by Deadline & Score) ---")
    print(f"{'ID':<5} | {'Title':<30} | {'Score':<5} | {'Deadline':<12} | {'Source'}")
    print("-" * 80)

    # Query back for display
    display_jobs = db.query(JobListing).order_by(JobListing.deadline.asc(), JobListing.match_score.desc()).limit(20).all()
    for j in display_jobs:
        deadline_str = j.deadline.strftime("%Y-%m-%d") if j.deadline else "N/A"
        print(f"{j.id:<5} | {j.title[:30]:<30} | {j.match_score:<5.1f} | {deadline_str:<12} | {j.source}")

if __name__ == "__main__":
    main()
