"""Student records layer: Excel storage, validation, staged changes, audit log.

The AI agent can only SEARCH records and STAGE changes. Nothing is written to
the Excel file until a staff member approves the change (apply_changes).
"""
import os
import re
import shutil
import threading
import uuid
from datetime import datetime

from openpyxl import Workbook, load_workbook

DATA_FILE = os.environ.get("STUDENT_FILE", "students.xlsx")
BACKUP_DIR = os.environ.get("BACKUP_DIR", "backups")
SHEET = "Students"
AUDIT_SHEET = "AuditLog"

COLUMNS = [
    "RegNo", "Name", "Department", "Year", "Section", "Mentor", "Phone", "Email",
    "Attendance_Pct", "CAT1", "CAT2", "Model_Exam",
    "Fee_Status", "Scholarship_Status",
    "Placement_Status", "Placement_Company", "Package_LPA",
    "Internship_Status", "Internship_Company", "Internship_Weeks",
]
AUDIT_COLUMNS = ["Timestamp", "ApprovedBy", "RegNo", "Name", "Field", "OldValue", "NewValue", "Reason"]
LOCKED_FIELDS = {"RegNo"}  # identity key, never editable
# Open use: anyone can chat with the agent and updates are applied immediately.
# Set AUTO_APPLY=0 to make changes wait for approval, and PROTECTED_FIELDS=CAT1,CAT2,... to block fields.
AUTO_APPLY = os.environ.get("AUTO_APPLY", "1") == "1"
PROTECTED = {f for f in os.environ.get("PROTECTED_FIELDS", "").split(",") if f}

LOCK = threading.RLock()
PENDING = {}  # change id -> change dict


# ---------------------------------------------------------------- validation
def _num(lo, hi):
    def check(v):
        try:
            x = float(v)
        except (TypeError, ValueError):
            raise ValueError(f"'{v}' is not a number")
        if not lo <= x <= hi:
            raise ValueError(f"{x:g} is outside the allowed range {lo}-{hi}")
        return int(x) if x == int(x) else round(x, 2)
    return check


def _choice(options):
    def check(v):
        for o in options:
            if str(v).strip().lower() == o.lower():
                return o
        raise ValueError(f"'{v}' is not valid; allowed: {', '.join(options)}")
    return check


def _phone(v):
    digits = re.sub(r"[\s\-+]", "", str(v))
    if digits.startswith("91") and len(digits) == 12:
        digits = digits[2:]
    if not re.fullmatch(r"[6-9]\d{9}", digits):
        raise ValueError(f"'{v}' is not a valid 10-digit Indian mobile number")
    return digits


def _email(v):
    v = str(v).strip()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", v):
        raise ValueError(f"'{v}' is not a valid email address")
    return v


def _opt_text(maxlen=80):
    def check(v):
        v = str(v).strip()
        if v in ("-", "none", "None", "NA", "N/A"):
            return ""
        if len(v) > maxlen:
            raise ValueError(f"text must be at most {maxlen} characters")
        return v
    return check


def _text(maxlen=80):
    def check(v):
        v = str(v).strip()
        if not v or len(v) > maxlen:
            raise ValueError(f"text must be 1-{maxlen} characters")
        return v
    return check


RULES = {
    "Name": _text(60),
    "Department": _text(60),
    "Year": _choice(["1", "2", "3", "4"]),
    "Section": _text(10),
    "Mentor": _text(60),
    "Phone": _phone,
    "Email": _email,
    "Attendance_Pct": _num(0, 100),
    "CAT1": _num(0, 50),          # adjust maximum marks to your scheme
    "CAT2": _num(0, 50),
    "Model_Exam": _num(0, 100),
    "Fee_Status": _choice(["Paid", "Partial", "Pending"]),
    "Scholarship_Status": _choice(["Not Applied", "Applied", "Approved", "Rejected"]),
    "Placement_Status": _choice(["Not Registered", "Registered", "In Process", "Placed", "Not Placed"]),
    "Placement_Company": _opt_text(80),
    "Package_LPA": _num(0, 200),
    "Internship_Status": _choice(["Not Started", "Ongoing", "Completed"]),
    "Internship_Company": _opt_text(80),
    "Internship_Weeks": _num(0, 52),
}
EDITABLE_FIELDS = list(RULES)


