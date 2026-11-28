from datetime import datetime
from sqlalchemy import (
    create_engine, Column, Integer, String, Float, Text, DateTime, ForeignKey
)
from sqlalchemy.orm import declarative_base, sessionmaker

Base = declarative_base()

class JobListing(Base):
    __tablename__ = "jobs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    external_id = Column(String(255), unique=True, nullable=False)
    title = Column(String(255), nullable=False)
    company = Column(String(255), nullable=False)
    location = Column(String(255), default="Nairobi, Kenya")
    source = Column(String(100))
    apply_method = Column(String(50))
    apply_target = Column(String(500))
    estimated_salary = Column(String(100), nullable=True)
    deadline = Column(DateTime, nullable=True)
    description = Column(Text, nullable=False)
    required_docs = Column(String(255), default="CV, Cover Letter, ID, Degree")
    match_score = Column(Float, default=0.0)
    match_reason = Column(Text, nullable=True)
    status = Column(String(50), default="discovered")
    discovered_at = Column(DateTime, default=datetime.utcnow)

class ApplicationPacket(Base):
    __tablename__ = "applications"

    id = Column(Integer, primary_key=True, autoincrement=True)
    job_id = Column(Integer, ForeignKey("jobs.id"), nullable=False)
    profile_id = Column(String(100), default="ruth_michelle")
    tailored_cv_path = Column(String(500))
    cover_letter_text = Column(Text)
    merged_pdf_path = Column(String(500))
    submitted_at = Column(DateTime, nullable=True)
    response_status = Column(String(100), default="Pending")
    notes = Column(Text, nullable=True)

engine = create_engine("sqlite:///jobpilot_ruth.db", echo=False)
SessionLocal = sessionmaker(bind=engine)

def init_db():
    Base.metadata.create_all(bind=engine)

if __name__ == "__main__":
    init_db()
    print("JobPilot database initialized for Ruth Michelle.")
