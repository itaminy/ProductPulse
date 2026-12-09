from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal


SIZES = {"small": 1_000, "medium": 10_000, "full": 100_000}
START = date(2024, 1, 1)
END = date(2025, 12, 31)
SEED = 42
DAY = timedelta(days=1)
REVISION = "0001"
GENERATOR_VERSION = 2


@dataclass(frozen=True)
class Config:
    size: str = "small"
    start: date = START
    end: date = END
    seed: int = SEED
    batch_size: int = 8192

    def __post_init__(self):
        if self.size not in SIZES or not 0 <= self.seed < 2**64 or self.batch_size < 1:
            raise ValueError("Invalid size, seed, or batch size.")
        if not date(1900, 1, 1) <= self.start <= self.end <= date(9998, 12, 31):
            raise ValueError("Choose an inclusive period between 1900-01-01 and 9998-12-31.")

    @property
    def users(self):
        return SIZES[self.size]

    @property
    def first(self):
        return datetime.combine(self.start, time.min, timezone.utc)

    @property
    def stop(self):
        return datetime.combine(self.end + DAY, time.min, timezone.utc)


@dataclass(frozen=True)
class Channel:
    code: str
    name: str
    weight: float
    cost: Decimal
    signup: float
    checkout: float
    retention: float
    activity: float


CHANNELS = (
    Channel("organic_search", "Organic Search", .23, Decimal("1.30"), .53, 1.05, 1.10, 1.06),
    Channel("paid_search", "Paid Search", .16, Decimal("8.40"), .57, 1.23, .93, 1.02),
    Channel("social_media", "Social Media", .14, Decimal("3.20"), .38, .76, .87, .92),
    Channel("referral", "Referral", .13, Decimal("2.10"), .70, 1.28, 1.25, 1.20),
    Channel("email_marketing", "Email Marketing", .08, Decimal("2.65"), .49, 1.10, 1.06, .97),
    Channel("direct", "Direct", .12, Decimal("0"), .66, 1.15, 1.12, 1.12),
    Channel("affiliate", "Affiliate", .08, Decimal("6.20"), .51, .95, .91, .95),
    Channel("display_ads", "Display Ads", .06, Decimal("4.50"), .32, .64, .78, .84),
)

# Synthetic market weights and effects. They are scenario assumptions.
COUNTRIES = (
    "US", "GB", "CA", "DE", "FR", "AU", "IN", "BR", "NL", "ES", "IT", "SE", "PL", "JP", "KR",
    "MX", "AR", "CL", "CO", "IE", "PT", "NO", "DK", "FI", "CH", "AT", "SG", "ID", "NZ", "ZA",
)
PRICES = {"free": 0, "basic": 9, "pro": 19, "business": 49}
NEW_PRICES = {"pro": 21, "business": 54}

# Relative placements across the observation period and additive effects on probabilities.
EXPERIMENTS = (
    ("signup_simplification", .06, .34, .09),
    ("onboarding_redesign", .08, .48, .14),
    ("project_creation_ui", .22, .54, -.10),
    ("pricing_page", .33, .68, 0.0),
    ("checkout_redesign", .43, .78, -.05),
    ("notification_timing", .56, .91, .12),
    ("feature_recommendations", .65, .98, .08),
)

# Follow-up tests add coverage as the eligible population grows.
FOLLOWUP_EXPERIMENTS = (
    ("onboarding_redesign", "onboarding_checklist", .51, .77, .06),
    ("project_creation_ui", "project_templates", .58, .85, .05),
    ("pricing_page", "pricing_comparison", .04, .29, -.04),
    ("checkout_redesign", "checkout_summary", .79, .98, .03),
    ("notification_timing", "notification_digest", .10, .42, -.06),
    ("feature_recommendations", "starter_recommendations", .21, .51, .04),
    ("project_creation_ui", "project_shortcuts", .04, .19, 0.0),
    ("onboarding_redesign", "onboarding_guidance", .81, .97, .03),
)

EVENT_TYPES = {
    "signup_completed": False,
    "onboarding_started": False,
    "onboarding_completed": True,
    "project_created": True,
    "project_viewed": True,
    "task_created": True,
    "task_completed": True,
    "comment_posted": True,
    "team_invited": True,
    "dashboard_viewed": True,
    "notification_opened": True,
    "recommendation_clicked": True,
    "pricing_viewed": False,
    "checkout_started": False,
    "payment_failed": False,
}

PRODUCT_ACTIONS = ("project_viewed", "task_created", "task_completed", "comment_posted", "team_invited")
