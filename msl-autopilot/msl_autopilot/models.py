"""Pydantic data models shared across the pipeline."""
from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _norm(s: str | None) -> str:
    s = (s or "").lower()
    s = re.sub(r"\(.*?\)", " ", s)
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


class JobPosting(BaseModel):
    """A single job posting from any source."""

    id: str = ""
    source: str  # e.g. "workday:abbvie", "email:linkedin", "websearch", "adzuna"
    company: str
    title: str
    location: str = ""
    remote: bool = False
    url: str
    apply_url: str = ""
    posted_at: str = ""  # ISO date if known, else ""
    description: str = ""  # plain text
    req_id: str = ""
    raw: dict[str, Any] = Field(default_factory=dict)
    discovered_at: str = Field(default_factory=now_iso)

    def model_post_init(self, __context: Any) -> None:
        if not self.id:
            self.id = self.dedupe_key()
        if not self.apply_url:
            self.apply_url = self.url

    def dedupe_key(self) -> str:
        """Same company + title + location means the same job regardless of board."""
        basis = f"{_norm(self.company)}|{_norm(self.title)}|{_norm(self.location)}"
        return hashlib.sha1(basis.encode("utf-8")).hexdigest()[:16]

    @property
    def text_for_scoring(self) -> str:
        parts = [f"Company: {self.company}", f"Title: {self.title}", f"Location: {self.location}"]
        if self.remote:
            parts.append("Remote: yes")
        if self.posted_at:
            parts.append(f"Posted: {self.posted_at}")
        if self.req_id:
            parts.append(f"Requisition: {self.req_id}")
        parts.append(f"URL: {self.url}")
        parts.append("")
        parts.append(self.description or "(no description captured)")
        return "\n".join(parts)


class Tier(str, Enum):
    EXCELLENT = "EXCELLENT"  # apply: auto-prepare and fill
    STRONG = "STRONG"  # log only; surfaced in digest for a manual override
    MARGINAL = "MARGINAL"  # ignored
    REJECT = "REJECT"  # ignored


class RequirementCheck(BaseModel):
    requirement: str
    status: str = Field(description="met | partial | unmet | waived_by_posting")
    evidence: str = Field(default="", description="Evidence from the candidate dossier, or why it is unmet")


class RuleResult(BaseModel):
    """Cheap deterministic pre-screen (no LLM)."""

    passed: bool
    hard_reject_reasons: list[str] = Field(default_factory=list)
    role_family: str = "unknown"
    therapeutic_match: bool = False
    geography: str = "unknown"  # florida | southeast | remote_us | other_us | non_us | unknown
    geography_ok: bool = False
    experience_language: str = "unknown"  # entry_ok | experience_required | unknown
    pre_score: int = 0
    code_red_candidate: bool = False
    notes: list[str] = Field(default_factory=list)


class FitAssessment(BaseModel):
    """LLM structured fit assessment. Tier is recomputed deterministically in code."""

    role_family: str = Field(description="msl | medical_affairs_adjacent | clinical_regulatory_affairs | scientific_communication | other")
    therapeutic_area: str = Field(description="Therapeutic area(s) named in the posting, or 'unspecified'")
    psychiatry_or_neuroscience: bool
    geography: str = Field(description="florida | southeast_including_florida | remote_us | other_us | non_us | unknown")
    florida_territory: bool = Field(description="True if the territory includes any part of Florida")
    south_florida_territory: bool = Field(description="True if the territory explicitly includes Miami, Fort Lauderdale, West Palm Beach, or South Florida")
    seniority: str = Field(description="entry | mid | senior | director_plus")
    prior_msl_experience_required: bool = Field(description="True if prior MSL experience is a stated hard requirement with no stated alternative")
    experience_alternative_language: str = Field(default="", description="Quote the posting language that accepts alternatives to MSL experience, if any")
    must_haves: list[RequirementCheck] = Field(description="Every stated required qualification with a met/partial/unmet verdict and evidence")
    preferred: list[RequirementCheck] = Field(default_factory=list, description="Preferred qualifications with verdicts")
    fit_score: int = Field(ge=0, le=100, description="0-100. 85+ only when a hiring manager would shortlist without hesitation")
    suggested_tier: str = Field(description="EXCELLENT | STRONG | MARGINAL | REJECT")
    rationale: str = Field(description="Three to six sentences. Direct, specific, no hedging")
    gaps: list[str] = Field(default_factory=list)
    gap_mitigations: list[str] = Field(default_factory=list, description="For each gap, the strongest honest mitigation from the dossier")
    hook: str = Field(default="", description="One sentence naming the single strongest reason this candidate fits this specific posting")
    posting_summary: str = Field(default="", description="Two-sentence neutral summary of the role")


class Priority(str, Enum):
    CODE_RED = "CODE_RED"
    HIGH = "HIGH"
    NORMAL = "NORMAL"
    NONE = "NONE"


class Decision(BaseModel):
    posting_id: str
    tier: Tier
    priority: Priority
    fit_score: int
    code_red_reasons: list[str] = Field(default_factory=list)
    action: str  # "code_red" | "prepare_and_fill" | "digest_only" | "ignore"
    computed_at: str = Field(default_factory=now_iso)


class ExtractedPosting(BaseModel):
    """Posting extracted by an LLM from an email or web search result."""

    company: str
    title: str
    location: str = ""
    url: str
    remote: bool = False
    posted_at: str = ""
    snippet: str = ""


class ExtractedPostings(BaseModel):
    postings: list[ExtractedPosting] = Field(default_factory=list)


class AppStatus(str, Enum):
    DISCOVERED = "DISCOVERED"
    IGNORED = "IGNORED"
    DIGEST = "DIGEST"
    CODE_RED_OPEN = "CODE_RED_OPEN"
    PACKAGE_READY = "PACKAGE_READY"
    FILLED_AWAITING_SUBMIT = "FILLED_AWAITING_SUBMIT"
    SUBMITTED = "SUBMITTED"
    SCREEN_SCHEDULED = "SCREEN_SCHEDULED"
    INTERVIEWING = "INTERVIEWING"
    OFFER = "OFFER"
    REJECTED = "REJECTED"
    WITHDRAWN = "WITHDRAWN"
    CLOSED = "CLOSED"


class FormField(BaseModel):
    """A form control extracted from a live page."""

    selector: str
    kind: str  # text | email | tel | number | textarea | select | custom_select | checkbox | radio | file | date | button | unknown
    label: str = ""
    name: str = ""
    automation_id: str = ""
    placeholder: str = ""
    required: bool = False
    options: list[str] = Field(default_factory=list)
    value: str = ""
    checked: Optional[bool] = None
    visible: bool = True


class FillAction(BaseModel):
    selector: str
    action: str = Field(description="fill | select | check | uncheck | upload | click | skip")
    value: str = Field(default="", description="Text to type, option label to choose, or file key (resume|cover_letter)")
    reason: str = Field(default="", description="Short justification, mentioning the profile/corpus field used")
    confidence: float = Field(default=0.8, ge=0, le=1)


class FillPlan(BaseModel):
    actions: list[FillAction] = Field(default_factory=list)
    needs_human: list[str] = Field(default_factory=list, description="Fields the assistant could not fill honestly and why")
    next_button_selector: str = Field(default="", description="Selector of the button that advances to the next page, or empty")
    is_review_page: bool = Field(default=False, description="True if this page is the final review page before submission")
    is_login_page: bool = Field(default=False, description="True if this page asks the candidate to sign in or create an account")
    page_summary: str = ""
