"""Regenerate the two diagrams in docs/ (needs Graphviz: `dot` on the PATH).

    python docs/make_diagrams.py

  ER_model.pdf / .png           conceptual ER model (Chen notation: entity
                                rectangles, relationship diamonds, cardinalities)
  relational_schema.pdf / .png  logical schema, read from the live database
                                (information_schema), crow's-foot notation
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pymysql                                  # noqa: E402
from pymysql.cursors import DictCursor          # noqa: E402

from app.config import Config                   # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))

# --------------------------------------------------------------------------
# 1. Conceptual ER model
# --------------------------------------------------------------------------
# entity: (name, key attribute, other attributes, weak?)
GROUPS = [
    ("Security", "#eef2ff", [
        ("Role", "role_id", "code, name", False),
        ("Permission", "permission_id", "code, description", False),
        ("User", "user_id", "username, password_hash, full_name, email, is_active", False),
    ]),
    ("Organisation", "#ecfdf5", [
        ("Department", "department_id", "name, description", False),
        ("Specialty", "specialty_id", "name, code_prefix, description", False),
        ("TemplateField", "field_id", "field_key, label, field_type, options, is_required", False),
        ("Specialist", "specialist_id", "license_number, phone", False),
        ("PaymentRule", "rule_id", "name, rule_type, rate_percent, fixed_fee", False),
        ("Room", "room_id", "name", False),
    ]),
    ("Patient record", "#fff7ed", [
        ("Patient", "patient_id", "patient_code, name, date_of_birth, contact details,\\nemergency contact, allergies, medical_notes, row_version", False),
        ("RecordLock", "(patient)", "lock_start, expires_at", True),
    ]),
    ("Clinical", "#fefce8", [
        ("Case", "case_id", "case_code, title, diagnosis, status, dates,\\naudit_status, approved_amount, variance_explanation", False),
        ("ClinicalRecord", "record_id", "visit_date, observations, notes", False),
        ("TreatmentPlan", "plan_id", "summary, approval_status, decision", False),
        ("PlanItem", "item_id", "procedure_name, sessions_planned, estimated_cost", True),
        ("TreatmentSession", "session_id", "session_date, procedure_performed,\\nprogress_notes, actual_cost", False),
        ("Attachment", "attachment_id", "file location, file type, category,\\ndescription, uploaded_at", False),
    ]),
    ("Scheduling", "#f0f9ff", [
        ("Appointment", "appointment_id", "appointment_code, start_at, duration, type,\\nstatus, reminder_method, reminder_hours_before", False),
        ("Notification", "notification_id", "channel, recipient, status, sent_at", False),
    ]),
    ("Finance and audit", "#fdf2f8", [
        ("Budget", "budget_id", "allocated_amount, approved_amount, status,\\neffective_from, effective_to", False),
        ("FinancialTransaction", "transaction_id", "reference, type (invoice / payment / refund),\\namount, date, method, status", False),
        ("SpecialistPayment", "payment_id", "calculation_basis, eligible_amount, rate, fixed_fee,\\nprocedure_count, amount, status, payment_reference", False),
        ("AuditLog", "audit_id", "entity, record id, action, previous value,\\nnew value, timestamp", False),
    ]),
]

# relationship: (name, entity A, cardinality at A, entity B, cardinality at B, attributes)
#   read as:  one A is related to <card at B> B;  one B to <card at A> A
RELATIONSHIPS = [
    ("granted", "Role", "M", "Permission", "N", ""),
    ("has role", "User", "N", "Role", "1", ""),
    ("is a", "Specialist", "0..1", "User", "1", ""),
    ("practises", "Specialist", "N", "Specialty", "1", ""),
    ("belongs to", "Specialty", "N", "Department", "1", ""),
    ("defines form", "Specialty", "1", "TemplateField", "N", ""),
    ("paid under", "Specialist", "N", "PaymentRule", "1", ""),
    ("located in", "Room", "N", "Department", "0..1", ""),
    ("is locked by", "Patient", "1", "RecordLock", "0..1", ""),
    ("holds", "User", "1", "RecordLock", "N", ""),
    ("requests access to", "User", "M", "Patient", "N", "requested_at, status"),
    ("has", "Patient", "1", "Case", "N", ""),
    ("classified as", "Case", "N", "Specialty", "1", ""),
    ("responsible for", "Specialist", "1", "Case", "N", ""),
    ("documented by", "Case", "1", "ClinicalRecord", "N", ""),
    ("records value", "ClinicalRecord", "M", "TemplateField", "N", "value_text"),
    ("planned by", "Case", "1", "TreatmentPlan", "0..1", ""),
    ("contains", "TreatmentPlan", "1", "PlanItem", "N", ""),
    ("treated in", "Case", "1", "TreatmentSession", "N", ""),
    ("delivers", "TreatmentSession", "N", "PlanItem", "0..1", ""),
    ("performs", "Specialist", "1", "TreatmentSession", "N", ""),
    ("illustrated by", "Case", "1", "Attachment", "N", ""),
    ("uploads", "User", "1", "Attachment", "N", ""),
    ("books", "Patient", "1", "Appointment", "N", ""),
    ("attends", "Specialist", "1", "Appointment", "N", ""),
    ("takes place in", "Appointment", "N", "Room", "0..1", ""),
    ("relates to", "Appointment", "N", "Case", "0..1", ""),
    ("reminded by", "Appointment", "1", "Notification", "N", ""),
    ("is allocated", "Patient", "1", "Budget", "N", ""),
    ("limits", "Budget", "N", "Case", "0..1", ""),
    ("billed through", "Case", "1", "FinancialTransaction", "N", ""),
    ("remunerated by", "Case", "1", "SpecialistPayment", "N", ""),
    ("receives", "Specialist", "1", "SpecialistPayment", "N", ""),
    ("applies", "SpecialistPayment", "N", "PaymentRule", "1", ""),
    ("performed", "User", "0..1", "AuditLog", "N", ""),
]


def conceptual_dot():
    out = ['digraph ER {',
           '  graph [layout=dot, rankdir=LR, nodesep=0.35, ranksep=0.9, splines=true, '
           'fontname="Helvetica", labelloc=t, fontsize=22, pad=0.4, '
           'label="Medical Center Management System - Conceptual ER model (Chen notation)\\n'
           'Rectangle = entity (double border = weak entity), diamond = relationship, '
           'underlined = key. The number on a line says how many of the entity at that end take part (1, 0..1, N, M)."];',
           '  node [fontname="Helvetica", fontsize=11];',
           '  edge [fontname="Helvetica", fontsize=11, arrowhead=none, color="#475569"];']
    for index, (title, colour, entities) in enumerate(GROUPS):
        out.append('  subgraph cluster_%d { label="%s"; style="rounded,filled"; color="#cbd5e1"; '
                   'fillcolor="%s"; fontsize=14; fontcolor="#334155";' % (index, title, colour))
        for name, key, attributes, weak in entities:
            label = ('<<TABLE BORDER="0" CELLBORDER="0" CELLPADDING="1">'
                     '<TR><TD><B><FONT POINT-SIZE="14">%s</FONT></B></TD></TR>'
                     '<TR><TD><U>%s</U></TD></TR>'
                     '<TR><TD><FONT POINT-SIZE="9" COLOR="#475569">%s</FONT></TD></TR></TABLE>>'
                     % (name, key, attributes.replace("\\n", "<BR/>")))
            out.append('    "%s" [shape=box, peripheries=%d, style=filled, fillcolor=white, '
                       'label=%s];' % (name, 2 if weak else 1, label))
        out.append('  }')
    for index, (name, a, card_a, b, card_b, attributes) in enumerate(RELATIONSHIPS):
        node = "r%d" % index
        label = name if not attributes else "%s\\n(%s)" % (name, attributes)
        out.append('  %s [shape=diamond, style=filled, fillcolor="#f8fafc", color="#475569", '
                   'fontsize=10, margin="0.02,0.02", label="%s"];' % (node, label))
        out.append('  "%s" -> %s [label=" %s ", fontsize=13, fontcolor="#b91c1c"];'
                   % (a, node, card_a))
        out.append('  %s -> "%s" [label=" %s ", fontsize=13, fontcolor="#b91c1c"];'
                   % (node, b, card_b))
    out.append('}')
    return "\n".join(out)


# --------------------------------------------------------------------------
# 2. Relational schema, read from the database itself
# --------------------------------------------------------------------------
LAYERS = {
    "#eef2ff": ("role", "permission", "role_permission", "app_user"),
    "#ecfdf5": ("department", "specialty", "template_field", "specialist", "payment_rule", "room"),
    "#fff7ed": ("patient", "record_lock", "lock_request"),
    "#fefce8": ("medical_case", "clinical_record", "clinical_record_value", "treatment_plan",
                "treatment_plan_item", "treatment_session", "attachment"),
    "#f0f9ff": ("appointment", "notification"),
    "#fdf2f8": ("budget", "financial_transaction", "specialist_payment", "audit_log"),
    "#f1f5f9": ("system_setting", "code_sequence"),
}
# links to app_user that only say "who did it" are listed in the box, not drawn
WHO_COLUMNS = {"created_by", "recorded_by", "uploaded_by", "decided_by", "audited_by",
               "voided_by", "calculated_by", "approved_by", "updated_by", "requested_by"}


def relational_dot():
    connection = pymysql.connect(host=Config.DB_HOST, port=Config.DB_PORT, user=Config.DB_USER,
                                 password=Config.DB_PASSWORD, database=Config.DB_NAME,
                                 cursorclass=DictCursor)
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT TABLE_NAME AS t, COLUMN_NAME AS c, COLUMN_TYPE AS ty, IS_NULLABLE AS nul, "
            "COLUMN_KEY AS k, EXTRA AS extra FROM information_schema.COLUMNS "
            "WHERE TABLE_SCHEMA = %s AND TABLE_NAME NOT LIKE 'v\\_%%' "
            "ORDER BY TABLE_NAME, ORDINAL_POSITION", (Config.DB_NAME,))
        columns = cursor.fetchall()
        cursor.execute(
            "SELECT TABLE_NAME AS t, COLUMN_NAME AS c, REFERENCED_TABLE_NAME AS rt, "
            "CONSTRAINT_NAME AS name FROM information_schema.KEY_COLUMN_USAGE "
            "WHERE TABLE_SCHEMA = %s AND REFERENCED_TABLE_NAME IS NOT NULL "
            "ORDER BY TABLE_NAME, CONSTRAINT_NAME, ORDINAL_POSITION", (Config.DB_NAME,))
        foreign_keys = cursor.fetchall()
    connection.close()

    fk_columns = {(fk["t"], fk["c"]) for fk in foreign_keys}
    colour_of = {table: colour for colour, tables in LAYERS.items() for table in tables}
    tables = {}
    for column in columns:
        tables.setdefault(column["t"], []).append(column)

    out = ['digraph schema {',
           '  graph [rankdir=LR, nodesep=0.3, ranksep=1.3, splines=true, fontname="Helvetica", '
           'labelloc=t, fontsize=22, pad=0.4, '
           'label="Medical Center Management System - Relational schema (MySQL, crow\'s-foot notation)\\n'
           'PK = primary key, FK = foreign key, U = unique, * = NOT NULL. '
           'The crow\'s foot is on the \\"many\\" side; a circle means the link is optional. '
           '\\"Who did it\\" links to app_user (created_by, approved_by ...) are marked FK but not drawn."];',
           '  node [shape=plain, fontname="Helvetica", fontsize=10];',
           '  edge [color="#475569", arrowsize=1.1];']
    for table, cols in tables.items():
        rows = ['<TR><TD COLSPAN="3" BGCOLOR="#0f766e"><FONT COLOR="white"><B>%s</B></FONT></TD></TR>'
                % table]
        for col in cols:
            flags = []
            if col["k"] == "PRI":
                flags.append("PK")
            if (table, col["c"]) in fk_columns:
                flags.append("FK")
            if col["k"] == "UNI":
                flags.append("U")
            name = col["c"] + ("*" if col["nul"] == "NO" else "")
            if col["k"] == "PRI":
                name = "<U>%s</U>" % name
            kind = col["ty"]
            if kind.startswith("enum"):
                kind = "enum"
            if "STORED GENERATED" in col["extra"] or "VIRTUAL GENERATED" in col["extra"]:
                kind += " (generated)"
            rows.append('<TR><TD ALIGN="LEFT" PORT="%s"><FONT COLOR="#b45309">%s</FONT></TD>'
                        '<TD ALIGN="LEFT">%s</TD><TD ALIGN="LEFT"><FONT COLOR="#64748b">%s</FONT></TD></TR>'
                        % (col["c"], " ".join(flags) or " ", name, kind))
        out.append('  %s [label=<<TABLE BORDER="1" CELLBORDER="0" CELLSPACING="0" CELLPADDING="3" '
                   'BGCOLOR="%s" COLOR="#94a3b8">%s</TABLE>>];'
                   % (table, colour_of.get(table, "white"), "".join(rows)))

    column_info = {(c["t"], c["c"]): c for c in columns}
    drawn = set()
    for fk in foreign_keys:
        if fk["c"] in WHO_COLUMNS or (fk["t"], fk["name"]) in drawn:
            continue
        drawn.add((fk["t"], fk["name"]))            # composite keys: one line
        info = column_info[(fk["t"], fk["c"])]
        one_to_one = info["k"] in ("PRI", "UNI") and not (
            info["k"] == "PRI" and sum(1 for c in tables[fk["t"]] if c["k"] == "PRI") > 1)
        many_end = "tee" if one_to_one else "crow"
        child = "odot" + many_end                    # a parent may have no children
        parent = "teetee" if info["nul"] == "NO" else "teeodot"
        out.append('  %s -> %s [dir=both, arrowtail=%s, arrowhead=%s];'
                   % (fk["t"], fk["rt"], child, parent))
    out.append('}')
    return "\n".join(out)


def render(name, dot_source):
    path = os.path.join(HERE, name + ".dot")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(dot_source)
    for fmt, extra in (("pdf", []), ("png", ["-Gdpi=110"])):
        subprocess.run(["dot", "-T" + fmt] + extra + [path, "-o",
                       os.path.join(HERE, "%s.%s" % (name, fmt))], check=True)
    os.remove(path)
    print("wrote docs/%s.pdf and .png" % name)


if __name__ == "__main__":
    render("ER_model", conceptual_dot())
    if "--no-db" not in sys.argv:
        render("relational_schema", relational_dot())
