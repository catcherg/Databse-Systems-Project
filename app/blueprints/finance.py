"""Budgets, approvals, the case ledger, cost audit and specialist payments
(requirements 4.4 and 4.5).

Budget, invoice and payment are three different things here:
  budget   - how much the patient has allocated / the center has approved
  invoice  - what the patient is charged        (financial_transaction)
  payment  - what the patient has actually paid (financial_transaction)
Totals are never stored; they come from the views v_case_financials and
v_patient_financials.
"""
from datetime import date

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from ..db import commit, execute, query, query_one
from ..security import has_perm, require
from ..services import (FormError, audit, budget_alerts, case_access, form_choice, form_date,
                        form_int, form_money, form_text, get_case)

bp = Blueprint("finance", __name__)

METHODS = ("CASH", "CARD", "TRANSFER", "INSURANCE")


def back(case_id, anchor=""):
    return redirect(url_for("finance.case", case_id=case_id) + anchor)


# --------------------------------------------------------------- overview

@bp.route("/finance")
@require("finance.view", "budget.approve")
def index():
    balances = query(
        "SELECT f.case_id, f.case_code, f.status, f.audit_status, f.estimated_cost, f.actual_cost, "
        "       f.invoiced, f.paid, f.outstanding, f.patient_id, p.patient_code, "
        "       CONCAT(p.first_name, ' ', p.last_name) AS patient_name, sp.name AS specialty_name "
        "FROM v_case_financials f "
        "JOIN patient p ON p.patient_id = f.patient_id "
        "JOIN specialty sp ON sp.specialty_id = f.specialty_id "
        "ORDER BY (f.outstanding > 0) DESC, f.case_id DESC")
    recent = query(
        "SELECT t.*, c.case_code, u.full_name AS recorded_by_name "
        "FROM financial_transaction t JOIN medical_case c ON c.case_id = t.case_id "
        "JOIN app_user u ON u.user_id = t.recorded_by "
        "ORDER BY t.transaction_id DESC LIMIT 12") if has_perm("finance.view") else []
    totals = query_one(
        "SELECT COALESCE(SUM(invoiced), 0) AS invoiced, COALESCE(SUM(paid), 0) AS paid, "
        "       COALESCE(SUM(IF(outstanding > 0, outstanding, 0)), 0) AS outstanding, "
        "       COALESCE(SUM(actual_cost), 0) AS actual_cost FROM v_case_financials")
    return render_template("finance/index.html", balances=balances, recent=recent, totals=totals,
                           alerts=budget_alerts())


# ---------------------------------------------------- case financial page

