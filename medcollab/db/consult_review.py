"""Consult review transitions shared by both persistence backends."""
from datetime import date
import json


class ReviewConflict(ValueError):
    pass


def review_state(row):
    return json.loads(row.get("review_json") or '{"version":0,"messages":[],"decisions":{},"needs_info":false}')


def recommendations(row):
    result = {}
    for field in ("next_steps", "medication"):
        lines = (row.get(field) or "").splitlines()
        for i, line in enumerate(lines):
            if line.strip():
                result[f"{field}-{i}"] = line.strip()
    return result


def apply_review(row, user, data):
    state = review_state(row)
    sender = user["specialty"] == row["sender"]
    recipient = user["specialty"] == row["recipient"]
    if not (sender or recipient):
        raise PermissionError()
    if state["version"] != data["version"]:
        raise ReviewConflict("This consult changed. Refresh and review the latest version.")
    action, key = data["action"], data.get("key", "")
    text = data.get("text", "").strip()
    decision = state["decisions"].get(key, {})
    if action in ("include", "clarify", "defer", "clarification_reply"):
        if not row.get("answered_by") or key not in recommendations(row):
            raise ValueError("Choose a returned recommendation.")
        if action == "clarification_reply":
            if not recipient or decision.get("status") != "clarify":
                raise ReviewConflict("No clarification is awaiting your reply.")
        elif not sender:
            raise PermissionError()
    elif action in ("need_info", "info_reply"):
        if row.get("answered_by"):
            raise ReviewConflict("The opinion has already been returned.")
        if action == "need_info" and (not recipient or state["needs_info"]):
            raise ReviewConflict("An information request cannot be opened now.")
        if action == "info_reply" and (not sender or not state["needs_info"]):
            raise ReviewConflict("No information request is awaiting your reply.")
    else:
        raise ValueError("Unknown review action.")

    if action != "defer" and not text:
        raise ValueError("Enter the instructions, question, or reply.")
    if action == "include":
        owner = data.get("owner")
        due = date.fromisoformat(data.get("due") or "").isoformat()
        email = (row.get("plan_email") or data.get("email", "")).strip().lower()
        if owner not in ("patient", "clinic") or "@" not in email or len(email) > 120:
            raise ValueError("Enter a patient portal email and choose the task owner.")
        row["plan_email"] = email
        state["decisions"][key] = dict(status=action, instruction=text, owner=owner, due=due,
                                       approved_by=user["name"])
    elif action in ("defer", "clarify", "clarification_reply"):
        state["decisions"][key] = {"status": action}
    else:
        state["needs_info"] = action == "need_info"
    state["messages"].append(dict(action=action, key=key, text=text, author=user["name"]))
    state["version"] += 1
    row["review_json"] = json.dumps(state)
