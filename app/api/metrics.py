"""
Metrics Blueprint

Endpoints:
    POST /api/metrics/fetch  — Fetch GitHub + LeetCode data for the student

This endpoint is called synchronously when the student submits their
profile URLs. No background workers — data is fetched during the request.
"""

import logging
import requests
from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity

from app.integrations.codeforces_fetcher import fetch_codeforces_profile
from app.integrations.clist_fetcher import fetch_clist_account
from app.services import metrics_service

logger = logging.getLogger(__name__)

metrics_bp = Blueprint("metrics", __name__)


@metrics_bp.route("/fetch", methods=["POST"])
@jwt_required()
def fetch_metrics():
    """
    Fetch public profile data from GitHub and LeetCode.

    The student provides their profile URLs/handles, and the backend
    fetches commit stats, problem-solving data, etc. synchronously.

    Expected JSON payload:
        {
            "github_handle": "string" (optional),
            "leetcode_username": "string" (optional)
        }

    Returns:
        200: {
            "github": { "total_commits": int, "repos": int, "languages": [...] },
            "leetcode": { "problems_solved": int, "easy": int, "medium": int, "hard": int, "rating": float }
        }
        400: { "error": "At least one handle/username is required" }
        502: { "error": "Failed to fetch from external API" }
    """
    student_id = int(get_jwt_identity())

    # Validate that the JSON payload is an object
    if request.data:
        data = request.get_json(silent=True)
        if data is None or not isinstance(data, dict):
            return jsonify({"error": "Request body must be a JSON object"}), 400
    else:
        data = {}

    github_handle = data.get("github_handle") or data.get("github_username")
    leetcode_username = data.get("leetcode_username")

    try:
        results = metrics_service.fetch_and_update_metrics(
            student_id=student_id,
            github_handle=github_handle,
            leetcode_username=leetcode_username,
        )
    except ValueError as exc:
        err_msg = str(exc)
        if err_msg == "Student not found":
            return jsonify({"error": "Student not found"}), 404
        if err_msg == "At least one handle/username is required":
            return jsonify({"error": "At least one handle/username is required"}), 400
        return jsonify({"error": "Invalid input provided"}), 400
    except (requests.RequestException, ConnectionError):
        return jsonify({"error": "Failed to fetch from external API"}), 502
    except Exception:
        logger.exception("Unexpected error while fetching metrics for student %s", student_id)
        return jsonify({"error": "Internal server error"}), 500

    return jsonify(results), 200


@metrics_bp.route("/telemetry", methods=["GET"])
@jwt_required()
def get_telemetry():
    """
    Get student's current saved telemetry details and cached metrics.

    Returns:
        200: {
            "github_handle": str,
            "leetcode_username": str,
            "last_synced": str | null,
            "dsa_score": float,
            "github": { ... } | null,
            "leetcode": { ... } | null
        }
        404: { "error": "Student not found" }
    """
    student_id = int(get_jwt_identity())
    try:
        results = metrics_service.get_student_telemetry(student_id=student_id)
        return jsonify(results), 200
    except ValueError as exc:
        if str(exc) == "Student not found":
            return jsonify({"error": "Student not found"}), 404
        logger.warning("Validation error fetching telemetry for student %s: %s", student_id, exc)
        return jsonify({"error": "Invalid input provided"}), 400
    except Exception:
        logger.exception("Unexpected error fetching telemetry for student %s", student_id)
        return jsonify({"error": "Internal server error"}), 500


@metrics_bp.route("/sync-platforms", methods=["POST"])
@jwt_required()
def sync_multi_platforms():
    """
    Unified multi-platform telemetry sync:
      - GitHub -> official GitHub REST API
      - LeetCode -> public LeetCode GraphQL API
      - Codeforces -> official Codeforces public REST API
      - CodeChef / GeeksforGeeks / AtCoder / HackerRank / Kaggle -> CLIST.by unified API
    """
    student_id = int(get_jwt_identity())
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Request body must be a JSON object"}), 400

    response_payload = {"platforms": {}}

    github_handle = (data.get("github_handle") or "").strip()
    leetcode_username = (data.get("leetcode_username") or "").strip()
    if github_handle or leetcode_username:
        try:
            core = metrics_service.fetch_and_update_metrics(
                student_id=student_id,
                github_handle=github_handle or None,
                leetcode_username=leetcode_username or None,
            )
            if "github" in core:
                response_payload["platforms"]["github"] = core["github"]
            if "leetcode" in core:
                response_payload["platforms"]["leetcode"] = core["leetcode"]
        except Exception as exc:
            logger.warning("Core GitHub/LeetCode sync warning for student %s: %s", student_id, exc)

    codeforces_handle = (data.get("codeforces_handle") or "").strip()
    if codeforces_handle:
        response_payload["platforms"]["codeforces"] = fetch_codeforces_profile(codeforces_handle)

    for clist_key in ("codechef", "geeksforgeeks", "atcoder", "hackerrank", "kaggle"):
        raw = (data.get(f"{clist_key}_handle") or data.get(clist_key) or "").strip()
        if raw:
            response_payload["platforms"][clist_key] = fetch_clist_account(clist_key, raw)

    return jsonify(response_payload), 200