@bp.route("/finance/cases/<int:case_id>")
@require("patient.view")
def case(case_id):
    record = get_case(case_id)
    if record is None:
        abort(404)
    access = case_access(record)
    if not access["finance"]:
        abort(403)

    plan = query_one(
        "SELECT t.*, u.full_name AS decided_by_name FROM treatment_plan t "
        "LEFT JOIN app_user u ON u.user_id = t.decided_by WHERE t.case_id = %s", (case_id,))
    items = query("SELECT * FROM treatment_plan_item WHERE plan_id = %s ORDER BY item_id",
                  (plan["plan_id"],)) if plan else []
    # procedure names and costs only: progress notes are clinical
    sessions = query("SELECT session_id, session_date, procedure_performed, actual_cost "
                     "FROM treatment_session WHERE case_id = %s ORDER BY session_date, session_id",
                     (case_id,))
    money = query_one("SELECT * FROM v_case_financials WHERE case_id = %s", (case_id,))
    budgets = query(
        "SELECT b.*, c.full_name AS created_by_name, d.full_name AS decided_by_name "
        "FROM budget b JOIN app_user c ON c.user_id = b.created_by "
        "LEFT JOIN app_user d ON d.user_id = b.decided_by "
        "WHERE b.case_id = %s ORDER BY b.budget_id DESC", (case_id,))
    transactions = query(
        "SELECT t.*, u.full_name AS recorded_by_name, v.full_name AS voided_by_name "
        "FROM financial_transaction t JOIN app_user u ON u.user_id = t.recorded_by "
        "LEFT JOIN app_user v ON v.user_id = t.voided_by "
        "WHERE t.case_id = %s ORDER BY t.tx_date, t.transaction_id", (case_id,))
    payments = query(
        "SELECT sp.*, r.name AS rule_name, c.full_name AS calculated_by_name, "
        "       a.full_name AS approved_by_name "
        "FROM specialist_payment sp JOIN payment_rule r ON r.rule_id = sp.rule_id "
        "JOIN app_user c ON c.user_id = sp.calculated_by "
        "LEFT JOIN app_user a ON a.user_id = sp.approved_by "
        "WHERE sp.case_id = %s ORDER BY sp.payment_id DESC", (case_id,))
    history = query(
        "SELECT a.*, u.full_name AS user_name FROM audit_log a "
        "LEFT JOIN app_user u ON u.user_id = a.user_id "
        "WHERE a.case_id = %s AND a.entity IN ('ESTIMATE', 'ACTUAL_COST', 'BUDGET', "
        "      'TREATMENT_PLAN', 'CASE', 'TRANSACTION', 'SPECIALIST_PAYMENT') "
        "ORDER BY a.audit_id DESC LIMIT 200", (case_id,))
    auditor = query_one("SELECT full_name FROM app_user WHERE user_id = %s",
                        (record["audited_by"],)) if record["audited_by"] else None
    patient_money = query_one("SELECT * FROM v_patient_financials WHERE patient_id = %s",
                              (record["patient_id"],))
    return render_template(
        "finance/case.html", case=record, access=access, plan=plan, items=items,
        sessions=sessions, money=money, budgets=budgets,
        budget=budgets[0] if budgets and budgets[0]["effective_to"] is None else None,
        transactions=transactions, payments=payments, history=history, auditor=auditor,
        patient_money=patient_money, methods=METHODS,
        alerts=budget_alerts(case_id=case_id)
               + [a for a in budget_alerts(patient_id=record["patient_id"]) if a["case_id"] is None])


# ------------------------------------------------- approvals and budgets

@bp.route("/finance/cases/<int:case_id>/plan-decision", methods=["POST"])
@require("budget.approve")
def plan_decision(case_id):
    decision = form_choice("decision", "Decision", ("APPROVED", "REJECTED"))
    notes = form_text("decision_notes", "Notes", required=(decision == "REJECTED"))
    plan = query_one("SELECT plan_id, approval_status FROM treatment_plan WHERE case_id = %s "
                     "FOR UPDATE", (case_id,))
    if plan is None:
        abort(404)
    if plan["approval_status"] != "PROPOSED":
        raise FormError("Only a proposed plan can be approved or rejected.")
    execute("UPDATE treatment_plan SET approval_status = %s, decided_by = %s, decided_at = NOW(), "
            "decision_notes = %s WHERE plan_id = %s",
            (decision, g.user["user_id"], notes, plan["plan_id"]))
    commit()
    flash("Treatment plan %s." % decision.lower(), "success")
    return back(case_id)


@bp.route("/budgets/set", methods=["POST"])
@require("budget.manage")
def set_budget():
    patient_id = form_int("patient_id", "Patient")
    case_id = form_int("case_id", "Case", required=False)
    amount = form_money("allocated_amount", "Budget")
    notes = form_text("notes", "Notes", required=False)
    if case_id:
        record = get_case(case_id)
        if record is None or record["patient_id"] != patient_id:
            abort(404)
    elif not query_one("SELECT 1 AS x FROM patient WHERE patient_id = %s", (patient_id,)):
        abort(404)

    # Budgets are versioned: close the current row, insert the new one.
    execute("UPDATE budget SET effective_to = CURDATE() "
            "WHERE patient_id = %s AND case_id <=> %s AND effective_to IS NULL",
            (patient_id, case_id))
    execute("INSERT INTO budget (patient_id, case_id, allocated_amount, notes, created_by) "
            "VALUES (%s, %s, %s, %s, %s)", (patient_id, case_id, amount, notes, g.user["user_id"]))
    commit()
    flash("Budget recorded. It is pending approval.", "success")
    for alert in budget_alerts(patient_id=patient_id):
        flash("Budget warning - " + alert["message"], "warning")
    if case_id:
        return back(case_id, "#budget")
    return redirect(url_for("patients.view", patient_id=patient_id) + "#finance")


