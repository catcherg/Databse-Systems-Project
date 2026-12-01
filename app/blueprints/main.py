"""Dashboard (Appendix H): each role sees the panels its permissions allow."""
from flask import Blueprint, g, render_template

from ..db import query, query_one
from ..security import has_perm, require
from ..services import budget_alerts

bp = Blueprint("main", __name__)


@bp.route("/")
@require()
def dashboard():
    user = g.user
    data = {}

    data["indicators"] = query_one(
        "SELECT (SELECT COUNT(*) FROM patient) AS patients, "
        "       (SELECT COUNT(*) FROM appointment WHERE DATE(start_at) = CURDATE() "
        "               AND status <> 'CANCELLED') AS appointments_today, "
        "       (SELECT COUNT(*) FROM medical_case WHERE status IN ('OPEN', 'IN_TREATMENT')) "
        "               AS active_cases, "
        "       (SELECT COALESCE(SUM(outstanding), 0) FROM v_case_financials "
        "               WHERE outstanding > 0) AS outstanding")

    if has_perm("appointment.view"):
        where, params = "DATE(a.start_at) = CURDATE()", []
        if user["specialist_id"] and not has_perm("appointment.manage"):
            where += " AND a.specialist_id = %s"          # specialists: own schedule
            params.append(user["specialist_id"])
        data["schedule"] = query("SELECT a.* FROM v_appointment a WHERE " + where +
                              " ORDER BY a.start_at", params)

    if user["specialist_id"]:
        data["my_cases"] = query(
            "SELECT c.case_id, c.case_code, c.title, c.status, c.audit_status, c.opened_date, "
            "       c.patient_id, p.patient_code, CONCAT(p.first_name, ' ', p.last_name) AS patient_name "
            "FROM medical_case c JOIN patient p ON p.patient_id = c.patient_id "
            "WHERE c.responsible_specialist_id = %s "
            "  AND (c.status IN ('OPEN', 'IN_TREATMENT') OR c.audit_status = 'REJECTED') "
            "ORDER BY c.opened_date DESC", (user["specialist_id"],))

    if has_perm("budget.view") and not user["specialist_id"]:
        data["alerts"] = budget_alerts()

    if has_perm("budget.approve"):
        data["plans_to_approve"] = query(
            "SELECT c.case_id, c.case_code, c.patient_id, f.estimated_cost, "
            "       CONCAT(p.first_name, ' ', p.last_name) AS patient_name, sp.name AS specialty_name "
            "FROM treatment_plan t "
            "JOIN medical_case c ON c.case_id = t.case_id "
            "JOIN v_case_financials f ON f.case_id = c.case_id "
            "JOIN patient p ON p.patient_id = c.patient_id "
            "JOIN specialty sp ON sp.specialty_id = c.specialty_id "
            "WHERE t.approval_status = 'PROPOSED' AND c.status IN ('OPEN', 'IN_TREATMENT') "
            "ORDER BY t.proposed_at")
        data["budgets_to_approve"] = query(
            "SELECT b.budget_id, b.patient_id, b.case_id, b.allocated_amount, c.case_code, "
            "       p.patient_code, CONCAT(p.first_name, ' ', p.last_name) AS patient_name "
            "FROM budget b JOIN patient p ON p.patient_id = b.patient_id "
            "LEFT JOIN medical_case c ON c.case_id = b.case_id "
            "WHERE b.status = 'PENDING' AND b.effective_to IS NULL ORDER BY b.created_at")

    if has_perm("finance.audit"):
        data["audit_queue"] = query(
            "SELECT c.case_id, c.case_code, c.completed_date, f.estimated_cost, f.actual_cost, "
            "       f.variance, CONCAT(p.first_name, ' ', p.last_name) AS patient_name "
            "FROM medical_case c JOIN v_case_financials f ON f.case_id = c.case_id "
            "JOIN patient p ON p.patient_id = c.patient_id "
            "WHERE c.audit_status = 'PENDING' ORDER BY c.completed_date")

    if has_perm("payment.calculate", "payment.approve"):
        data["payments"] = query_one(
            "SELECT (SELECT COUNT(*) FROM v_payment_eligible_case) AS to_calculate, "
            "       (SELECT COUNT(*) FROM specialist_payment WHERE status = 'CALCULATED') AS to_approve, "
            "       (SELECT COALESCE(SUM(amount), 0) FROM specialist_payment "
            "               WHERE status IN ('CALCULATED', 'APPROVED')) AS amount_due, "
            "       (SELECT COALESCE(SUM(amount), 0) FROM specialist_payment "
            "               WHERE status = 'PAID') AS amount_paid")

    data["my_locks"] = query(
        "SELECT l.patient_id, l.expires_at, p.patient_code, "
        "       CONCAT(p.first_name, ' ', p.last_name) AS patient_name "
        "FROM record_lock l JOIN patient p ON p.patient_id = l.patient_id "
        "WHERE l.locked_by = %s AND l.expires_at > NOW()", (user["user_id"],))

    return render_template("dashboard.html", **data)
