"""Reports (requirement 4.5 and scenario step 10): patient, appointment,
case, budget, specialist-payment and period financial reports, on screen
or as CSV."""
import csv
import io
from datetime import date, timedelta

from flask import Blueprint, Response, abort, render_template, request

from ..db import query
from ..security import has_perm, require

bp = Blueprint("reports", __name__)

FINANCE_PERMS = ("finance.view", "budget.view")

# name -> (title, description, extra permission needed (any of), uses the period filter)
REPORTS = {
    "patients": ("Patient report", "Registered patients with their cases and appointments.",
                 None, False),
    "appointments": ("Appointment report", "Appointments in a period, with reminder status.",
                     None, True),
    "cases": ("Case report", "Cases with status, estimate, actual cost and variance.",
              None, True),
    "budget": ("Budget report", "Budget against estimates, actual costs, payments and balance "
               "for every patient.", FINANCE_PERMS, False),
    "payments": ("Specialist payment report", "Specialist payments calculated in a period.",
                 ("finance.view",), True),
    "financial": ("Period financial report", "Invoiced, received and refunded amounts by "
                  "department in a period.", ("finance.view",), True),
}


def allowed(name):
    extra = REPORTS[name][2]
    return has_perm("report.view") and (extra is None or has_perm(*extra))


def patients_report(_start, _end):
    show_money = has_perm(*FINANCE_PERMS)
    columns = [("patient_code", "Patient ID", "text"), ("name", "Name", "text"),
               ("registration_date", "Registered", "date"), ("phone", "Phone", "text"),
               ("appointments", "Appointments", "int"), ("active_cases", "Active cases", "int"),
               ("completed_cases", "Completed cases", "int")]
    if show_money:
        columns += [("budget", "Budget", "money"), ("total_actual", "Actual costs", "money"),
                    ("total_outstanding", "Outstanding", "money")]
    rows = query(
        "SELECT p.patient_code, CONCAT(p.first_name, ' ', p.last_name) AS name, "
        "       p.registration_date, p.phone, "
        "  (SELECT COUNT(*) FROM appointment a WHERE a.patient_id = p.patient_id) AS appointments, "
        "  (SELECT COUNT(*) FROM medical_case c WHERE c.patient_id = p.patient_id "
        "          AND c.status IN ('OPEN', 'IN_TREATMENT')) AS active_cases, "
        "  (SELECT COUNT(*) FROM medical_case c WHERE c.patient_id = p.patient_id "
        "          AND c.status = 'COMPLETED') AS completed_cases, "
        "       f.budget, f.total_actual, f.total_outstanding "
        "FROM patient p JOIN v_patient_financials f ON f.patient_id = p.patient_id "
        "ORDER BY p.patient_code")
    return columns, rows


def appointments_report(start, end):
    columns = [("appointment_code", "Appointment", "text"), ("start_at", "Date and time", "datetime"),
               ("duration_minutes", "Minutes", "int"), ("patient_name", "Patient", "text"),
               ("specialist_name", "Specialist", "text"), ("department_name", "Department", "text"),
               ("appointment_type", "Type", "text"), ("status", "Status", "label"),
               ("reminder", "Reminder", "label")]
    rows = query(
        "SELECT a.*, COALESCE((SELECT n.status FROM notification n "
        "    WHERE n.appointment_id = a.appointment_id AND n.for_start_at = a.start_at "
        "    ORDER BY n.notification_id DESC LIMIT 1), "
        "    IF(a.reminder_method = 'NONE', 'NONE', 'NOT_SENT')) AS reminder "
        "FROM v_appointment a WHERE DATE(a.start_at) BETWEEN %s AND %s ORDER BY a.start_at",
        (start, end))
    return columns, rows


def cases_report(start, end):
    columns = [("case_code", "Case", "text"), ("patient_name", "Patient", "text"),
               ("specialty_name", "Specialty", "text"), ("specialist_name", "Specialist", "text"),
               ("status", "Status", "label"), ("opened_date", "Opened", "date"),
               ("completed_date", "Completed", "date"), ("estimated_cost", "Estimated", "money"),
               ("actual_cost", "Actual", "money"), ("variance", "Difference", "money"),
               ("audit_status", "Audit", "label")]
    rows = query(
        "SELECT c.case_code, CONCAT(p.first_name, ' ', p.last_name) AS patient_name, "
        "       sp.name AS specialty_name, u.full_name AS specialist_name, c.status, "
        "       c.opened_date, c.completed_date, f.estimated_cost, f.actual_cost, f.variance, "
        "       c.audit_status "
        "FROM medical_case c "
        "JOIN v_case_financials f ON f.case_id = c.case_id "
        "JOIN patient p ON p.patient_id = c.patient_id "
        "JOIN specialty sp ON sp.specialty_id = c.specialty_id "
        "JOIN specialist s ON s.specialist_id = c.responsible_specialist_id "
        "JOIN app_user u ON u.user_id = s.user_id "
        "WHERE c.opened_date BETWEEN %s AND %s ORDER BY c.opened_date, c.case_id", (start, end))
    return columns, rows


