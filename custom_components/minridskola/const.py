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

# Update schedule: once a day, and around each lesson every KEEPALIVE_MINUTES from
# LEAD_MINUTES before the start until AFTER_LESSON_MINUTES after the end. The
# session is kept open in that window (the site ends idle sessions after about
# 20 minutes) and signed out at the last refresh. Lesson details are read at the
# first refresh, attendance history at the last.
IDLE_INTERVAL_HOURS: Final = 24
LEAD_MINUTES: Final = 60
AFTER_LESSON_MINUTES: Final = 30
KEEPALIVE_MINUTES: Final = 15
RETRY_MINUTES: Final = 15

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
PATH_LOGIN_PAGE: Final = "/Default3.aspx"  # ?LicNr=<school id>
PATH_LOGIN_POST: Final = "/Init_LoggaIn.aspx"
PATH_LOGOUT: Final = "/Exit_Utloggning.aspx"
PATH_START: Final = "/XenoWebb/Main_Start.aspx"
PATH_LESSON_DETAIL: Final = (
    "/XenoWebb/Lektioner/Lekt_VisaLektion0.aspx"  # ?KNummerPlats=<raw id>
)
PATH_HISTORY: Final = "/XenoWebb/Lektioner/Lekt_VisaLektion3.aspx"  # session-bound: open detail page first
PATH_LESSONS: Final = "/XenoWebb/Lektioner/Lekt_Start.aspx"
PATH_CANCELLATIONS: Final = "/XenoWebb/Lektioner/Lekt_VisaLektion2.aspx"  # session-bound: open detail page first
LOGIN_FIELD_USER: Final = "ctl00$ContentPlaceHolder1$txbUserName"
LOGIN_FIELD_PASS: Final = "ctl00$ContentPlaceHolder1$txbUserPasswd"
LOGIN_FIELD_SUBMIT: Final = "ctl00$ContentPlaceHolder1$butSubmit"