@bp.route("/budgets/<int:budget_id>/decide", methods=["POST"])
@require("budget.approve")
def decide_budget(budget_id):
    budget = query_one("SELECT * FROM budget WHERE budget_id = %s FOR UPDATE", (budget_id,))
    if budget is None:
        abort(404)
    if budget["status"] != "PENDING" or budget["effective_to"] is not None:
        raise FormError("This budget has already been decided or replaced.")
    decision = form_choice("decision", "Decision", ("APPROVED", "REJECTED"))
    if decision == "APPROVED":
        approved = form_money("approved_amount", "Approved amount")
        if approved > budget["allocated_amount"]:
            raise FormError("The approved amount cannot be higher than the allocated budget (%s)."
                            % "€{:,.2f}".format(budget["allocated_amount"]))
        execute("UPDATE budget SET status = 'APPROVED', approved_amount = %s, decided_by = %s, "
                "decided_at = NOW() WHERE budget_id = %s", (approved, g.user["user_id"], budget_id))
    else:
        execute("UPDATE budget SET status = 'REJECTED', decided_by = %s, decided_at = NOW() "
                "WHERE budget_id = %s", (g.user["user_id"], budget_id))
    commit()
    flash("Budget %s." % decision.lower(), "success")
    for alert in budget_alerts(patient_id=budget["patient_id"]):
        flash("Budget warning - " + alert["message"], "warning")
    if budget["case_id"]:
        return back(budget["case_id"], "#budget")
    return redirect(url_for("patients.view", patient_id=budget["patient_id"]) + "#finance")


# ------------------------------------------------- invoices and payments

@bp.route("/finance/cases/<int:case_id>/transactions", methods=["POST"])
@require("finance.record")
def add_transaction(case_id):
    # lock the case row: two cashiers recording against the same case are
    # serialised, so the limit checks below see each other's rows
    if not query_one("SELECT case_id FROM medical_case WHERE case_id = %s FOR UPDATE", (case_id,)):
        abort(404)
    tx_type = form_choice("tx_type", "Type", ("INVOICE", "PAYMENT", "REFUND"))
    amount = form_money("amount", "Amount", allow_zero=False)
    tx_date = form_date("tx_date", "Date", not_future=True)
    method = None if tx_type == "INVOICE" else form_choice("method", "Method", METHODS)
    notes = form_text("notes", "Notes", required=False)

    money = query_one("SELECT * FROM v_case_financials WHERE case_id = %s", (case_id,))
    if tx_type == "INVOICE" and money["invoiced"] + amount > money["actual_cost"]:
        raise FormError("Cannot invoice more than the actual cost. Still to invoice: %s."
                        % "€{:,.2f}".format(money["actual_cost"] - money["invoiced"]))
    if tx_type == "REFUND" and amount > money["paid"]:
        raise FormError("Cannot refund more than the patient has paid (%s)."
                        % "€{:,.2f}".format(money["paid"]))

    tx_id = execute(
        "INSERT INTO financial_transaction (case_id, tx_type, amount, tx_date, method, notes, "
        "recorded_by) VALUES (%s, %s, %s, %s, %s, %s, %s)",
        (case_id, tx_type, amount, tx_date, method, notes, g.user["user_id"]))
    reference = query_one("SELECT reference FROM financial_transaction WHERE transaction_id = %s",
                          (tx_id,))["reference"]
    commit()
    flash("%s %s recorded." % (tx_type.capitalize(), reference), "success")
    if tx_type == "PAYMENT" and money["paid"] + amount > money["invoiced"]:
        flash("The patient has now paid more than has been invoiced; the difference is held "
              "as credit on the case.", "info")
    return back(case_id, "#ledger")


@bp.route("/transactions/<int:transaction_id>/void", methods=["POST"])
@require("finance.record")
def void_transaction(transaction_id):
    row = query_one("SELECT * FROM financial_transaction WHERE transaction_id = %s FOR UPDATE",
                    (transaction_id,))
    if row is None:
        abort(404)
    if row["status"] == "VOID":
        raise FormError("This transaction is already void.")
    reason = form_text("void_reason", "Reason")
    execute("UPDATE financial_transaction SET status = 'VOID', voided_by = %s, voided_at = NOW(), "
            "void_reason = %s WHERE transaction_id = %s",
            (g.user["user_id"], reason, transaction_id))
    commit()
    flash("%s voided. It stays in the ledger for traceability." % row["reference"], "success")
    return back(row["case_id"], "#ledger")


