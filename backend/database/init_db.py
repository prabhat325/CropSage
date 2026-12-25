from backend.database.db import engine, Base
from backend.database import models


def init_db():
    Base.metadata.create_all(bind=engine)
    print("CropSage database tables created successfully!")


if __name__ == "__main__":
    init_db()