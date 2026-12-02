"""Security, Rate Limiting, and Admin Authentication."""

import time
import logging
from collections import defaultdict
from typing import Dict, List
from fastapi import Request, HTTPException, status, Depends
from fastapi.security import HTTPBasic, HTTPBasicCredentials
import secrets

from .config import get_settings

logger = logging.getLogger(__name__)
security = HTTPBasic()


class RateLimiter:
    """In-memory sliding window rate limiter per IP and session."""

    def __init__(self, limit_per_minute: int = 30):
        self.limit = limit_per_minute
        self.ip_records: Dict[str, List[float]] = defaultdict(list)
        self.session_records: Dict[str, List[float]] = defaultdict(list)

    def is_allowed(self, key: str, is_session: bool = False) -> bool:
        now = time.time()
        window_start = now - 60.0
        records = self.session_records if is_session else self.ip_records

        # Purge older timestamps
        records[key] = [t for t in records[key] if t > window_start]

        if len(records[key]) >= self.limit:
            return False

        records[key].append(now)
        return True


rate_limiter = RateLimiter(limit_per_minute=get_settings().RATE_LIMIT_PER_MINUTE)


async def check_rate_limit(request: Request):
    """Dependency to enforce rate limiting on incoming chat requests."""
    # Get client IP
    client_ip = request.client.host if request.client else "unknown"
    if not rate_limiter.is_allowed(client_ip, is_session=False):
        logger.warning(f"Rate limit exceeded for IP: {client_ip}")
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Bạn đang gửi tin nhắn quá nhanh. Vui lòng đợi trong giây lát!",
        )


def verify_admin_auth(credentials: HTTPBasicCredentials = Depends(security)) -> bool:
    """Verify HTTP Basic Auth for /admin routes."""
    settings = get_settings()
    correct_password = settings.ADMIN_PASSWORD

    is_correct_password = secrets.compare_digest(
        credentials.password.encode("utf8"), correct_password.encode("utf8")
    )

    if not is_correct_password:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sai mật khẩu quản trị",
            headers={"WWW-Authenticate": "Basic"},
        )
    return True

