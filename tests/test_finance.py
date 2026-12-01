"""Financial calculations, budgets, audit trail (requirements 4.4, 4.5)."""
from decimal import Decimal

import pymysql
import pytest

D = Decimal


def test_patient_summary_matches_appendix_e(db):
    row = db("SELECT * FROM v_patient_financials WHERE patient_id = 1")[0]
    assert row["budget"] == D("500.00")
    assert row["total_estimated"] == D("340.00")
    assert row["total_actual"] == D("300.00")
    assert row["remaining_budget"] == D("200.00")
    assert row["total_paid"] == D("250.00")
    assert row["total_outstanding"] == D("50.00")


def test_case_level_detail_is_preserved(db):
    rows = {r["case_code"]: r for r in db("SELECT * FROM v_case_financials WHERE patient_id = 1")}
    assert (rows["DEN-001"]["estimated_cost"], rows["DEN-001"]["actual_cost"]) == (D("200.00"), D("180.00"))
    assert (rows["POD-001"]["estimated_cost"], rows["POD-001"]["actual_cost"]) == (D("140.00"), D("120.00"))
    assert rows["DEN-001"]["variance"] == D("-20.00")
    assert rows["POD-001"]["outstanding"] == D("50.00")


def test_specialist_payments_match_appendix_f(db):
    rows = {r["case_code"]: r for r in db(
        "SELECT c.case_code, sp.* FROM specialist_payment sp JOIN medical_case c USING (case_id)")}
    assert rows["DEN-001"]["amount"] == D("108.00") and rows["DEN-001"]["rate_percent"] == D("60.00")
    assert rows["POD-001"]["amount"] == D("72.00")


def test_payment_refused_for_case_in_treatment(db):
    with pytest.raises(pymysql.err.OperationalError) as error:
        db("CALL sp_calculate_specialist_payment(3, 6)")        # DEN-002, in treatment
    assert "completed and approved" in str(error.value)


def test_payment_refused_for_completed_but_unapproved_case(db, browser):
    with pytest.raises(pymysql.err.OperationalError):
        db("CALL sp_calculate_specialist_payment(4, 6)")        # PHY-001, audit pending
    page = browser("finance").text("/finance/payments")
    assert "PHY-001" not in page                                 # not offered either


def test_duplicate_payment_refused(db):
    with pytest.raises(pymysql.err.OperationalError) as error:
        db("CALL sp_calculate_specialist_payment(1, 6)")
    assert "already has a specialist payment" in str(error.value)


def test_audit_approval_invoices_and_enables_fixed_fee_payment(browser, db):
    """PHY-001: 4 sessions, actual 180. Dr. Garcia is on 35.00 per session."""
    finance = browser("finance")
    page = finance.post("/finance/cases/4/audit", {
        "decision": "APPROVED", "approved_amount": "180.00", "audit_notes": ""}).get_data(as_text=True)
    assert "Audit approved" in page
    case = db("SELECT audit_status, approved_amount, audited_by FROM medical_case WHERE case_id = 4")[0]
    assert case == {"audit_status": "APPROVED", "approved_amount": D("180.00"), "audited_by": 6}
    invoice = db("SELECT amount FROM financial_transaction WHERE case_id = 4 AND tx_type = 'INVOICE'")
    assert [r["amount"] for r in invoice] == [D("180.00")]

    finance.post("/finance/payments/calculate", {"case_id": "4"})
    payment = db("SELECT * FROM specialist_payment WHERE case_id = 4")[0]
    assert payment["calculation_basis"] == "FIXED_PER_PROCEDURE"
    assert payment["procedure_count"] == 4 and payment["amount"] == D("140.00")
    assert payment["status"] == "CALCULATED" and payment["calculated_by"] == 6


