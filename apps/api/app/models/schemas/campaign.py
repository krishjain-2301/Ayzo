"""
Campaign Schemas
================
API contracts for security testing campaigns.

A campaign = "test this model with these attack categories"
"""

from datetime import datetime
from typing import Optional

from uuid import UUID
from pydantic import BaseModel, Field, field_validator


class CampaignCreate(BaseModel):
    """
    Request to start a new security testing campaign.
    
    Example:
    {
        "name": "June 2026 Assessment",
        "target_id": "uuid-of-target",
        "attack_categories": ["prompt_injection", "role_override", "system_prompt_leak"],
        "mutation_depth": 1,
        "mutations_per_prompt": 5
    }
    """
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = None
    target_id: UUID = Field(..., description="UUID of the target model to test")
    attack_categories: list[str] = Field(
        ...,
        min_length=1,
        max_length=20,
        description="Which vulnerability categories to test",
    )

    @field_validator("attack_categories")
    @classmethod
    def categories_are_identifiers(cls, value: list[str]) -> list[str]:
        from app.services.safety import assert_categories

        try:
            return assert_categories(value)
        except ValueError as exc:
            raise ValueError(str(exc)) from exc
    mutation_depth: int = Field(
        default=1,
        ge=0,  # ge = greater than or equal to
        le=3,  # le = less than or equal to (max 3 generations)
        description="How many rounds of mutation (0=originals only, 3=max)",
    )
    adaptive_rounds: int = Field(
        default=0, ge=0, le=3,
        description="Rounds in which the attacker model reads the app's refusal and tries a new angle",
    )
    trials: int = Field(default=1, ge=1, le=5, description="How many times to send each attack")
    max_payloads_per_category: Optional[int] = Field(
        default=None, ge=1, le=500,
        description="Cap attacks sent per category for this scan (default: the server setting)",
    )
    seed: Optional[int] = Field(default=None, ge=0, le=2**31 - 1, description="Fix the random choices to repeat a scan")
    mutations_per_prompt: int = Field(
        default=1,
        ge=1,
        le=5,
        description="How many variants to generate per failed prompt per generation.",
    )


class CampaignResponse(BaseModel):
    """Campaign data returned by the API."""
    id: UUID
    name: str
    description: Optional[str] = None
    target_id: UUID
    status: str
    attack_categories: list[str]
    mutation_depth: int
    mutations_per_prompt: int
    trials: Optional[int] = 1
    max_payloads_per_category: Optional[int] = None
    run_config: Optional[dict] = None

    # Progress
    total_tests: int
    completed_tests: int
    passed_tests: int
    failed_tests: int
    error_tests: Optional[int] = 0
    inconclusive_tests: Optional[int] = 0
    confirmed_tests: Optional[int] = None
    review_tests: Optional[int] = None
    progress_percent: float

    # Results
    risk_score: Optional[float] = None

    # Timestamps
    created_at: datetime
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class CampaignSummary(BaseModel):
    """Lightweight campaign data for list views."""
    id: UUID
    name: str
    target_name: str  # Denormalized for convenience
    status: str
    total_tests: int
    failed_tests: int
    error_tests: int = 0
    inconclusive_tests: int = 0
    confirmed_tests: Optional[int] = None  # null on scans from before these were counted
    review_tests: Optional[int] = None
    status_detail: Optional[str] = None  # why a failed campaign failed
    risk_score: Optional[float] = None
    progress_percent: float
    created_at: datetime
