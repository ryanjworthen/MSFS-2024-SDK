"""ATS-specific knowledge fed to the planner, plus detection. Kept as data so it is easy to extend."""
from __future__ import annotations

import re

WORKDAY_AUTOMATION_IDS = {
    "legalNameSection_firstName": "First name", "legalNameSection_lastName": "Last name",
    "addressSection_addressLine1": "Address line 1", "addressSection_city": "City", "addressSection_countryRegion": "State",
    "addressSection_postalCode": "Postal code", "phone-number": "Phone number", "phone-device-type": "Phone device type",
    "email": "Email", "source--source": "How did you hear about us", "previousWorker": "Previously worked here (Yes/No)",
    "jobTitle": "Job title (work experience)", "company": "Company (work experience)", "location": "Location (work experience)",
    "currentlyWorkHere": "I currently work here", "startDate-dateSectionMonth-input": "Start month", "startDate-dateSectionYear-input": "Start year",
    "endDate-dateSectionMonth-input": "End month", "endDate-dateSectionYear-input": "End year", "description": "Role description",
    "school": "School", "degree": "Degree", "fieldOfStudy": "Field of study", "gpa": "GPA",
    "file-upload-input-ref": "Resume upload", "website": "Website URL", "linkedinQuestion": "LinkedIn URL",
    "ethnicityDropdown": "Race/ethnicity", "gender": "Gender", "veteranStatus": "Veteran status", "hispanicOrLatino": "Hispanic or Latino",
    "name": "Your name (self-identification form)", "dateSignedOn": "Date (self-identification form)",
    "bottom-navigation-next-button": "Next / Save and Continue", "pageFooterNextButton": "Next",
    "applyManually": "Apply manually", "autofillWithResume": "Autofill with resume", "useMyLastApplication": "Use my last application",
}

HINTS = {
    "workday": """Workday application flow: Start (Apply -> 'Autofill with Resume' or 'Apply Manually') -> Sign in or Create Account (human) ->
My Information -> My Experience (work history, education, websites, resume upload) -> Application Questions -> Voluntary Disclosures -> Self Identify -> Review -> Submit.
Custom dropdowns are buttons with role=combobox or [data-automation-id$='Dropdown']: use action 'select' with the option text; the executor clicks and picks.
Dates use month and year spin buttons (data-automation-id ending in dateSectionMonth-input / dateSectionYear-input): fill numeric month (e.g. 07) and 4-digit year.
Add another work experience or education entry by clicking the 'Add Another' button; plan only the visible entry per pass.
Known data-automation-id meanings: """ + "; ".join(f"{k} = {v}" for k, v in WORKDAY_AUTOMATION_IDS.items()),
    "greenhouse": "Greenhouse: single page form. Location fields are autocomplete inputs (type the city, then choose). Resume/cover letter accept file upload; 'Enter manually' also exists. Demographic questions are optional; use decline options.",
    "lever": "Lever: single page. Resume upload first (it may parse fields). Custom questions appear under 'Additional information'. Submit button is 'Submit application' - never click it.",
    "icims": "iCIMS: multi-step (Profile -> Resume -> Questions -> Voluntary -> Review). The form is inside an iframe on some sites; fields use ids like 'PersonFirstName'.",
    "smartrecruiters": "SmartRecruiters: single page with optional social import. Screening questions are at the bottom.",
    "successfactors": "SAP SuccessFactors: profile-based multi-step; Save at each step. Candidate must create a profile first (human).",
    "oracle_hcm": "Oracle Recruiting Cloud: email verification step first (human), then a single scrolling form with sections; 'Continue' advances.",
    "generic": "Unknown ATS: fill visible fields, advance with Next/Continue, stop at Submit.",
}


def detect_ats(url: str, html: str = "") -> str:
    u = url.lower()
    h = html[:200000].lower() if html else ""
    if "myworkdayjobs.com" in u or "myworkday" in h or "data-automation-id" in h:
        return "workday"
    if "greenhouse.io" in u or "boards.greenhouse.io" in h or "grnhse" in h:
        return "greenhouse"
    if "lever.co" in u or "lever.co" in h:
        return "lever"
    if "icims.com" in u or "icims" in h:
        return "icims"
    if "smartrecruiters.com" in u or "smartrecruiters" in h:
        return "smartrecruiters"
    if re.search(r"successfactors|/careersection/|jobs\.[a-z0-9-]+\.[a-z]+/job/", u + " " + h[:5000]):
        return "successfactors"
    if "oraclecloud.com" in u or "candidateexperience" in u:
        return "oracle_hcm"
    return "generic"


SUBMIT_PATTERN = re.compile(r"^\s*(submit( application| my application)?|apply now|send application|finish and submit|complete application)\s*$", re.I)
NEXT_PATTERN = re.compile(r"^\s*(next|continue|save and continue|save & continue|proceed|review|review application|next step|next:.*)\s*$", re.I)
LOGIN_PATTERN = re.compile(r"(sign in|log in|login|create account|create an account|verify your email|verification code|password)", re.I)
CONFIRM_PATTERN = re.compile(r"(thank you for (applying|your application)|application (has been )?(submitted|received)|we have received your application|successfully submitted|your application was sent)", re.I)


def is_submit_label(text: str) -> bool:
    return bool(SUBMIT_PATTERN.match(text or ""))
