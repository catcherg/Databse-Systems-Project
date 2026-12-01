# Testing

168 automated tests, all passing. Full output of the last run: `docs/test_results.txt`.

```
python -m pytest            # all tests, about 40 seconds
python -m pytest -v tests/test_locking.py
```

The tests build a separate database, `medical_center_test`, from `schema.sql` and `seed.sql`
before each test file, then act as real users through the web interface (login, forms, CSRF
token included) and check the result directly in the database. Several tests bypass the
application and send raw SQL, to prove that a rule is enforced by the database itself.

## Record locking (`tests/test_locking.py`, 12 tests)

| Test | Expected result |
|---|---|
| First user opens a record for editing | Gets the lock; one row in `record_lock` |
| Second user tries | Told who is editing; lock does not move; "Request access" offered |
| Second user views the record | Allowed, read-only |
| Second user posts a new case directly to the server | Refused, nothing inserted |
| Second user requests access | The editor sees who is waiting |
| Editor closes the record | Next user gets the lock |
| Lock left to expire | Another user can take it; EXPIRED is logged |
| User whose lock expired presses Save | Refused; data unchanged |
| Raw SQL inserts a second lock row | `IntegrityError` (primary key) |
| Logout | Locks released |
| Save from a stale form (old `row_version`) | Refused; newer data kept |
| Three users request the lock at the same instant (threads) | Exactly one succeeds |

## Financial calculations (`tests/test_finance.py`, 19 tests)

| Test | Expected result |
|---|---|
| John Smith's summary | Budget 500, estimated 340, actual 300, remaining 200, paid 250, outstanding 50 (Appendix E) |
| Case-level detail | DEN-001 200/180, POD-001 140/120, difference -20 |
| Specialist payments | 108.00 and 72.00 at 60% (Appendix F) |
| Payment for a case in treatment | Refused by the stored procedure |
| Payment for a completed but unapproved case | Refused; case not offered on screen |
| Second payment for the same case | Refused |
| Audit approval | Sets approved amount and auditor, issues the invoice |
| Fixed-fee rule | 4 sessions x 35.00 = 140.00 |
| Pay before approve | Refused; then approve, pay, reference stored |
| Rule changed from 60% to 50% | Old payment keeps 108.00; a recalculation gives 90.00 |
| Negative payment, negative estimate, approved > allocated, rate 140% (raw SQL) | Rejected by CHECK constraints |
| Amounts "-10", "0", "abc", "12.345" in the form | Rejected, nothing stored |
| Invoice above actual cost | Refused |
| Void a payment | Row kept with who and why; outstanding recalculated |
| Delete or edit a transaction (raw SQL) | Refused by trigger |
| Add a session to a completed case (raw SQL) | Refused by trigger |
| Change an estimate | Audit row with user, old value 230.00, new value 260.00; budget warning shown; plan returns to "proposed" |
| Update or delete the audit log (raw SQL) | Refused by trigger |
| Budget alerts | Case over its limit and patient over budget both reported |
| Change a budget | Old row closed, one current row, approval above allocation refused |

## Access control and integrity (`tests/test_access.py`, 54 tests)

| Test | Expected result |
|---|---|
| 11 pages without login | Redirect to the login page |
| Wrong password | Rejected and logged |
| Password storage | Hashes only |
| POST without CSRF token | 400 |
| Responsible specialist opens the case | Sees diagnosis and records |
| Other specialists (including a second dentist) open it | 403 on the case, its costs and its images |
| Reception and finance open it | See costs and audit, no diagnosis; images 403 |
| Finance views a patient | No general medical information |
| Specialist's appointment list | Own appointments only |
| 19 role / page combinations that must be denied | 403 |
| Receptionist audits costs, finance writes a session, specialist records a payment | 403 |
| Specialist writes to a colleague's case while holding the lock | 403 |
| Denied request | Logged in the audit trail |
| Permission removed from a role, then restored | Access lost, then regained; both changes logged |
| Account deactivated | Signed out at once; cannot sign in |
| New specialist account | Specialist profile created; weak password and duplicate username refused |
| Patient ID | Generated (PAT-0007); duplicate refused |
| Dental case with a podiatrist (raw SQL) | Foreign key error |
| Case without specialist or patient (raw SQL) | Refused |
| Foot-chart value on a dental record (raw SQL) | Refused by trigger |
| Registration with empty name, future birth date, bad phone, bad email, duplicate person | Nothing stored |
| `.env` has the wrong MySQL password; the database does not exist | A page that names the problem and the fix, without showing the password |

## Appointments and reminders (`tests/test_appointments.py`, 14 tests)

| Test | Expected result |
|---|---|
| Book | Code APT-xxxx, status pending, department derived |
| Overlap for the same specialist (same start, later start, earlier start) | Refused |
| Same room with another specialist; same patient elsewhere | Refused |
| Back-to-back slot | Allowed |
| Overlap inserted with raw SQL | Refused by trigger |
| Past date, zero duration, impossible time | Refused |
| Cancelled slot | Can be booked again |
| Complete a future appointment; confirmed back to pending | Refused |
| Reschedule | Time updated |
| Reminder job | Sends each due reminder once, logs SENT, writes an outbox file; SMS goes to the phone number |
| Email reminder for a patient without email | Logged as FAILED with the reason |
| Reminder defaults | Pre-filled on new appointments |

## End-to-end scenario (`tests/test_scenario.py`, 10 tests)

The ten steps of section 8 of the brief with a new patient: registration, two appointments,
reminders, dental case with tooth chart and X-ray upload (a `.php` upload is refused),
second specialist blocked, podiatry case after release, budget warning and approvals, actual
costs and completion (the difference must be explained), audit and payments of 108 and 72,
final totals of invoiced 300, paid 250, outstanding 50, and all six reports.

## Screens (`tests/test_pages.py`, 59 tests)

Every screen opens without error for each role that may see it; the CSV export and the
dashboard figures match the sample data.

## Manual check

The scenario was also clicked through in a real browser with two separate sessions (see
`docs/DEMO_SCRIPT.md`).
