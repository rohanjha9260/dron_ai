"""
Profile Service

Handles:
    - Fetching complete student profile (user + academics + links + skills)
    - Updating profile fields across multiple tables
    - Academic history management
"""

import json
from typing import Optional, Dict, Any
from app.extensions import db
from app.models import User, AcademicHistory, PlatformLink, SkillVector


def get_student_profile(student_id: int) -> Optional[Dict[str, Any]]:
    """
    Fetch the complete aggregated profile for a student.

    Combines data from Users_Master, Academic_History,
    Platform_Links, and Skill_Vectors into a single consolidated response.

    Args:
        student_id: The student's primary key

    Returns:
        Dict containing user info, academic records, platform links, and skills,
        or None if student does not exist.
    """
    user = db.session.get(User, student_id)
    if not user:
        return None

    # Academic progression sorted chronologically by semester
    academics = (
        AcademicHistory.query.filter_by(student_id=student_id)
        .order_by(AcademicHistory.semester.asc())
        .all()
    )

    # Ensure platform link record exists
    platform_link = PlatformLink.query.filter_by(student_id=student_id).first()
    if not platform_link:
        platform_link = PlatformLink(student_id=student_id)
        db.session.add(platform_link)
        db.session.commit()

    # Ensure skill vector record exists
    skill_vector = SkillVector.query.filter_by(student_id=student_id).first()
    if not skill_vector:
        skill_vector = SkillVector(student_id=student_id)
        db.session.add(skill_vector)
        db.session.commit()

    links_dict = platform_link.to_dict() if platform_link else {}

    return {
        "user": user.to_dict(),
        "academics": [rec.to_dict() for rec in academics],
        "platform_links": links_dict,
        "links": links_dict,
        "skills": skill_vector.to_dict() if skill_vector else {},
    }


