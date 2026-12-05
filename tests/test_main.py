import sys
from pathlib import Path

# Добавляем корневую папку проекта в пути поиска Python
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient
from main import app

client = TestClient(app)


def test_home_page():
    response = client.get("/")

    assert response.status_code == 200
    assert "data:image/png;base64," in response.text

import main


def fake_generate_captcha(request):
    request.session["captcha_text"] = "ABCDE"
    return "dGVzdA=="


def test_wrong_captcha(monkeypatch):
    monkeypatch.setattr(main, "generate_captcha", fake_generate_captcha)

    response = client.get("/")

    response = client.post(
        "/upload",
        data={
            "filter_strength": 1,
            "captcha": "WRONG"
        },
        files={
            "image": ("test.png", b"test", "image/png")
        }
    )

    assert response.status_code == 200
    assert "Неверная CAPTCHA" in response.text

from io import BytesIO
from PIL import Image


def test_successful_upload(monkeypatch):
    monkeypatch.setattr(main, "generate_captcha", fake_generate_captcha)

    # Создаём небольшое тестовое изображение
    buffer = BytesIO()
    Image.new("RGB", (20, 20), color="red").save(buffer, format="PNG")
    image_bytes = buffer.getvalue()

    # Создаём сессию с правильной CAPTCHA
    client.get("/")

    response = client.post(
        "/upload",
        data={
            "filter_strength": 1,
            "captcha": "ABCDE"
        },
        files={
            "image": ("test.png", image_bytes, "image/png")
        }
    )

    assert response.status_code == 200
    assert "data:image/png;base64," in response.text

def test_unsupported_format(monkeypatch):
    monkeypatch.setattr(main, "generate_captcha", fake_generate_captcha)

    client.get("/")

    response = client.post(
        "/upload",
        data={
            "filter_strength": 1,
            "captcha": "ABCDE"
        },
        files={
            "image": ("test.txt", b"This is not an image", "text/plain")
        }
    )

    assert response.status_code == 200
    assert "загруженный файл не является изображением!" in response.text

def test_file_too_large(monkeypatch):
    monkeypatch.setattr(main, "generate_captcha", fake_generate_captcha)

    client.get("/")

    response = client.post(
        "/upload",
        data={
            "filter_strength": 1,
            "captcha": "ABCDE"
        },
        files={
            "image": (
                "large.png",
                b"x" * (10 * 1024 * 1024 + 1),
                "image/png"
            )
        }
    )

    assert response.status_code == 200
    assert "Размер изображения не должен превышать 10 МБ." in response.text