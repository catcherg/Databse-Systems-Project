"""Every screen opens for the roles that are allowed to see it."""
import pytest

PAGES = {
    "reception": ["/", "/patients", "/patients?q=smith", "/patients/new", "/patients/1",
                  "/appointments", "/appointments?view=upcoming", "/appointments/new",
                  "/reminders", "/finance", "/finance/cases/1", "/reports",
                  "/reports/patients", "/reports/appointments", "/reports/cases",
                  "/reports/budget", "/admin/organisation", "/admin/specialties/1",
                  "/admin/specialties/2", "/admin/specialties/3"],
    "brown": ["/", "/patients", "/patients/1", "/patients/2", "/cases/1", "/cases/3",
              "/finance/cases/1", "/appointments"],
    "wilson": ["/", "/patients/1", "/cases/2", "/cases/5"],
    "garcia": ["/", "/cases/4"],
    "finance": ["/", "/patients", "/patients/1", "/finance", "/finance/cases/1",
                "/finance/cases/4", "/finance/payments", "/finance/rules", "/reports",
                "/reports/budget", "/reports/payments", "/reports/financial",
                "/reports/cases", "/admin/audit", "/admin/audit?entity=ESTIMATE"],
    "admin": ["/", "/admin/users", "/admin/roles", "/admin/settings", "/admin/locks",
              "/admin/audit", "/admin/organisation"],
}


@pytest.mark.parametrize("username,url",
                         [(user, url) for user, urls in PAGES.items() for url in urls])
def test_page_opens(browser, username, url):
    response = browser(username).get(url)
    assert response.status_code == 200, "%s could not open %s" % (username, url)


def test_csv_export(browser):
    response = browser("finance").get("/reports/budget?format=csv")
    assert response.status_code == 200
    assert response.mimetype == "text/csv"
    assert "PAT-0001,John Smith,500.00,340.00,300.00,200.00,300.00,250.00,50.00" in \
        response.get_data(as_text=True)


def test_dashboard_matches_seed(browser):
    page = browser("reception").text("/")
    assert "Registered patients" in page and "Today's schedule" in page
    assert "Budget alerts" in page and "DEN-002" in page


def test_patient_summary_shows_appendix_e(browser):
    page = browser("finance").text("/patients/1")
    for figure in ("€500.00", "€340.00", "€300.00", "€200.00", "€250.00", "€50.00"):
        assert figure in page