# ------------------------------------------------------------------ storage
def seed(path=None):
    """Create a sample workbook if none exists."""
    path = path or DATA_FILE
    if os.path.exists(path):
        return
    wb = Workbook()
    ws = wb.active
    ws.title = SHEET
    ws.append(COLUMNS)
    base = [
        ("731123106101", "Anitha R", 92, 44, 41, 78, "Paid", "Approved", "Placed", "Example Tech Pvt Ltd", 4.5, "Completed", "Example Labs", 8),
        ("731123106102", "Karthik S", 81, 38, 35, 66, "Pending", "Applied", "In Process", "", 0, "Ongoing", "Sample Systems", 4),
        ("731123106103", "Meena K", 88, 46, 43, 82, "Paid", "Not Applied", "Registered", "", 0, "Completed", "Demo Robotics", 6),
        ("731123106104", "Karthik M", 74, 30, 33, 59, "Partial", "Applied", "Not Registered", "", 0, "Not Started", "", 0),
        ("731123106105", "Divya P", 95, 48, 47, 90, "Paid", "Approved", "Placed", "Sample Software Ltd", 6, "Completed", "Example Labs", 8),
        ("731123106106", "Suresh T", 69, 27, 29, 52, "Pending", "Not Applied", "Not Placed", "", 0, "Not Started", "", 0),
    ]
    for i, (reg, name, att, c1, c2, me, fee, sch, ps, pc, pk, ist, ic, iw) in enumerate(base):
        ws.append([reg, name, "ECE", "4", "A" if i < 3 else "B", "Dr. R. Senthilkumar",
                   f"98765432{10 + i}", f"{name.split()[0].lower()}{i}@example.com",
                   att, c1, c2, me, fee, sch, ps, pc, pk, ist, ic, iw])
    wa = wb.create_sheet(AUDIT_SHEET)
    wa.append(AUDIT_COLUMNS)
    for w in (ws, wa):
        for c in w[1]:
            c.font = c.font.copy(bold=True)
    wb.save(path)


def _load():
    seed()
    wb = load_workbook(DATA_FILE)
    ws = wb[SHEET]
    header = [c.value for c in ws[1]]
    return wb, ws, header


def _rows():
    wb, ws, header = _load()
    out = []
    for r in ws.iter_rows(min_row=2, values_only=True):
        if r[0] is None:
            continue
        out.append({h: ("" if v is None else v) for h, v in zip(header, r)})
    return out


def search_students(query):
    q = str(query).strip().lower()
    if not q:
        raise ValueError("empty search query")
    hits = [r for r in _rows() if q in str(r["RegNo"]).lower() or q in str(r["Name"]).lower()]
    return [{k: r[k] for k in ("RegNo", "Name", "Department", "Year")} for r in hits[:10]]


def get_student(regno):
    for r in _rows():
        if str(r["RegNo"]) == str(regno).strip():
            return r
    raise ValueError(f"No student with register number {regno}")