def update_student_profile(student_id: int, data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Update student profile across multiple tables with validation.

    Args:
        student_id: The student's primary key
        data: Dict with optional keys: full_name, cohort_year, academic_branch,
              academics (list), platform_links (dict), links (dict), skills (dict)

    Returns:
        Aggregated updated student profile dict.

    Raises:
        ValueError: If validation fails or student is not found.
    """
    user = db.session.get(User, student_id)
    if not user:
        raise ValueError("Profile not found")

    # 1. Update basic User profile attributes
    if "full_name" in data:
        full_name = data["full_name"]
        if not isinstance(full_name, str) or not full_name.strip():
            raise ValueError("full_name must be a non-empty string")
        user.full_name = full_name.strip()

    if "cohort_year" in data:
        cohort_year = data["cohort_year"]
        if cohort_year is not None:
            if not isinstance(cohort_year, int) or cohort_year < 1900 or cohort_year > 2100:
                raise ValueError("cohort_year must be a valid year between 1900 and 2100")
        user.cohort_year = cohort_year

    if "academic_branch" in data:
        branch = data["academic_branch"]
        user.academic_branch = branch.strip() if isinstance(branch, str) else None

    # 2. Upsert semester-wise academic records
    if "academics" in data:
        records = data["academics"]
        if not isinstance(records, list):
            raise ValueError("academics must be a list of semester records")

        for rec in records:
            if not isinstance(rec, dict):
                raise ValueError("Each academic record must be an object")

            # Support both 'semester' and 'semester_index'
            sem = rec.get("semester")
            if sem is None:
                sem = rec.get("semester_index")

            if sem is None or not isinstance(sem, int) or sem < 1 or sem > 12:
                raise ValueError("semester must be an integer between 1 and 12")

            # Validate CGPA
            cgpa = None
            if "cgpa" in rec and rec["cgpa"] is not None:
                try:
                    cgpa = float(rec["cgpa"])
                except (ValueError, TypeError):
                    raise ValueError(f"Invalid cgpa for semester {sem}")
                if cgpa < 0.0 or cgpa > 10.0:
                    raise ValueError("cgpa must be between 0.0 and 10.0")

            # Validate Attendance %
            attendance = None
            if "attendance_pct" in rec and rec["attendance_pct"] is not None:
                try:
                    attendance = float(rec["attendance_pct"])
                except (ValueError, TypeError):
                    raise ValueError(f"Invalid attendance_pct for semester {sem}")
                if attendance < 0.0 or attendance > 100.0:
                    raise ValueError("attendance_pct must be between 0.0 and 100.0")

            # Validate Backlogs
            backlogs = None
            if "active_backlogs" in rec and rec["active_backlogs"] is not None:
                try:
                    backlogs = int(rec["active_backlogs"])
                except (ValueError, TypeError):
                    raise ValueError(f"Invalid active_backlogs for semester {sem}")
                if backlogs < 0:
                    raise ValueError("active_backlogs cannot be negative")

            # Optional extended academic fields (SGPA, marks %, 10th/12th, subjects, credits, remarks)
            sgpa = None
            if "sgpa" in rec and rec["sgpa"] is not None:
                try:
                    sgpa = float(rec["sgpa"])
                except (ValueError, TypeError):
                    raise ValueError(f"Invalid sgpa for semester {sem}")
                if sgpa < 0.0 or sgpa > 10.0:
                    raise ValueError("sgpa must be between 0.0 and 10.0")

            marks_pct = None
            if "marks_pct" in rec and rec["marks_pct"] is not None:
                try:
                    marks_pct = float(rec["marks_pct"])
                except (ValueError, TypeError):
                    raise ValueError(f"Invalid marks_pct for semester {sem}")
                if marks_pct < 0.0 or marks_pct > 100.0:
                    raise ValueError("marks_pct must be between 0.0 and 100.0")

            tenth_pct = None
            if "tenth_pct" in rec and rec["tenth_pct"] is not None:
                try:
                    tenth_pct = float(rec["tenth_pct"])
                except (ValueError, TypeError):
                    raise ValueError("Invalid tenth_pct")
                if tenth_pct < 0.0 or tenth_pct > 100.0:
                    raise ValueError("tenth_pct must be between 0.0 and 100.0")

            twelfth_pct = None
            if "twelfth_pct" in rec and rec["twelfth_pct"] is not None:
                try:
                    twelfth_pct = float(rec["twelfth_pct"])
                except (ValueError, TypeError):
                    raise ValueError("Invalid twelfth_pct")
                if twelfth_pct < 0.0 or twelfth_pct > 100.0:
                    raise ValueError("twelfth_pct must be between 0.0 and 100.0")

            credits_completed = None
            if "credits_completed" in rec and rec["credits_completed"] is not None:
                try:
                    credits_completed = int(rec["credits_completed"])
                except (ValueError, TypeError):
                    raise ValueError("Invalid credits_completed")
                if credits_completed < 0:
                    raise ValueError("credits_completed cannot be negative")

            subjects_json = None
            if "subjects" in rec and rec["subjects"] is not None:
                if not isinstance(rec["subjects"], list):
                    raise ValueError("subjects must be a list")
                subjects_json = json.dumps(rec["subjects"])

            remarks = None
            if "remarks" in rec and rec["remarks"] is not None:
                remarks = str(rec["remarks"]).strip()[:500]

            # Upsert into database
            existing = AcademicHistory.query.filter_by(
                student_id=student_id, semester=sem
            ).first()

            if existing:
                if cgpa is not None:
                    existing.cgpa = cgpa
                if attendance is not None:
                    existing.attendance_pct = attendance
                if backlogs is not None:
                    existing.active_backlogs = backlogs
                if sgpa is not None:
                    existing.sgpa = sgpa
                if marks_pct is not None:
                    existing.marks_pct = marks_pct
                if tenth_pct is not None:
                    existing.tenth_pct = tenth_pct
                if twelfth_pct is not None:
                    existing.twelfth_pct = twelfth_pct
                if credits_completed is not None:
                    existing.credits_completed = credits_completed
                if subjects_json is not None:
                    existing.subjects_json = subjects_json
                if remarks is not None:
                    existing.remarks = remarks
            else:
                if cgpa is None:
                    raise ValueError(f"cgpa is required for new academic record of semester {sem}")
                new_record = AcademicHistory(
                    student_id=student_id,
                    semester=sem,
                    cgpa=cgpa,
                    sgpa=sgpa,
                    marks_pct=marks_pct,
                    subjects_json=subjects_json,
                    tenth_pct=tenth_pct,
                    twelfth_pct=twelfth_pct,
                    credits_completed=credits_completed,
                    remarks=remarks,
                    attendance_pct=attendance if attendance is not None else 0.0,
                    active_backlogs=backlogs if backlogs is not None else 0,
                )
                db.session.add(new_record)

    # 3. Upsert Platform Links
    link_data = data.get("platform_links")
    if link_data is None:
        link_data = data.get("links")

    if link_data is not None:
        if not isinstance(link_data, dict):
            raise ValueError("platform_links must be an object")

        pl = PlatformLink.query.filter_by(student_id=student_id).first()
        if not pl:
            pl = PlatformLink(student_id=student_id)
            db.session.add(pl)

        if "github_username" in link_data:
            pl.github_username = (
                link_data["github_username"].strip()
                if isinstance(link_data["github_username"], str)
                else None
            )
        elif "github_handle" in link_data:
            pl.github_username = (
                link_data["github_handle"].strip()
                if isinstance(link_data["github_handle"], str)
                else None
            )

        if "leetcode_username" in link_data:
            pl.leetcode_username = (
                link_data["leetcode_username"].strip()
                if isinstance(link_data["leetcode_username"], str)
                else None
            )

        if "linkedin_url" in link_data:
            pl.linkedin_url = (
                link_data["linkedin_url"].strip()
                if isinstance(link_data["linkedin_url"], str)
                else None
            )

    # 4. Upsert Skill Vector
    skill_data = data.get("skills")
    if skill_data is not None:
        if not isinstance(skill_data, dict):
            raise ValueError("skills must be an object")

        sv = SkillVector.query.filter_by(student_id=student_id).first()
        if not sv:
            sv = SkillVector(student_id=student_id)
            db.session.add(sv)

        score_fields = [
            "dsa_score",
            "python_prof",
            "cpp_prof",
            "aiml_knowledge",
            "communication_score",
        ]
        for field in score_fields:
            if field in skill_data and skill_data[field] is not None:
                try:
                    val = float(skill_data[field])
                except (ValueError, TypeError):
                    raise ValueError(f"Invalid value for {field}")
                if val < 0.0 or val > 100.0:
                    raise ValueError(f"{field} must be between 0.0 and 100.0")
                setattr(sv, field, val)

        count_fields = [
            "total_commits",
            "github_repos",
            "problems_solved",
            "leetcode_easy",
            "leetcode_medium",
            "leetcode_hard",
            "project_count",
            "internship_exp",
            "certifications_count",
        ]
        for field in count_fields:
            if field in skill_data and skill_data[field] is not None:
                try:
                    val = int(skill_data[field])
                except (ValueError, TypeError):
                    raise ValueError(f"Invalid value for {field}")
                if val < 0:
                    raise ValueError(f"{field} cannot be negative")
                setattr(sv, field, val)

        if "contest_rating" in skill_data and skill_data["contest_rating"] is not None:
            try:
                val = float(skill_data["contest_rating"])
            except (ValueError, TypeError):
                raise ValueError("Invalid value for contest_rating")
            if val < 0.0:
                raise ValueError("contest_rating cannot be negative")
            sv.contest_rating = val

        if "technical_skills" in skill_data and skill_data["technical_skills"] is not None:
            if not isinstance(skill_data["technical_skills"], list):
                raise ValueError("technical_skills must be a list")
            cleaned_skills = [str(s).strip() for s in skill_data["technical_skills"] if str(s).strip()]
            sv.technical_skills_json = json.dumps(cleaned_skills)

        if "certifications" in skill_data and skill_data["certifications"] is not None:
            if not isinstance(skill_data["certifications"], list):
                raise ValueError("certifications must be a list")
            sv.certifications_json = json.dumps(skill_data["certifications"])
            if "certifications_count" not in skill_data:
                sv.certifications_count = len(skill_data["certifications"])

    db.session.commit()
    return get_student_profile(student_id)


# Backwards compatibility aliases
get_full_profile = get_student_profile
update_profile = update_student_profile


VALID_ASSESSMENT_STATUSES = {"Not Started", "In Progress", "Completed", "Skipped"}


def calculate_profile_completion(student_id: int) -> dict:
    """
    Compute section-wise and overall profile completion percentage.
    Never penalizes students for skipping optional assessments.
    Distinct from ML prediction confidence.
    """
    base = get_student_profile(student_id)
    if not base:
        raise ValueError("Profile not found")

    from datetime import datetime, timezone
    from app.models.student_intelligence import StudentIntelligenceProfile
    intel = StudentIntelligenceProfile.query.filter_by(student_id=student_id).first()
    intel_dict = intel.to_dict() if intel else {}

    user = base.get("user") or {}
    academics = base.get("academics") or []
    skills = base.get("skills") or {}
    links = base.get("links") or {}

    sections = {
        "academics": bool(user.get("full_name") and academics),
        "technical_stack": bool(intel_dict.get("tech_stack") or skills.get("technical_skills")),
        "soft_skills": bool(intel_dict.get("soft_skills")),
        "projects_experience": bool(intel_dict.get("projects") or skills.get("project_count", 0) > 0),
        "telemetry": bool(links.get("github_username") or links.get("leetcode_username")),
        "learning_habits": bool(intel_dict.get("learning_habits")),
        "career_preferences": bool((intel_dict.get("career_preferences") or {}).get("domains")),
    }
    weights = {
        "academics": 25,
        "technical_stack": 20,
        "soft_skills": 10,
        "projects_experience": 15,
        "telemetry": 15,
        "learning_habits": 5,
        "career_preferences": 10,
    }
    total = sum(weights[k] for k, done in sections.items() if done)
    return {"completion_pct": total, "sections": sections}


def get_intelligence_profile(student_id: int) -> dict:
    """Return full base profile merged with extended StudentIntelligenceProfile."""
    base = get_student_profile(student_id)
    if not base:
        raise ValueError("Profile not found")

    from datetime import datetime, timezone
    from app.models.student_intelligence import StudentIntelligenceProfile
    intel = StudentIntelligenceProfile.query.filter_by(student_id=student_id).first()
    completion = calculate_profile_completion(student_id)
    return {
        **base,
        "intelligence": intel.to_dict() if intel else None,
        "completion": completion,
    }


def upsert_intelligence_profile(student_id: int, data: dict) -> dict:
    """Validate and persist multi-section StudentIntelligenceProfile data."""
    user = db.session.get(User, student_id)
    if not user:
        raise ValueError("Profile not found")

    from datetime import datetime, timezone
    from app.models.student_intelligence import StudentIntelligenceProfile
    intel = StudentIntelligenceProfile.query.filter_by(student_id=student_id).first()
    if not intel:
        intel = StudentIntelligenceProfile(student_id=student_id)
        db.session.add(intel)

    if "diploma_pct" in data:
        if data["diploma_pct"] is None or data["diploma_pct"] == "":
            intel.diploma_pct = None
        else:
            val = float(data["diploma_pct"])
            if val < 0.0 or val > 100.0:
                raise ValueError("diploma_pct must be between 0.0 and 100.0")
            intel.diploma_pct = val

    if "historical_backlogs" in data and data["historical_backlogs"] is not None:
        hb = int(data["historical_backlogs"])
        if hb < 0:
            raise ValueError("historical_backlogs cannot be negative")
        intel.historical_backlogs = hb

    json_list_fields = {
        "semester_records": "semester_records_json",
        "coding_platforms": "coding_platforms_json",
        "domain_interests": "domain_interests_json",
        "tech_stack": "tech_stack_json",
        "projects": "projects_json",
        "internships": "internships_json",
        "certifications": "certifications_json",
    }
    for key, col in json_list_fields.items():
        if key in data and data[key] is not None:
            if not isinstance(data[key], list):
                raise ValueError(f"{key} must be a list")
            setattr(intel, col, json.dumps(data[key]))

    json_dict_fields = {
        "soft_skills": "soft_skills_json",
        "learning_habits": "learning_habits_json",
        "career_preferences": "career_preferences_json",
        "manual_telemetry": "manual_telemetry_json",
    }
    for key, col in json_dict_fields.items():
        if key in data and data[key] is not None:
            if not isinstance(data[key], dict):
                raise ValueError(f"{key} must be an object")
            setattr(intel, col, json.dumps(data[key]))

    if "assessments" in data and data["assessments"] is not None:
        if not isinstance(data["assessments"], dict):
            raise ValueError("assessments must be an object")
        for assess_id, rec in data["assessments"].items():
            if not isinstance(rec, dict):
                raise ValueError(f"Assessment '{assess_id}' must be an object")
            st = rec.get("status", "Not Started")
            if st not in VALID_ASSESSMENT_STATUSES:
                raise ValueError(f"Invalid status '{st}' for assessment '{assess_id}'")
            if st == "Completed" and rec.get("score") is not None:
                sc = float(rec["score"])
                if sc < 0.0 or sc > 100.0:
                    raise ValueError(f"Assessment '{assess_id}' score must be 0–100")
        intel.assessments_json = json.dumps(data["assessments"])

    if "cp_experience" in data:
        intel.cp_experience = str(data["cp_experience"])[:80] if data["cp_experience"] else None
    if "resume_name" in data:
        intel.resume_name = str(data["resume_name"])[:255] if data["resume_name"] else None
    if "telemetry_consent" in data and data["telemetry_consent"] is not None:
        if not isinstance(data["telemetry_consent"], bool):
            raise ValueError("telemetry_consent must be a boolean")
        intel.telemetry_consent = data["telemetry_consent"]

    db.session.flush()
    completion = calculate_profile_completion(student_id)
    intel.completion_pct = completion["completion_pct"]
    db.session.commit()
    return get_intelligence_profile(student_id)


def update_optional_assessments(student_id: int, assessment_id: str, status: str, score=None) -> dict:
    """Update a single optional assessment without blocking profile or predictions."""
    if status not in VALID_ASSESSMENT_STATUSES:
        raise ValueError(f"Invalid assessment status '{status}'")
    if score is not None:
        s_val = float(score)
        if s_val < 0.0 or s_val > 100.0:
            raise ValueError("score must be between 0.0 and 100.0")
    else:
        s_val = None

    from datetime import datetime, timezone
    from app.models.student_intelligence import StudentIntelligenceProfile
    user = db.session.get(User, student_id)
    if not user:
        raise ValueError("Profile not found")

    intel = StudentIntelligenceProfile.query.filter_by(student_id=student_id).first()
    if not intel:
        intel = StudentIntelligenceProfile(student_id=student_id)
        db.session.add(intel)

    current = {}
    if intel.assessments_json:
        try:
            current = json.loads(intel.assessments_json) or {}
        except ValueError:
            current = {}

    current[assessment_id] = {
        "status": status,
        "score": s_val if status == "Completed" else None,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    intel.assessments_json = json.dumps(current)
    db.session.commit()
    return current
