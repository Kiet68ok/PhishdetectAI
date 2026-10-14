import enum


class UserRole(str, enum.Enum):
    user = "user"
    admin = "admin"


class UserStatus(str, enum.Enum):
    pending = "pending"
    active = "active"
    locked = "locked"
    disabled = "disabled"


class ScanType(str, enum.Enum):
    url = "url"
    email = "email"


class ScanSource(str, enum.Enum):
    web = "web"
    extension = "extension"
    api = "api"


class ResultLabel(str, enum.Enum):
    safe = "safe"
    suspicious = "suspicious"
    phishing = "phishing"
    malicious = "malicious"  # C3 email: includes spam, not synonymous with phishing.


class RiskLevel(str, enum.Enum):
    low = "low"
    medium = "medium"
    high = "high"
    critical = "critical"


class DetectionMethod(str, enum.Enum):
    threat_feed = "threat_feed"
    ml = "ml"
    cache = "cache"


class ShapStatus(str, enum.Enum):
    pending = "pending"
    processing = "processing"
    completed = "completed"
    failed = "failed"


class FeedbackType(str, enum.Enum):
    false_positive = "false_positive"
    false_negative = "false_negative"


class FeedbackStatus(str, enum.Enum):
    new = "new"
    reviewed = "reviewed"
    resolved = "resolved"


class ThreatFeedSource(str, enum.Enum):
    phishtank = "phishtank"
    openphish = "openphish"


class SyncRunStatus(str, enum.Enum):
    running = "running"
    completed = "completed"
    failed = "failed"
