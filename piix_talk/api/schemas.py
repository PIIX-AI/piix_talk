"""Request bodies and shared query parameters of the JSON API."""

import ipaddress
import socket
from typing import Literal
from urllib.parse import urlsplit

from fastapi import Query
from pydantic import BaseModel, Field, field_validator

from .. import llm


class StatusChoice(BaseModel):
    status: Literal["online", "busy", "offline"]
    # Only for busy: how long; none means until the learner switches back.
    minutes: int | None = Field(default=None, ge=1, le=24 * 60)


class Profile(BaseModel):
    # The learner's name in chat, so channel members can tag them (@name).
    name: str = Field(min_length=1, max_length=30, pattern=r"^[\w][\w .'-]*$")


class PaceChoice(BaseModel):
    pace: Literal["fast", "normal", "slow"]


class PingCheck(BaseModel):
    # The thread the learner is looking at ("channel:team"), left alone by background chatter.
    open: str = Field(default="", max_length=40)


class RetryAnswer(BaseModel):
    # Empty means the learner wants to see the answer; they still type it right to close the fix.
    answer: str = Field(default="", max_length=500)


class Like(BaseModel):
    liked: bool


class NewTopic(BaseModel):
    topic: str = Field(default="", max_length=120)


class NewTurn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


class ModelChoice(BaseModel):
    model: str

    @field_validator("model")
    @classmethod
    def tested(cls, v: str) -> str:
        # Only models the app is measured with: another one can grade answers wrong without anyone knowing.
        if v not in llm.TESTED_IDS:
            raise ValueError(f"Chỉ dùng được các model đã kiểm tra: {', '.join(llm.TESTED_IDS)}")
        return v


class ServerAddress(BaseModel):
    # "" goes back to the address from LMSTUDIO_URL (the environment or .env).
    url: str = Field(max_length=200)

    @field_validator("url")
    @classmethod
    def http_address(cls, url: str) -> str:
        url = url.strip()
        parts = urlsplit(url)
        if url and (parts.scheme not in ("http", "https") or not parts.hostname):
            raise ValueError("Địa chỉ phải có dạng http://máy:cổng/v1")
        # Every chat goes to this address, so it stays on this computer or the home network: a public host would
        # send the learner's conversations off the machine, which the app promises not to do.
        if url and not local_host(parts.hostname):
            raise ValueError("LM Studio phải chạy trên máy này hoặc trong mạng nội bộ")
        return url.rstrip("/")


def local_host(host: str) -> bool:
    """Whether every address the host name resolves to is this computer or a private network."""
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError, UnicodeError:
        return False
    addresses = {ipaddress.ip_address(info[4][0].split("%")[0]) for info in infos}
    return bool(addresses) and all(a.is_loopback or a.is_private or a.is_link_local for a in addresses)


class TranslateRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1000)


class NewPhrase(BaseModel):
    en: str = Field(min_length=1, max_length=500)
    vi: str = Field(default="", max_length=500)
    # The chat message it was saved from, so the review card can show where it came up.
    message_id: int | None = None


class ReviewAnswer(BaseModel):
    answer: str = Field(min_length=1, max_length=500)
    # A try at fixing the answer after the feedback, not the card's first answer.
    retry: bool = False


# The learner's time zone, in minutes east of UTC.
TZ = Query(default=0, ge=-840, le=840)


class ReviewGrade(BaseModel):
    grade: Literal["again", "hard", "good"]