# -------------------------------------------------------------- cost audit

@bp.route("/finance/cases/<int:case_id>/audit", methods=["POST"])
@require("finance.audit")
def audit_case(case_id):
    record = query_one("SELECT * FROM medical_case WHERE case_id = %s FOR UPDATE", (case_id,))
    if record is None:
        abort(404)
    if record["audit_status"] != "PENDING":
        raise FormError("This case is not waiting for an audit.")
    decision = form_choice("decision", "Decision", ("APPROVED", "REJECTED"))
    money = query_one("SELECT * FROM v_case_financials WHERE case_id = %s", (case_id,))

    if decision == "REJECTED":
        notes = form_text("audit_notes", "Audit notes", max_len=500)
        execute("UPDATE medical_case SET audit_status = 'REJECTED', audited_by = %s, "
                "audited_at = NOW(), audit_notes = %s WHERE case_id = %s",
                (g.user["user_id"], notes, case_id))
        commit()
        flash("Audit rejected. The specialist can reopen the case and correct it.", "success")
        return back(case_id, "#audit")

    approved = form_money("approved_amount", "Approved amount")
    notes = form_text("audit_notes", "Audit notes", required=(approved != money["actual_cost"]),
                      max_len=500)
    if approved > money["actual_cost"]:
        raise FormError("The approved amount cannot be higher than the actual cost (%s)."
                        % "€{:,.2f}".format(money["actual_cost"]))
    if approved < money["invoiced"]:
        raise FormError("The approved amount cannot be lower than what is already invoiced (%s)."
                        % "€{:,.2f}".format(money["invoiced"]))
    execute("UPDATE medical_case SET audit_status = 'APPROVED', approved_amount = %s, "
            "audited_by = %s, audited_at = NOW(), audit_notes = %s WHERE case_id = %s",
            (approved, g.user["user_id"], notes, case_id))
    to_invoice = approved - money["invoiced"]
    if to_invoice > 0:
        execute("INSERT INTO financial_transaction (case_id, tx_type, amount, notes, recorded_by) "
                "VALUES (%s, 'INVOICE', %s, 'Issued on audit approval', %s)",
                (case_id, to_invoice, g.user["user_id"]))
    commit()
    flash("Audit approved for %s. %s" % (
        "€{:,.2f}".format(approved),
        "An invoice for %s was issued." % "€{:,.2f}".format(to_invoice) if to_invoice > 0 else ""),
        "success")
    return back(case_id, "#audit")


# ---------------------------------------------------- specialist payments