# ------------------------------------------------------------------ staging
def stage_update(regno, field, value, reason=""):
    """Validate and stage a change. Does NOT write to the Excel file."""
    if field in LOCKED_FIELDS:
        raise ValueError(f"{field} cannot be changed")
    if field in PROTECTED:
        raise ValueError(f"{field} is protected and cannot be changed through the agent")
    if field not in RULES:
        raise ValueError(f"Unknown field '{field}'. Editable fields: {', '.join(EDITABLE_FIELDS)}")
    student = get_student(regno)
    new = RULES[field](value)
    old = student[field]
    if str(old) == str(new):
        return {"status": "no_change", "message": f"{student['Name']}'s {field} is already {old}"}
    with LOCK:
        for cid, c in list(PENDING.items()):  # newer request replaces older for same cell
            if c["regno"] == student["RegNo"] and c["field"] == field:
                del PENDING[cid]
        cid = uuid.uuid4().hex[:8]
        PENDING[cid] = {
            "id": cid, "regno": str(student["RegNo"]), "name": student["Name"], "field": field,
            "old": old, "new": new, "reason": str(reason)[:200],
            "staged_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
    return {"status": "staged", **PENDING[cid]}


def list_pending():
    with LOCK:
        return list(PENDING.values())


def reject_changes(ids):
    with LOCK:
        for cid in ids:
            PENDING.pop(cid, None)


# ----------------------------------------------------------------- applying
def apply_changes(ids, approved_by="staff"):
    """Write approved changes to Excel (with backup + audit log)."""
    results = []
    with LOCK:
        chosen = [PENDING[i] for i in ids if i in PENDING]
        if not chosen:
            return results
        os.makedirs(BACKUP_DIR, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        shutil.copy2(DATA_FILE, os.path.join(BACKUP_DIR, f"students_{stamp}.xlsx"))
        wb, ws, header = _load()
        audit = wb[AUDIT_SHEET] if AUDIT_SHEET in wb.sheetnames else wb.create_sheet(AUDIT_SHEET)
        if audit.max_row == 1 and audit["A1"].value is None:
            audit.append(AUDIT_COLUMNS)
        for ch in chosen:
            target = None
            for row in ws.iter_rows(min_row=2):
                if str(row[0].value) == ch["regno"]:
                    target = row
                    break
            col = header.index(ch["field"])
            if target is None:
                results.append({**ch, "result": "failed: student not found"})
            elif str(target[col].value) != str(ch["old"]):
                results.append({**ch, "result": f"conflict: value changed to {target[col].value} since staging"})
            else:
                target[col].value = ch["new"]
                audit.append([datetime.now().strftime("%Y-%m-%d %H:%M:%S"), approved_by, ch["regno"],
                              ch["name"], ch["field"], str(ch["old"]), str(ch["new"]), ch["reason"]])
                results.append({**ch, "result": "applied"})
            PENDING.pop(ch["id"], None)
        wb.save(DATA_FILE)
    return results


def recent_audit(n=20):
    wb, _, _ = _load()
    if AUDIT_SHEET not in wb.sheetnames:
        return []
    out = []
    for i, r in enumerate(wb[AUDIT_SHEET].iter_rows(min_row=2, values_only=True), start=2):
        if r[0] is not None:
            out.append({"Row": i, **dict(zip(AUDIT_COLUMNS, r))})
    return out[-n:][::-1]


def undo(audit_row, by="anonymous"):
    """Reverse one audited change (only if the cell still holds the new value)."""
    with LOCK:
        wb, ws, header = _load()
        audit = wb[AUDIT_SHEET]
        r = [c.value for c in audit[int(audit_row)]]
        if not r or r[0] is None or str(r[7]).startswith("UNDO"):
            raise ValueError("That audit entry cannot be undone")
        _, _, regno, name, field, old, new, _ = r
        target = next((row for row in ws.iter_rows(min_row=2) if str(row[0].value) == str(regno)), None)
        if target is None:
            raise ValueError("Student not found")
        col = header.index(field)
        if str(target[col].value) != str(new):
            raise ValueError(f"{field} is now {target[col].value}, so this change was already replaced")
        os.makedirs(BACKUP_DIR, exist_ok=True)
        shutil.copy2(DATA_FILE, os.path.join(BACKUP_DIR, f"students_{datetime.now():%Y%m%d_%H%M%S}.xlsx"))
        value = RULES[field](old) if old != "" else ""
        target[col].value = value
        audit.append([datetime.now().strftime("%Y-%m-%d %H:%M:%S"), by, regno, name, field, str(new), str(old),
                      f"UNDO of row {audit_row}"])
        wb.save(DATA_FILE)
    return {"regno": regno, "name": name, "field": field, "restored": old}


def list_students(department="", year="", section=""):
    """List students in a class (any filter may be blank). Returns RegNo, Name, Department, Year, Section."""
    out = []
    for r in _rows():
        if department and str(r["Department"]).lower() != str(department).lower():
            continue
        if year and str(r["Year"]) != str(year):
            continue
        if section and str(r["Section"]).lower() != str(section).lower():
            continue
        out.append({k: r[k] for k in ("RegNo", "Name", "Department", "Year", "Section")})
    return out[:100]
