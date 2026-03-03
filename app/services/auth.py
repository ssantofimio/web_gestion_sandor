from sqlalchemy.orm import Session
from app.models.user import AuthUser
from app.core.security import verify_password

def authenticate_user(db: Session, username: str, password: str):
    user = db.query(AuthUser).filter(AuthUser.username == username).first()
    if not user:
        return False
    if not verify_password(password, user.password):
        return False
    return user

def get_user_by_username(db: Session, username: str):
    return db.query(AuthUser).filter(AuthUser.username == username).first()