@bp.route("/finance/payments")
@require("payment.calculate", "payment.approve", "finance.view")
def payments():
    try:
        date_from = date.fromisoformat(request.args.get("from", ""))
    except ValueError:
        date_from = None
    try:
        date_to = date.fromisoformat(request.args.get("to", ""))
    except ValueError:
        date_to = None
    where, params = ["1 = 1"], []
    if date_from:
        where.append("DATE(sp.calculated_at) >= %s")
        params.append(date_from)
    if date_to:
        where.append("DATE(sp.calculated_at) <= %s")
        params.append(date_to)
    status = request.args.get("status", "")
    if status in ("CALCULATED", "APPROVED", "PAID", "VOID"):
        where.append("sp.status = %s")
        params.append(status)

    eligible = query(
        "SELECT e.*, u.full_name AS specialist_name, r.name AS rule_name, r.rule_type, "
        "       r.rate_percent, r.fixed_fee, CONCAT(p.first_name, ' ', p.last_name) AS patient_name "
        "FROM v_payment_eligible_case e "
        "JOIN specialist s ON s.specialist_id = e.specialist_id "
        "JOIN app_user u ON u.user_id = s.user_id "
        "JOIN payment_rule r ON r.rule_id = s.payment_rule_id "
        "JOIN patient p ON p.patient_id = e.patient_id ORDER BY e.case_code")
    rows = query(
        "SELECT sp.*, c.case_code, u.full_name AS specialist_name, a.full_name AS approved_by_name, "
        "       cu.full_name AS calculated_by_name "
        "FROM specialist_payment sp "
        "JOIN medical_case c ON c.case_id = sp.case_id "
        "JOIN specialist s ON s.specialist_id = sp.specialist_id "
        "JOIN app_user u ON u.user_id = s.user_id "
        "JOIN app_user cu ON cu.user_id = sp.calculated_by "
        "LEFT JOIN app_user a ON a.user_id = sp.approved_by "
        "WHERE " + " AND ".join(where) + " ORDER BY sp.payment_id DESC", params)
    live = [r for r in rows if r["status"] != "VOID"]
    totals = {"eligible": sum(r["eligible_amount"] for r in live),
              "amount": sum(r["amount"] for r in live)}
    by_specialist = {}
    for row in live:
        entry = by_specialist.setdefault(row["specialist_name"], {"cases": 0, "amount": 0, "paid": 0})
        entry["cases"] += 1
        entry["amount"] += row["amount"]
        if row["status"] == "PAID":
            entry["paid"] += row["amount"]
    return render_template("finance/payments.html", eligible=eligible, payments=rows,
                           totals=totals, by_specialist=by_specialist, status=status,
                           date_from=date_from, date_to=date_to)


@bp.route("/finance/payments/calculate", methods=["POST"])
@require("payment.calculate")
def calculate_payment():
    """The calculation itself lives in the stored procedure, so the rule
    'completed AND approved cases only' holds for every client of the DB."""
    case_id = form_int("case_id", "Case", required=False)
    if case_id:
        case_ids = [case_id]
    else:
        case_ids = [row["case_id"] for row in query("SELECT case_id FROM v_payment_eligible_case")]
        if not case_ids:
            raise FormError("There are no eligible cases to calculate.")
    for one in case_ids:
        execute("CALL sp_calculate_specialist_payment(%s, %s)", (one, g.user["user_id"]))
    commit()
    flash("Specialist payment calculated for %d case(s)." % len(case_ids), "success")
    return redirect(request.referrer or url_for("finance.payments"))


def load_payment(payment_id):
    row = query_one("SELECT * FROM specialist_payment WHERE payment_id = %s FOR UPDATE",
                    (payment_id,))
    if row is None:
        abort(404)
    return row


@bp.route("/finance/payments/<int:payment_id>/approve", methods=["POST"])
@require("payment.approve")
def approve_payment(payment_id):
    row = load_payment(payment_id)
    if row["status"] != "CALCULATED":
        raise FormError("Only a calculated payment can be approved.")
    execute("UPDATE specialist_payment SET status = 'APPROVED', approved_by = %s, "
            "approved_at = NOW() WHERE payment_id = %s", (g.user["user_id"], payment_id))
    commit()
    flash("Payment approved.", "success")
    return redirect(request.referrer or url_for("finance.payments"))


@bp.route("/finance/payments/<int:payment_id>/pay", methods=["POST"])
@require("payment.approve")
def pay_payment(payment_id):
    row = load_payment(payment_id)
    if row["status"] != "APPROVED":
        raise FormError("A payment must be approved before it can be marked as paid.")
    reference = form_text("payment_reference", "Payment reference", max_len=60)
    execute("UPDATE specialist_payment SET status = 'PAID', payment_reference = %s, "
            "paid_at = NOW() WHERE payment_id = %s", (reference, payment_id))
    commit()
    flash("Payment recorded as paid (reference %s)." % reference, "success")
    return redirect(request.referrer or url_for("finance.payments"))


@bp.route("/finance/payments/<int:payment_id>/void", methods=["POST"])
@require("payment.approve")
def void_payment(payment_id):
    row = load_payment(payment_id)
    if row["status"] not in ("CALCULATED", "APPROVED"):
        raise FormError("A paid or void payment cannot be voided.")
    execute("UPDATE specialist_payment SET status = 'VOID' WHERE payment_id = %s", (payment_id,))
    commit()
    flash("Payment voided. The case can be calculated again.", "success")
    return redirect(request.referrer or url_for("finance.payments"))


