"""Offline tests: no API key needed (the model is replaced by a scripted fake)."""
import os
import tempfile
from types import SimpleNamespace as NS

tmp = tempfile.mkdtemp()
os.environ["STUDENT_FILE"] = os.path.join(tmp, "students.xlsx")
os.environ["BACKUP_DIR"] = os.path.join(tmp, "backups")

import agent  # noqa: E402
import app as webapp  # noqa: E402
import records  # noqa: E402

records.seed()


def expect_error(fn, *a):
    try:
        fn(*a)
    except ValueError:
        return
    raise AssertionError("expected ValueError")


# --- validation and update/undo ------------------------------------------------
expect_error(records.stage_update, "731123106101", "CAT1", "75")            # above max
expect_error(records.stage_update, "731123106101", "Phone", "12345")         # bad phone
expect_error(records.stage_update, "731123106101", "RegNo", "x")             # locked
expect_error(records.stage_update, "999", "CAT1", "40")                      # unknown student
assert records.stage_update("731123106101", "CAT1", "44")["status"] == "no_change"

c = records.stage_update("731123106102", "Placement_Status", "placed", "test")
assert c["new"] == "Placed"
res = records.apply_changes([c["id"]], approved_by="tester")
assert res[0]["result"] == "applied"
assert records.get_student("731123106102")["Placement_Status"] == "Placed"
assert os.listdir(os.environ["BACKUP_DIR"])
log = records.recent_audit()
assert log[0]["ApprovedBy"] == "tester" and log[0]["NewValue"] == "Placed"
records.undo(log[0]["Row"], by="tester")
assert records.get_student("731123106102")["Placement_Status"] == "In Process"
expect_error(records.undo, log[0]["Row"])  # cannot undo the same change twice
assert len(records.search_students("karthik")) == 2
assert len(records.list_students("ECE", "4", "A")) == 3

# --- agent loop with a scripted fake model ---------------------------------------
def tool(i, name, **inp):
    return NS(type="tool_use", id=i, name=name, input=inp)


def say(t):
    return NS(type="text", text=t)


script = iter([
    NS(stop_reason="tool_use", content=[tool("t1", "search_students", query="Divya")]),
    NS(stop_reason="tool_use", content=[
        tool("t2", "update_student", regno="731123106105", field="Attendance_Pct", value="97", reason="user request"),
        tool("t3", "update_student", regno="731123106105", field="Internship_Weeks", value="99"),  # invalid
    ]),
    NS(stop_reason="end_turn", content=[say("Done: attendance 95 -> 97. Internship weeks must be 0-52.")]),
])
fake = NS(messages=NS(create=lambda **kw: next(script)))
hist = []
reply = agent.run_turn(hist, "Set Divya's attendance to 97 and internship weeks to 99", user="Prof", client=fake)
assert "97" in reply
assert records.get_student("731123106105")["Attendance_Pct"] == 97
assert records.get_student("731123106105")["Internship_Weeks"] == 8  # invalid update did not apply
errs = [m for m in hist if m["role"] == "user" and isinstance(m["content"], list)]
assert errs[-1]["content"][1]["is_error"] is True

# --- web app -------------------------------------------------------------------
cl = webapp.app.test_client()
assert b"Student Records Assistant" in cl.get("/").data
assert cl.get("/api/audit").json[0]["ApprovedBy"] == "Prof"
r = cl.post("/api/chat", json={"message": "hello"})  # no API key here -> graceful message
assert r.status_code == 200 and "reply" in r.json
assert cl.post("/api/chat", json={"message": ""}).status_code == 400
row = cl.get("/api/audit").json[0]["Row"]
assert cl.post("/api/undo", json={"row": row, "user": "Prof"}).status_code == 200
assert records.get_student("731123106105")["Attendance_Pct"] == 95
print("all tests passed")
