import hashlib
import hmac
import os
import secrets
import time

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response
from pydantic import BaseModel, Field

from app.storage.db import access, database

router = APIRouter()


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def password(value, salt):
    return hashlib.scrypt(value.encode(), salt=salt.encode(), n=2**15, r=8, p=3,
                          maxmem=67108864).hex()


def current(iq: str = Cookie("")):
    with database() as q:
        row = q("select account from sessions where digest=? and expires>?", digest(iq), int(time.time())).fetchone()
        if not row:
            raise HTTPException(401, "Please sign in")
        return row["account"]


class Credentials(BaseModel):
    username: str = Field(pattern=r"^[a-zA-Z0-9_-]{3,32}$")
    password: str = Field(min_length=10, max_length=128)


@router.post("/auth/{mode}")
def login(mode: str, body: Credentials, response: Response):
    name = body.username.lower()
    with database() as q:
        if mode == "register":
            uid = secrets.token_hex(16)
            if not q("insert into accounts values(?,?,?) on conflict do nothing",
                     uid, name, password(body.password, uid)).rowcount:
                raise HTTPException(409, "Username taken")
        elif mode == "login":
            row = q("select * from accounts where username=?", name).fetchone()
            candidate = password(body.password, row["id"] if row else "missing")
            if not row or not hmac.compare_digest(candidate, row["password_hash"]):
                raise HTTPException(401, "Incorrect username or password")
            uid = row["id"]
        else:
            raise HTTPException(404)
        token = secrets.token_urlsafe(32)
        q("insert into sessions values(?,?,?)", digest(token), uid, int(time.time()) + 604800)
        response.set_cookie("iq", token, httponly=True, samesite="strict", max_age=604800,
                            secure=os.getenv("SECURE_COOKIES") == "1")
    return {"username": name}


@router.delete("/session")
def logout(response: Response, iq: str = Cookie("")):
    with database() as q:
        q("delete from sessions where digest=?", digest(iq))
    response.delete_cookie("iq")
    return {}


@router.post("/spaces/{space}/invite")
def invite(space: str, user=Depends(current)):
    token = secrets.token_urlsafe(24)
    with database() as q:
        access(q, user, space, True)
        q("insert into invites values(?,?,?)", digest(token), space, int(time.time()) + 86400)
    return {"code": token}


class Code(BaseModel):
    code: str = Field(max_length=100)


@router.post("/join")
def join(body: Code, user=Depends(current)):
    with database() as q:
        row = q("delete from invites where digest=? and expires>? returning space",
                digest(body.code.strip()), int(time.time())).fetchone()
        if not row:
            raise HTTPException(400, "Invalid or expired invitation")
        q("insert into members values(?,?) on conflict do nothing", row["space"], user)
        return {"id": row["space"]}
