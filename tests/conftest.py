import os

import pytest

os.environ["DATABASE_URL"] = "sqlite+pysqlite:///:memory:"

from backend.database import Base, engine
from backend import models


@pytest.fixture(autouse=True)
def reset_database():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)
