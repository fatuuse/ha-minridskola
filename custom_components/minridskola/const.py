"""Constants for Min Ridskola."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "minridskola"

BASE_URL: Final = "https://ww2.minridskola.se"

CONF_SCHOOL_ID: Final = "school_id"
CONF_SCHOOL_NAME: Final = "school_name"
CONF_CHILD_ID: Final = "child_id"
CONF_CHILD_NAME: Final = "child_name"
CONF_USERNAME: Final = "username"
CONF_PASSWORD: Final = "password"
CONF_DEBUG: Final = "debug"
CONF_TACK_UP_MINUTES: Final = "tack_up_minutes"

# Update schedule: every IDLE_INTERVAL_HOURS, and around each lesson at
# LEAD_MINUTES before the start (details are read) and AFTER_LESSON_MINUTES after
# the end (history is read). A routine refresh that would fall on a lesson day is
# moved to the lesson's first refresh. Each refresh signs in and out.
IDLE_INTERVAL_HOURS: Final = 48
LEAD_MINUTES: Final = 60
AFTER_LESSON_MINUTES: Final = 30
RETRY_MINUTES: Final = 15

# A "tack up the horse" event in the calendar before each riding lesson
# (minutes; set in the options, 0 = off).
TACK_UP_MINUTES: Final = 30
TACK_UP_MAX_MINUTES: Final = 60

DEBUG_DIR: Final = "minridskola_debug"
DEBUG_BUFFER_SIZE: Final = 20

SCHOOLS_BASE_URL: Final = (
    "https://www.minridskola.se"  # skolval ligger här, ww2 redirectar till Default.aspx
)
PATH_SCHOOLS: Final = (
    "/Init_RidskolorTS.aspx"  # what the login page's school button opens
)
SCHOOL_ID_PATTERN: Final = r"\d{4}-\d{4}-\d{4}"
SCHOOLS_PLACEHOLDER_LICNR: Final = "0000-0000-0000"  # not a real school
# Sign-in as seen 2027-01-02 (HAR): the landing page auto-submits to Default2,
# which auto-submits to Default3?LicNr=<school id> with the saved sign-in fields.
# Default3 redirects to the ViewState form at Init_LoggaIn.aspx (PATH_LOGIN_POST).
PATH_LANDING: Final = "/Default.aspx"
PATH_LOGIN_POST: Final = "/Init_LoggaIn.aspx"
LOGIN_LANDING_URL: Final = "https://minridskola.se/?Target=SelRs"
LOGIN_LANDING_ACTION: Final = "Default2.aspx?LicNr=&Target=SelRs"
LOGIN_LANDING_FIELDS: Final = ("SavedLicNr", "SavedUserPersNr", "SavedUserPasswd")
PATH_LOGOUT: Final = "/Exit_Utloggning.aspx"
PATH_START: Final = "/XenoWebb/Main_Start.aspx"
PATH_LESSON_DETAIL: Final = (
    "/XenoWebb/Lektioner/Lekt_VisaLektion0.aspx"  # ?KNummerPlats=<raw id>
)
# Lekt_VisaLektion0 selects the lesson and redirects to the tab last shown for
# the account; Lekt_VisaLektion1 is the details tab for the selected lesson.
PATH_LESSON_INFO: Final = "/XenoWebb/Lektioner/Lekt_VisaLektion1.aspx"  # session-bound
PATH_HISTORY: Final = "/XenoWebb/Lektioner/Lekt_VisaLektion3.aspx"  # session-bound: open detail page first
PATH_LESSONS: Final = "/XenoWebb/Lektioner/Lekt_Start.aspx"
PATH_CANCELLATIONS: Final = "/XenoWebb/Lektioner/Lekt_VisaLektion2.aspx"  # session-bound: open detail page first
LOGIN_FIELD_USER: Final = "ctl00$ContentPlaceHolder1$txbUserName"
LOGIN_FIELD_PASS: Final = "ctl00$ContentPlaceHolder1$txbUserPasswd"
LOGIN_FIELD_SUBMIT: Final = "ctl00$ContentPlaceHolder1$butSubmit"