# ------------------------------------------------------------ payment rules

@bp.route("/finance/rules")
@require("payment.rules")
def rules():
    rule_rows = query(
        "SELECT r.*, (SELECT COUNT(*) FROM specialist s WHERE s.payment_rule_id = r.rule_id) "
        "       AS specialists FROM payment_rule r ORDER BY r.rule_id")
    specialist_rows = query(
        "SELECT s.specialist_id, s.payment_rule_id, u.full_name, sp.name AS specialty_name "
        "FROM specialist s JOIN app_user u ON u.user_id = s.user_id "
        "JOIN specialty sp ON sp.specialty_id = s.specialty_id ORDER BY u.full_name")
    return render_template("finance/rules.html", rules=rule_rows, specialists=specialist_rows)


def read_rule():
    name = form_text("name", "Rule name", max_len=80)
    rule_type = form_choice("rule_type", "Rule type", ("PERCENTAGE", "FIXED_PER_PROCEDURE"))
    if rule_type == "PERCENTAGE":
        rate = form_money("value", "Rate (%)")
        if rate > 100:
            raise FormError("A percentage rate cannot be above 100.")
        return name, rule_type, rate, None
    return name, rule_type, None, form_money("value", "Fee per session")


@bp.route("/finance/rules/add", methods=["POST"])
@require("payment.rules")
def add_rule():
    name, rule_type, rate, fee = read_rule()
    rule_id = execute("INSERT INTO payment_rule (name, rule_type, rate_percent, fixed_fee) "
                      "VALUES (%s, %s, %s, %s)", (name, rule_type, rate, fee))
    audit("PAYMENT_RULE", rule_id, "CREATE",
          new={"name": name, "type": rule_type, "rate_percent": rate, "fixed_fee": fee})
    commit()
    flash("Payment rule added.", "success")
    return redirect(url_for("finance.rules"))


@bp.route("/finance/rules/<int:rule_id>/update", methods=["POST"])
@require("payment.rules")
def update_rule(rule_id):
    old = query_one("SELECT * FROM payment_rule WHERE rule_id = %s FOR UPDATE", (rule_id,))
    if old is None:
        abort(404)
    name, rule_type, rate, fee = read_rule()
    active = 1 if request.form.get("is_active") else 0
    if not active and query_one("SELECT 1 AS x FROM specialist WHERE payment_rule_id = %s LIMIT 1",
                                (rule_id,)):
        raise FormError("This rule is assigned to specialists and cannot be deactivated.")
    execute("UPDATE payment_rule SET name = %s, rule_type = %s, rate_percent = %s, fixed_fee = %s, "
            "is_active = %s WHERE rule_id = %s", (name, rule_type, rate, fee, active, rule_id))
    audit("PAYMENT_RULE", rule_id, "UPDATE",
          old={"name": old["name"], "type": old["rule_type"], "rate_percent": old["rate_percent"],
               "fixed_fee": old["fixed_fee"], "is_active": old["is_active"]},
          new={"name": name, "type": rule_type, "rate_percent": rate, "fixed_fee": fee,
               "is_active": active})
    commit()
    flash("Payment rule saved. Payments already calculated keep their original figures.",
          "success")
    return redirect(url_for("finance.rules"))


@bp.route("/finance/rules/assign", methods=["POST"])
@require("payment.rules")
def assign_rule():
    specialist_id = form_int("specialist_id", "Specialist")
    rule_id = form_int("rule_id", "Rule")
    old = query_one("SELECT payment_rule_id FROM specialist WHERE specialist_id = %s FOR UPDATE",
                    (specialist_id,))
    if old is None or not query_one("SELECT 1 AS x FROM payment_rule WHERE rule_id = %s "
                                    "AND is_active", (rule_id,)):
        raise FormError("Choose an active rule.")
    execute("UPDATE specialist SET payment_rule_id = %s WHERE specialist_id = %s",
            (rule_id, specialist_id))
    audit("SPECIALIST", specialist_id, "PAYMENT_RULE",
          old={"rule_id": old["payment_rule_id"]}, new={"rule_id": rule_id})
    commit()
    flash("Payment rule assigned.", "success")
    return redirect(url_for("finance.rules"))
