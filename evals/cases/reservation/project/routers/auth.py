from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy import select
from typing import Annotated
from fastapi.security import OAuth2PasswordRequestForm
from database import SessionDep
from models import UserDB
from schemas import User, UserCreate
from security import hash_password
from schemas import Token, User, UserCreate
from security import CurrentUser,create_access_token, hash_password, verify_password


router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=User, status_code=201)
def register(data: UserCreate, session: SessionDep) -> UserDB:
    existing = session.scalar(select(UserDB).where(UserDB.email == data.email))
    if existing is not None:
        raise HTTPException(status_code=409, detail="Email already registered")
    user = UserDB(email=data.email, hashed_password = hash_password(data.password))
    session.add(user)
    session.commit()
    return user


@router.post("/login")
def login(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    session: SessionDep,
) -> Token:
    user = session.scalar(select(UserDB).where(UserDB.email == form_data.username))
    if user is None or not verify_password(form_data.password, user.hashed_password):
        raise HTTPException(
            status_code=401,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return Token(access_token=create_access_token(user.id), token_type="bearer")

@router.get("/me", response_model=User)
def read_me(current_user: CurrentUser) -> UserDB:
    return current_user