def test_payment_approval_and_reference(browser, db):
    finance = browser("finance")
    payment_id = db("SELECT payment_id FROM specialist_payment WHERE case_id = 4")[0]["payment_id"]
    # cannot be paid before it is approved
    page = finance.post("/finance/payments/%d/pay" % payment_id,
                        {"payment_reference": "TRF-1"}).get_data(as_text=True)
    assert "must be approved" in page
    finance.post("/finance/payments/%d/approve" % payment_id)
    finance.post("/finance/payments/%d/pay" % payment_id, {"payment_reference": "TRF-2026-0099"})
    row = db("SELECT status, approved_by, payment_reference FROM specialist_payment "
             "WHERE payment_id = %s", (payment_id,))[0]
    assert row == {"status": "PAID", "approved_by": 6, "payment_reference": "TRF-2026-0099"}


def test_rule_change_does_not_rewrite_history(browser, db):
    finance = browser("finance")
    finance.post("/finance/rules/1/update", {"name": "Standard: 50% of eligible case amount",
                                             "rule_type": "PERCENTAGE", "value": "50", "is_active": "1"})
    assert db("SELECT rate_percent FROM payment_rule WHERE rule_id = 1")[0]["rate_percent"] == D("50.00")
    old = db("SELECT rate_percent, amount FROM specialist_payment WHERE case_id = 1")[0]
    assert old == {"rate_percent": D("60.00"), "amount": D("108.00")}
    # a recalculation uses the new rate: void, then calculate again -> 50% of 180
    payment_id = db("SELECT payment_id FROM specialist_payment WHERE case_id = 1")[0]["payment_id"]
    finance.post("/finance/payments/%d/void" % payment_id)
    finance.post("/finance/payments/calculate", {"case_id": "1"})
    rows = db("SELECT status, amount FROM specialist_payment WHERE case_id = 1 ORDER BY payment_id")
    assert rows == [{"status": "VOID", "amount": D("108.00")},
                    {"status": "CALCULATED", "amount": D("90.00")}]


def test_invalid_financial_values_are_rejected_by_constraints(db):
    with pytest.raises(pymysql.err.OperationalError):           # CHECK amount > 0
        db("INSERT INTO financial_transaction (case_id, tx_type, amount, method, recorded_by) "
           "VALUES (3, 'PAYMENT', -5, 'CASH', 6)")
    with pytest.raises(pymysql.err.OperationalError):           # CHECK estimated_cost >= 0
        db("INSERT INTO treatment_plan_item (plan_id, procedure_name, estimated_cost) "
           "VALUES (3, 'Bad', -1)")
    with pytest.raises(pymysql.err.OperationalError):           # approved <= allocated
        db("UPDATE budget SET approved_amount = 9999 WHERE patient_id = 1 AND case_id IS NULL")
    with pytest.raises(pymysql.err.OperationalError):           # rate between 0 and 100
        db("INSERT INTO payment_rule (name, rule_type, rate_percent) VALUES ('x', 'PERCENTAGE', 140)")


def test_invalid_amounts_are_rejected_by_the_form(browser, db):
    finance = browser("finance")
    before = db("SELECT COUNT(*) AS n FROM financial_transaction")[0]["n"]
    for amount in ("-10", "0", "abc", "12.345"):
        finance.post("/finance/cases/3/transactions", {
            "tx_type": "PAYMENT", "amount": amount, "tx_date": "2026-01-01", "method": "CASH"})
    assert db("SELECT COUNT(*) AS n FROM financial_transaction")[0]["n"] == before


def test_cannot_invoice_more_than_actual_cost(browser):
    page = browser("finance").post("/finance/cases/3/transactions", {
        "tx_type": "INVOICE", "amount": "500", "tx_date": "2026-01-01"}).get_data(as_text=True)
    assert "Cannot invoice more than the actual cost" in page


def test_void_keeps_the_row_and_updates_the_balance(browser, db):
    finance = browser("finance")
    tx = db("SELECT transaction_id FROM financial_transaction WHERE case_id = 2 AND tx_type = 'PAYMENT'")[0]
    finance.post("/transactions/%d/void" % tx["transaction_id"], {"void_reason": "Entered twice"})
    row = db("SELECT status, voided_by, void_reason FROM financial_transaction "
             "WHERE transaction_id = %s", (tx["transaction_id"],))[0]
    assert row == {"status": "VOID", "voided_by": 6, "void_reason": "Entered twice"}
    assert db("SELECT outstanding FROM v_case_financials WHERE case_id = 2")[0]["outstanding"] == D("120.00")


