"""Patient record locking (requirement 4.6).

Rules implemented here
  * Only one user can hold the editing lock of a patient record.
    The lock is a row in record_lock whose PRIMARY KEY is patient_id, so
    the database itself refuses a second lock for the same patient.
  * The lock is a lease: it carries an expiry time. Every save renews it;
    an abandoned lock simply runs out (lock_timeout_minutes setting).
  * Every write to the patient record calls require_lock() inside the same
    transaction as the write. The check is done on the server and in the
    database, never only in the browser.
  * Other users may still VIEW the record read-only while it is locked.
"""
from flask import g

from .db import execute, execute_count, query, query_one
from .services import audit, get_int_setting


class LockError(Exception):
    """The current user does not hold the editing lock of this patient."""

    def __init__(self, message, patient_id):
        super().__init__(message)
        self.patient_id = patient_id


def lock_timeout():
    return max(1, get_int_setting("lock_timeout_minutes", 15))


def current_lock(patient_id):
    """The active (not expired) lock of a patient, or None."""
    return query_one(
        "SELECT l.patient_id, l.locked_by, l.lock_start, l.expires_at, "
        "       u.full_name AS locked_by_name, "
        "       TIMESTAMPDIFF(SECOND, NOW(), l.expires_at) AS seconds_left "
        "FROM record_lock l JOIN app_user u ON u.user_id = l.locked_by "
        "WHERE l.patient_id = %s AND l.expires_at > NOW()", (patient_id,))


def acquire(patient_id):
    """Try to take the editing lock for the current user.

    Returns (True, None) on success or (False, lock) where lock describes
    the user who currently holds it. The caller must commit.
    """
    user_id = g.user["user_id"]

    # 1. Lock the patient row. Two users who click "Open for editing" at the
    #    same instant are queued here: the second waits until the first has
    #    committed, then sees the first user's lock in step 2.
    patient = query_one("SELECT patient_id FROM patient WHERE patient_id = %s FOR UPDATE",
                        (patient_id,))
    if patient is None:
        return False, None

    # 2. Look at the existing lock, if any.
    existing = query_one(
        "SELECT l.locked_by, l.lock_start, l.expires_at, (l.expires_at <= NOW()) AS expired, "
        "       u.full_name AS locked_by_name, "
        "       TIMESTAMPDIFF(SECOND, NOW(), l.expires_at) AS seconds_left "
        "FROM record_lock l JOIN app_user u ON u.user_id = l.locked_by "
        "WHERE l.patient_id = %s FOR UPDATE", (patient_id,))

    if existing and not existing["expired"]:
        if existing["locked_by"] != user_id:
            return False, existing                        # somebody else is editing
        execute("UPDATE record_lock SET expires_at = NOW() + INTERVAL %s MINUTE "
                "WHERE patient_id = %s", (lock_timeout(), patient_id))
        return True, None                                 # already mine: renew

    # 3. Free, or the previous lease ran out: take it.
    if existing:
        execute("DELETE FROM record_lock WHERE patient_id = %s", (patient_id,))
        audit("RECORD_LOCK", patient_id, "EXPIRED", patient_id=patient_id,
              old={"locked_by": existing["locked_by_name"],
                   "expired_at": existing["expires_at"]})
    execute("INSERT INTO record_lock (patient_id, locked_by, lock_start, expires_at) "
            "VALUES (%s, %s, NOW(), NOW() + INTERVAL %s MINUTE)",
            (patient_id, user_id, lock_timeout()))
    execute("UPDATE lock_request SET status = 'RESOLVED' "
            "WHERE patient_id = %s AND requested_by = %s AND status = 'WAITING'",
            (patient_id, user_id))
    audit("RECORD_LOCK", patient_id, "ACQUIRED", patient_id=patient_id)
    return True, None


def require_lock(patient_id):
    """Call at the start of every write to a patient record.

    FOR UPDATE keeps the lock row fixed until our transaction ends, so the
    lock cannot be taken away between this check and the write itself.
    """
    row = query_one(
        "SELECT locked_by FROM record_lock "
        "WHERE patient_id = %s AND locked_by = %s AND expires_at > NOW() FOR UPDATE",
        (patient_id, g.user["user_id"]))
    if row is None:
        holder = current_lock(patient_id)
        if holder:
            message = ("This patient's record is currently being edited by %s. "
                       "Your change was not saved." % holder["locked_by_name"])
        else:
            message = ("You need to open the patient record for editing before changing it "
                       "(your editing lock may have expired). Your change was not saved.")
        raise LockError(message, patient_id)
    # activity renews the lease
    execute("UPDATE record_lock SET expires_at = NOW() + INTERVAL %s MINUTE "
            "WHERE patient_id = %s", (lock_timeout(), patient_id))


def release(patient_id, user_id=None):
    """Explicitly close the record. Returns True if a lock was released."""
    user_id = user_id or g.user["user_id"]
    released = execute_count("DELETE FROM record_lock WHERE patient_id = %s AND locked_by = %s",
                             (patient_id, user_id))
    if released:
        audit("RECORD_LOCK", patient_id, "RELEASED", patient_id=patient_id)
    return bool(released)


def release_all(user_id):
    """Called at logout / session timeout: the editing session has ended."""
    rows = query("SELECT patient_id FROM record_lock WHERE locked_by = %s", (user_id,))
    for row in rows:
        execute("DELETE FROM record_lock WHERE patient_id = %s AND locked_by = %s",
                (row["patient_id"], user_id))
        execute("INSERT INTO audit_log (user_id, entity, entity_id, action, patient_id) "
                "VALUES (%s, 'RECORD_LOCK', %s, 'RELEASED', %s)",
                (user_id, row["patient_id"], row["patient_id"]))
    return len(rows)


def force_release(patient_id):
    """System administrator override for a stuck lock."""
    existing = current_lock(patient_id)
    execute("DELETE FROM record_lock WHERE patient_id = %s", (patient_id,))
    if existing:
        audit("RECORD_LOCK", patient_id, "FORCE_RELEASED", patient_id=patient_id,
              old={"locked_by": existing["locked_by_name"]})
    return existing


def waiting_users(patient_id):
    return query(
        "SELECT r.request_id, r.requested_at, u.full_name "
        "FROM lock_request r JOIN app_user u ON u.user_id = r.requested_by "
        "WHERE r.patient_id = %s AND r.status = 'WAITING' "
        "  AND r.requested_at > NOW() - INTERVAL 2 HOUR "
        "ORDER BY r.requested_at", (patient_id,))


def request_access(patient_id):
    user_id = g.user["user_id"]
    already = query_one("SELECT request_id FROM lock_request WHERE patient_id = %s "
                        "AND requested_by = %s AND status = 'WAITING'", (patient_id, user_id))
    if not already:
        execute("INSERT INTO lock_request (patient_id, requested_by) VALUES (%s, %s)",
                (patient_id, user_id))
        audit("RECORD_LOCK", patient_id, "ACCESS_REQUESTED", patient_id=patient_id)
