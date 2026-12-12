"""Agentic AI for student record updates (Claude tool-use loop)."""
import json
import os

import records

MODEL = os.environ.get("MODEL", "claude-sonnet-5-5")

FIELD_HELP = (
    "Class details: Department, Year (1-4), Section, Mentor. Contact: Phone, Email. "
    "Marks: CAT1 (0-50), CAT2 (0-50), Model_Exam (0-100). Attendance_Pct (0-100). "
    "Fees: Fee_Status (Paid/Partial/Pending), Scholarship_Status (Not Applied/Applied/Approved/Rejected). "
    "Placement: Placement_Status (Not Registered/Registered/In Process/Placed/Not Placed), "
    "Placement_Company, Package_LPA. Internship: Internship_Status (Not Started/Ongoing/Completed), "
    "Internship_Company, Internship_Weeks."
)

SYSTEM = f"""You are the Student Records Assistant for a college department. People chat with you to
look up and update student records stored in an Excel sheet.

Fields you can update: {FIELD_HELP}

How to work:
- Find the student first with search_students (by name or register number) or list_students (by class).
  If a name matches more than one student, ask which one (show register numbers). Never guess.
- Use get_student when the user asks to see a record or when you need the current value.
- Use update_student for each requested change. For many students, call it once per student/field.
- {'Updates are applied immediately and logged; tell the user plainly what changed (old -> new).' if records.AUTO_APPLY else 'Updates are only STAGED; staff must approve them in the Pending panel. Never say they are saved.'}
- If a value is rejected by validation, explain why and ask for a corrected value. Do not invent values.
- Only change what the user asked for. If a request is unclear (missing student, field or value), ask one short question.
- You cannot delete students or change register numbers. Keep replies short and clear."""

TOOLS = [
    {"name": "search_students", "description": "Find students by name or register number (partial match).",
     "input_schema": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}},
    {"name": "list_students", "description": "List students of a class. Any filter may be left empty.",
     "input_schema": {"type": "object", "properties": {
         "department": {"type": "string"}, "year": {"type": "string"}, "section": {"type": "string"}}}},
    {"name": "get_student", "description": "Get the full record of one student by exact register number.",
     "input_schema": {"type": "object", "properties": {"regno": {"type": "string"}}, "required": ["regno"]}},
    {"name": "update_student", "description": "Update one field of one student. Value is validated first.",
     "input_schema": {"type": "object", "properties": {
         "regno": {"type": "string"},
         "field": {"type": "string", "enum": records.EDITABLE_FIELDS},
         "value": {"type": "string"},
         "reason": {"type": "string", "description": "Short note on why, e.g. what the user said"}},
         "required": ["regno", "field", "value"]}},
]


def dispatch(name, args, user):
    try:
        if name == "search_students":
            return records.search_students(args["query"])
        if name == "list_students":
            return records.list_students(args.get("department", ""), args.get("year", ""), args.get("section", ""))
        if name == "get_student":
            return records.get_student(args["regno"])
        if name == "update_student":
            res = records.stage_update(args["regno"], args["field"], args["value"], args.get("reason", ""))
            if res["status"] == "staged" and records.AUTO_APPLY:
                done = records.apply_changes([res["id"]], approved_by=user)[0]
                return {"status": done["result"], "student": done["name"], "regno": done["regno"],
                        "field": done["field"], "old": done["old"], "new": done["new"]}
            return res
        return {"error": f"unknown tool {name}"}
    except (ValueError, KeyError) as e:
        return {"error": str(e)}


def run_turn(history, user_text, user="anonymous", client=None, max_steps=15):
    """Run one user message through the agent loop; returns the assistant's reply text."""
    if client is None:
        import anthropic
        client = anthropic.Anthropic()
    history.append({"role": "user", "content": user_text})
    for _ in range(max_steps):
        resp = client.messages.create(model=MODEL, max_tokens=1500, system=SYSTEM, tools=TOOLS, messages=history)
        history.append({"role": "assistant", "content": resp.content})
        if resp.stop_reason != "tool_use":
            return "".join(b.text for b in resp.content if b.type == "text").strip()
        results = []
        for b in resp.content:
            if b.type == "tool_use":
                out = dispatch(b.name, b.input, user)
                results.append({"type": "tool_result", "tool_use_id": b.id,
                                "content": json.dumps(out, default=str),
                                "is_error": isinstance(out, dict) and "error" in out})
        history.append({"role": "user", "content": results})
    return "I stopped because the request needed too many steps. Please try a smaller request."
