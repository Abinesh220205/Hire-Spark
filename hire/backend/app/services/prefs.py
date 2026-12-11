"""User preferences: notification categories and privacy. Stored as JSON on users.settings; missing keys fall back to defaults."""
import copy

DEFAULTS = {
    "notifications": {
        "email": True,          # master switch for emails
        "messages": True, "network": True, "jobs": True, "applications": True, "social": True, "marketing": True,
    },
    "privacy": {
        "profile_visibility": "public",    # public | connections
        "show_viewer_identity": True,      # False = you browse anonymously ("Someone viewed your profile")
        "allow_messages_from": "everyone", # everyone | connections
        "show_in_search": True,
        "show_followers": True,
    },
}

CATEGORY = {
    "message": "messages", "connection": "network", "follow": "network", "job_alert": "jobs",
    "application": "applications", "status": "applications", "interview": "applications", "assessment": "applications",
    "reminder": "applications", "like": "social", "comment": "social", "ad": "marketing", "marketing": "marketing",
}
ALWAYS = {"status", "interview", "assessment", "reminder", "payment", "company", "security"}  # never muted: they affect your applications / account


def merged(settings: dict | None) -> dict:
    out = copy.deepcopy(DEFAULTS)
    for group, vals in (settings or {}).items():
        if group in out and isinstance(vals, dict):
            for k, v in vals.items():
                if k in out[group]:
                    out[group][k] = v
    return out


def wants_inapp(settings: dict | None, kind: str) -> bool:
    if kind in ALWAYS:
        return True
    cat = CATEGORY.get(kind)
    return True if cat is None else bool(merged(settings)["notifications"].get(cat, True))


def wants_email(settings: dict | None, kind: str) -> bool:
    n = merged(settings)["notifications"]
    if not n["email"]:
        return kind in ALWAYS and kind in {"security", "payment"}  # receipts and security mail still go out
    return wants_inapp(settings, kind)

DEFAULT_LINK = {"status": "/applications", "interview": "/applications", "assessment": "/assessments", "reminder": "/applications",
                "job_alert": "/jobs", "application": "/applications", "connection": "/network", "follow": "/network", "like": "/feed",
                "comment": "/feed", "message": "/messages", "company": "/recruiter", "payment": "/billing", "ad": "/feed"}
