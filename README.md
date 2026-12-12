# Student Records Assistant (Agentic AI)

A chat assistant that looks up and updates student records in an Excel file.
You type requests such as "Set CAT1 of 731123106101 to 45" or "Mark Divya as placed at
Example Tech, 6 LPA" and the AI agent finds the student, validates the value, updates
the sheet and tells you what changed.

## Run
1. `pip install -r requirements.txt`
2. Set your key: `export ANTHROPIC_API_KEY=your_key`  (Windows: `set ANTHROPIC_API_KEY=your_key`)
   **(Here I have used api key provided by BharatCode AI)**
4. `python app.py` and open http://localhost:5000
   Others on the same network can open `http://<your-computer-ip>:5000`.

A sample `students.xlsx` is created on first run. To use your own file, set `STUDENT_FILE=path.xlsx`.
Its first sheet must be named `Students` with these columns in row 1:
RegNo, Name, Department, Year, Section, Mentor, Phone, Email, Attendance_Pct, CAT1, CAT2,
Model_Exam, Fee_Status, Scholarship_Status, Placement_Status, Placement_Company, Package_LPA,
Internship_Status, Internship_Company, Internship_Weeks.

## What the agent can update
Marks (CAT1, CAT2 out of 50, Model_Exam out of 100), attendance %, class details (department,
year, section, mentor), contact details, fee and scholarship status, placement status/company/package,
internship status/company/weeks. Change the limits in `RULES` in `records.py`.
Register numbers cannot be changed and students cannot be deleted.

## Safety built in
- Every value is validated (ranges, allowed options, phone, email) before it is written.
- A backup of the Excel file is saved in `backups/` before each change.
- Every change is logged in the `AuditLog` sheet (time, who, old value, new value) and can be undone from the page.
- The agent asks which student when a name matches more than one.

## Open access, and how to tighten it
By default anyone who can open the page can update any field, with no login. To restrict:
- `PROTECTED_FIELDS=CAT1,CAT2,Model_Exam` blocks those fields from the agent.
- `AUTO_APPLY=0` makes changes wait in an approval panel until someone clicks Approve.
- `HOST=127.0.0.1` keeps the app on your own computer only.

## Test without an API key
`python test_agent.py` (uses a scripted fake model).

## Files
records.py (Excel, validation, audit) · agent.py (Claude tool-use loop) · app.py (web chat) · test_agent.py

## EXE file to run stand-alone
Double-click to run — opens http://localhost:8501 in your browser
On first run it creates students.db next to the exe and seeds demo data automatically
Login: admin / admin123 (also faculty/faculty123, cs001/student123)
For the AI assistant, set OPENAI_API_KEY (+ OPENAI_BASE_URL/OPENAI_MODEL for Bharatcode) before launching, then use AI Assistant → Test connection
Note: first launch takes ~1 minute while the one-file bundle unpacks. The size is large because Streamlit, pandas, and their data files are all bundled.

EXE file and how to use video available in drive link
https://drive.google.com/drive/folders/1d30BMPx8j6VBqdLXGtVy-l4RSAvy-vYM?usp=drive_link

