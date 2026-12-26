from collections.abc import Generator
import re
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.db import Base, get_db
from app.main import app
from app.models import Patient, User
from app.security import hash_password
from app.services.chat import FakeChatWordsmith, get_chat_wordsmith
from app.services.extractor import FakePrescriptionExtractor, get_extractor
from app.services.summaries import FakeSummaryWordsmith, get_wordsmith


@pytest.fixture()
def db_session(tmp_path) -> Generator[Session, None, None]:
    db_file = tmp_path / "test_pvb.db"
    engine = create_engine(
        f"sqlite:///{db_file}", connect_args={"check_same_thread": False}, future=True
    )
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        engine.dispose()


@pytest.fixture()
def test_upload_dir(tmp_path, monkeypatch):
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr("app.routes.staff.UPLOAD_DIR", upload_dir)
    monkeypatch.setattr("app.routes.photos.UPLOAD_DIR", upload_dir)
    return upload_dir


@pytest.fixture()
def client(db_session: Session, test_upload_dir) -> Generator[TestClient, None, None]:
    def _override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_extractor] = lambda: FakePrescriptionExtractor()
    app.dependency_overrides[get_wordsmith] = lambda: FakeSummaryWordsmith()
    app.dependency_overrides[get_chat_wordsmith] = lambda: FakeChatWordsmith()
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture()
def seeded_users(db_session: Session) -> dict[str, User]:
    p1 = Patient(full_name="Patient Alpha", preferred_language="pa_gurmukhi", phone_fake="00000-00001")
    p2 = Patient(full_name="Patient Beta", preferred_language="hi", phone_fake="00000-00002")
    db_session.add_all([p1, p2])
    db_session.flush()

    staff = User(username="staff_test", password_hash=hash_password("pw"), role="staff")
    doctor = User(username="doctor_test", password_hash=hash_password("pw"), role="doctor")
    u_p1 = User(
        username="patient_a",
        password_hash=hash_password("pw"),
        role="patient",
        patient_id=p1.id,
    )
    u_p2 = User(
        username="patient_b",
        password_hash=hash_password("pw"),
        role="patient",
        patient_id=p2.id,
    )
    db_session.add_all([staff, doctor, u_p1, u_p2])
    db_session.commit()
    return {"staff": staff, "doctor": doctor, "patient_a": u_p1, "patient_b": u_p2}


def extract_csrf(html: str) -> str:
    match = re.search(r'name="csrf_token"\s+value="([^"]+)"', html)
    assert match, "CSRF token not found in HTML"
    return match.group(1)


def login_as(client: TestClient, username: str, password: str = "pw") -> str:
    page = client.get("/login")
    csrf = extract_csrf(page.text)
    resp = client.post(
        "/login",
        data={"username": username, "password": password, "csrf_token": csrf},
        follow_redirects=False,
    )
    assert resp.status_code == 303
    return resp.headers.get("location", "")
