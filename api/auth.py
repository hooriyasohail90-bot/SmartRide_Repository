"""NEW FILE: passwords, and checks on who is logged in."""
import hashlib
import hmac
import secrets
from typing import Annotated

from fastapi import Depends, HTTPException, Request

from core.models import Ride, User

ROUNDS = 600_000  # makes guessing a stolen password slow


# --- passwords ---

# The salt is random, so two people with the same password get different hashes.
def hash_password(password: str) -> str:
    if not 8 <= len(password) <= 100:
        raise ValueError("Password must be at least 8 characters.")
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ROUNDS)
    return f"{salt.hex()}${digest.hex()}"


def check_password(password: str, saved: str) -> bool:
    salt, digest = saved.split("$")
    attempt = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), ROUNDS)
    return hmac.compare_digest(attempt.hex(), digest)


# --- who is asking ---

# The app sends "Authorization: Bearer <token>" with every request.
def get_token(request: Request) -> str:
    return request.headers.get("Authorization", "").removeprefix("Bearer ")


async def current_user(request: Request) -> User:
    user = request.app.state.service.user_for_token(get_token(request))
    if user is None:
        raise HTTPException(401, "Please log in.")
    return user


# A route with a "user: LoggedIn" parameter only runs for someone who is logged in.
LoggedIn = Annotated[User, Depends(current_user)]


def require_driver_of(ride: Ride, user: User) -> None:
    if ride.driver.user_id != user.user_id:
        raise HTTPException(403, "This is not your ride.")


def require_own_request(ride: Ride, request_id: int, user: User) -> None:
    for request in list(ride.request_list) + ride.passengers:
        if request.request_id == request_id and request.rider_id == user.user_id:
            return
    raise HTTPException(403, "This is not your request.")
