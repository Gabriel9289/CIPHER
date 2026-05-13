
import redis
from dotenv import load_dotenv
import os

load_dotenv()

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")

# Synchronous Redis client — used in regular FastAPI routes
r = redis.from_url(REDIS_URL, decode_responses=True)

PRESENCE_EXPIRE = 35   # seconds — slightly more than the 30s heartbeat


def set_online(user_id: int):
    """Mark a user as online. Key expires in 35 seconds."""
    r.setex(f"online:{user_id}", PRESENCE_EXPIRE, "1")


def set_offline(user_id: int):
    """Explicitly mark a user as offline."""
    r.delete(f"online:{user_id}")


def is_online(user_id: int) -> bool:
    """Check if a user is currently online."""
    return r.exists(f"online:{user_id}") == 1


def get_online_users(user_ids: list[int]) -> dict[int, bool]:
    """Check online status for a list of users in one Redis call."""
    pipe     = r.pipeline()
    for uid in user_ids:
        pipe.exists(f"online:{uid}")
    results  = pipe.execute()
    return {uid: bool(result) for uid, result in zip(user_ids, results)}