def budget_report(_start, _end):
    columns = [("patient_code", "Patient ID", "text"), ("name", "Patient", "text"),
               ("budget", "Budget", "money"), ("total_estimated", "Estimated", "money"),
               ("total_actual", "Actual", "money"), ("remaining_budget", "Remaining budget", "money"),
               ("total_invoiced", "Invoiced", "money"), ("total_paid", "Paid", "money"),
               ("total_outstanding", "Outstanding", "money")]
    rows = query(
        "SELECT p.patient_code, CONCAT(p.first_name, ' ', p.last_name) AS name, f.* "
        "FROM v_patient_financials f JOIN patient p ON p.patient_id = f.patient_id "
        "WHERE f.case_count > 0 OR f.budget IS NOT NULL ORDER BY p.patient_code")
    return columns, rows


def payments_report(start, end):
    columns = [("case_code", "Case", "text"), ("specialist_name", "Specialist", "text"),
               ("calculated_at", "Calculated", "datetime"), ("basis", "Basis", "text"),
               ("eligible_amount", "Eligible amount", "money"), ("amount", "Payment", "money"),
               ("status", "Status", "label"), ("approved_by_name", "Approved by", "text"),
               ("payment_reference", "Reference", "text")]
    rows = query(
        "SELECT c.case_code, u.full_name AS specialist_name, sp.calculated_at, "
        "       IF(sp.calculation_basis = 'PERCENTAGE', CONCAT(TRIM(sp.rate_percent) + 0, '%%'), "
        "          CONCAT(sp.procedure_count, ' x ', sp.fixed_fee)) AS basis, "
        "       sp.eligible_amount, sp.amount, sp.status, a.full_name AS approved_by_name, "
        "       sp.payment_reference "
        "FROM specialist_payment sp "
        "JOIN medical_case c ON c.case_id = sp.case_id "
        "JOIN specialist s ON s.specialist_id = sp.specialist_id "
        "JOIN app_user u ON u.user_id = s.user_id "
        "LEFT JOIN app_user a ON a.user_id = sp.approved_by "
        "WHERE sp.status <> 'VOID' AND DATE(sp.calculated_at) BETWEEN %s AND %s "
        "ORDER BY u.full_name, sp.calculated_at", (start, end))
    return columns, rows


def financial_report(start, end):
    columns = [("department_name", "Department", "text"), ("cases", "Cases", "int"),
               ("invoiced", "Invoiced", "money"), ("received", "Payments received", "money"),
               ("refunded", "Refunded", "money"), ("net_received", "Net received", "money")]
    rows = query(
        "SELECT d.name AS department_name, COUNT(DISTINCT t.case_id) AS cases, "
        "  SUM(IF(t.tx_type = 'INVOICE', t.amount, 0)) AS invoiced, "
        "  SUM(IF(t.tx_type = 'PAYMENT', t.amount, 0)) AS received, "
        "  SUM(IF(t.tx_type = 'REFUND',  t.amount, 0)) AS refunded, "
        "  SUM(CASE t.tx_type WHEN 'PAYMENT' THEN t.amount WHEN 'REFUND' THEN -t.amount "
        "      ELSE 0 END) AS net_received "
        "FROM financial_transaction t "
        "JOIN medical_case c ON c.case_id = t.case_id "
        "JOIN specialty sp ON sp.specialty_id = c.specialty_id "
        "JOIN department d ON d.department_id = sp.department_id "
        "WHERE t.status = 'POSTED' AND t.tx_date BETWEEN %s AND %s "
        "GROUP BY d.department_id, d.name ORDER BY d.name", (start, end))
    return columns, rows


BUILDERS = {"patients": patients_report, "appointments": appointments_report,
            "cases": cases_report, "budget": budget_report, "payments": payments_report,
            "financial": financial_report}


@bp.route("/reports")
@require("report.view")
def index():
    available = [(name, info) for name, info in REPORTS.items() if allowed(name)]
    return render_template("reports/index.html", reports=available)


@bp.route("/reports/<name>")
@require("report.view")
def show(name):
    if name not in REPORTS:
        abort(404)
    if not allowed(name):
        abort(403)
    title, description, _finance, uses_period = REPORTS[name]
    try:
        start = date.fromisoformat(request.args.get("from", ""))
    except ValueError:
        start = date.today() - timedelta(days=90)
    try:
        end = date.fromisoformat(request.args.get("to", ""))
    except ValueError:
        end = date.today() + timedelta(days=30)
    columns, rows = BUILDERS[name](start, end)

    totals = {}
    for key, _label, kind in columns:
        if kind == "money":
            totals[key] = sum((row[key] or 0) for row in rows)

    if request.args.get("format") == "csv":
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow([label for _key, label, _kind in columns])
        for row in rows:
            writer.writerow(["" if row[key] is None else row[key] for key, _l, _k in columns])
        if totals:
            writer.writerow(["TOTAL" if index == 0 else totals.get(key, "")
                             for index, (key, _l, _k) in enumerate(columns)])
        return Response(buffer.getvalue(), mimetype="text/csv", headers={
            "Content-Disposition": "attachment; filename=%s_report_%s.csv" % (name, date.today())})

    return render_template("reports/show.html", name=name, title=title, description=description,
                           columns=columns, rows=rows, totals=totals, uses_period=uses_period,
                           start=start, end=end)