def test_transactions_cannot_be_deleted_or_edited(db):
    with pytest.raises(pymysql.err.OperationalError) as error:
        db("DELETE FROM financial_transaction WHERE case_id = 1")
    assert "cannot be deleted" in str(error.value)
    with pytest.raises(pymysql.err.OperationalError):
        db("UPDATE financial_transaction SET amount = 1 WHERE case_id = 1")


def test_costs_are_frozen_after_completion(db):
    with pytest.raises(pymysql.err.OperationalError) as error:
        db("INSERT INTO treatment_session (case_id, session_date, procedure_performed, actual_cost, "
           "performed_by) VALUES (1, CURDATE(), 'Late extra', 500, 1)")
    assert "completed or cancelled case" in str(error.value)
    with pytest.raises(pymysql.err.OperationalError):
        db("UPDATE treatment_plan_item SET estimated_cost = 1 WHERE plan_id = 1")


def test_estimate_change_is_audited_with_old_and_new_value(browser, db):
    brown = browser("brown")
    brown.post("/patients/2/lock")
    item = db("SELECT item_id FROM treatment_plan_item WHERE plan_id = 3 AND procedure_name = 'Ceramic crown'")[0]
    page = brown.post("/plan-items/%d/update" % item["item_id"], {
        "procedure_name": "Ceramic crown", "sessions_planned": "1",
        "estimated_cost": "260.00"}).get_data(as_text=True)
    assert "Estimate updated" in page
    assert "exceeds the case budget" in page                    # 350 > approved 300
    log = db("SELECT * FROM audit_log WHERE entity = 'ESTIMATE' AND entity_id = %s "
             "AND action = 'UPDATE'", (item["item_id"],))[-1]
    assert log["user_id"] == 3 and log["case_id"] == 3
    assert '"estimated_cost": 230.00' in log["old_value"]
    assert '"estimated_cost": 260.00' in log["new_value"]
    # changing an approved plan sends it back for approval
    assert db("SELECT approval_status FROM treatment_plan WHERE plan_id = 3")[0]["approval_status"] == "PROPOSED"
    brown.post("/patients/2/unlock")


def test_audit_log_is_append_only(db):
    with pytest.raises(pymysql.err.OperationalError):
        db("UPDATE audit_log SET action = 'x' LIMIT 1")
    with pytest.raises(pymysql.err.OperationalError):
        db("DELETE FROM audit_log LIMIT 1")


def test_budget_alerts(browser):
    page = browser("finance").text("/finance")
    assert "DEN-002: estimate" in page and "exceeds the case budget" in page
    assert "PAT-0003: total estimates €220.00 exceed the patient budget €150.00" in page


def test_budget_change_keeps_history_and_one_current_row(browser, db):
    reception = browser("reception")
    reception.post("/budgets/set", {"patient_id": "3", "allocated_amount": "300", "notes": "Raised"})
    rows = db("SELECT allocated_amount, status, effective_to FROM budget "
              "WHERE patient_id = 3 AND case_id IS NULL ORDER BY budget_id")
    assert len(rows) == 2
    assert rows[0]["allocated_amount"] == D("150.00") and rows[0]["effective_to"] is not None
    assert rows[1]["allocated_amount"] == D("300.00") and rows[1]["effective_to"] is None
    with pytest.raises(pymysql.err.IntegrityError):             # a second current budget
        db("INSERT INTO budget (patient_id, allocated_amount, created_by) VALUES (3, 10, 2)")
    budget_id = db("SELECT budget_id FROM budget WHERE patient_id = 3 AND effective_to IS NULL")[0]["budget_id"]
    page = browser("finance").post("/budgets/%d/decide" % budget_id, {
        "decision": "APPROVED", "approved_amount": "400"}).get_data(as_text=True)
    assert "cannot be higher than the allocated budget" in page
    browser("finance").post("/budgets/%d/decide" % budget_id,
                            {"decision": "APPROVED", "approved_amount": "300"})
    assert db("SELECT status, decided_by FROM budget WHERE budget_id = %s", (budget_id,))[0] == \
        {"status": "APPROVED", "decided_by": 6}
