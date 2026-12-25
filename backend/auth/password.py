from pwdlib import PasswordHash


# Initialize secure password hashing
password_hash = PasswordHash.recommended()


def hash_password(password: str) -> str:
    """
    Hash a plain-text password before storing it.
    """
    return password_hash.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    """
    Verify the entered password against the stored hash.
    """
    return password_hash.verify(password, hashed_password)