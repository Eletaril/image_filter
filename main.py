from fastapi import FastAPI,  Request, File, UploadFile, Form
from fastapi.templating import Jinja2Templates
from PIL import Image, ImageFilter
from io import BytesIO
from fastapi.responses import StreamingResponse, HTMLResponse
import base64
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from fastapi.staticfiles import StaticFiles
from captcha.image import ImageCaptcha
from starlette.middleware.sessions import SessionMiddleware
import random
import string

# python -m uvicorn main:app --reload

app = FastAPI()

import os 
app.add_middleware(
    SessionMiddleware,
    secret_key=os.getenv("SECRET_KEY", "development-secret-key")
)

app.mount("/static", StaticFiles(directory="static"), name="static")

templates = Jinja2Templates(directory="templates")

def generate_captcha(request: Request):
    # Генерируем случайный код
    captcha_text = ''.join(
        random.choices(string.ascii_uppercase + string.digits, k=5)
    )

    # Сохраняем правильный ответ в сессии
    request.session["captcha_text"] = captcha_text

    # Создаём изображение CAPTCHA
    captcha_generator = ImageCaptcha(width=280, height=90)
    captcha_output = captcha_generator.generate(captcha_text)

    # Преобразуем изображение в Base64
    captcha_base64 = base64.b64encode(
        captcha_output.getvalue()
    ).decode("utf-8")

    return captcha_base64


def apply_median_filter(img, filter_strength):
    """Удаление шума медианным фильтром."""
    filter_size = filter_strength * 2 + 1

    return img.filter(
        ImageFilter.MedianFilter(size=filter_size)
    )

def apply_gaussian_filter(img, filter_strength):
    """Удаление шума гауссовским фильтром."""
    return img.filter(
        ImageFilter.GaussianBlur(radius=filter_strength)
    )

def apply_mean_filter(img, filter_strength):
    """Удаление шума усредняющим фильтром."""
    return img.filter(
        ImageFilter.BoxBlur(radius=filter_strength)
    )

def generate_graphs(original_img, filtered_img):
    """Создание графиков распределения цветов и изменений изображения."""

    original_array = np.array(original_img.convert("RGB"))
    image_array = np.array(filtered_img.convert("RGB"))

    # График распределения изменений изображения
    noise_array = np.abs(
        original_array.astype(np.int16) -
        image_array.astype(np.int16)
    )

    noise_values = noise_array.mean(axis=2)

    plt.figure(figsize=(8, 5))

    plt.hist(
        noise_values.ravel(),
        bins=256,
        range=(0, 256),
        color="purple",
        alpha=0.7
    )

    plt.title("Распределение изменений изображения")
    plt.xlabel("Величина изменения пикселя")
    plt.ylabel("Количество пикселей")
    plt.grid()

    noise_output = BytesIO()
    plt.savefig(noise_output, format="PNG")
    plt.close()

    noise_output.seek(0)

    noise_graph_base64 = base64.b64encode(
        noise_output.getvalue()
    ).decode("utf-8")

    # График распределения цветов
    plt.figure(figsize=(8, 5))

    colors = ["red", "green", "blue"]

    for i, color in enumerate(colors):
        plt.hist(
            image_array[:, :, i].ravel(),
            bins=256,
            range=(0, 256),
            color=color,
            alpha=0.4,
            label=color
        )

    plt.title("Распределение цветов изображения")
    plt.xlabel("Значение цвета")
    plt.ylabel("Количество пикселей")
    plt.legend()
    plt.grid()

    graph_output = BytesIO()
    plt.savefig(graph_output, format="PNG")
    plt.close()

    graph_output.seek(0)

    graph_base64 = base64.b64encode(
        graph_output.getvalue()
    ).decode("utf-8")

    return graph_base64, noise_graph_base64

@app.get("/")
def read_root(request: Request):
    captcha_base64 = generate_captcha(request)

    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "captcha_image": captcha_base64
        }
    )

@app.post("/upload")
async def upload_image(
    request: Request,
    image: UploadFile = File(...),
    filter_strength: int = Form(...),
    filter_method: str = Form("median"),
    captcha: str = Form(...)
):
    if captcha.upper() != request.session.get("captcha_text"):
        captcha_base64 = generate_captcha(request)

        return templates.TemplateResponse(
            request=request,
            name="index.html",
            context={
                "error": "Неверная CAPTCHA. Попробуйте ещё раз.",
                "captcha_image": captcha_base64
            }
        )

    contents = await image.read()

    if len(contents) > 10 * 1024 * 1024:
        captcha_base64 = generate_captcha(request)

        return templates.TemplateResponse(
            request=request,
            name="index.html",
            context={
                "error": "Размер изображения не должен превышать 10 МБ.",
                "captcha_image": captcha_base64
            }
        )

    try:
        img = Image.open(BytesIO(contents))
        img.verify()

        if img.format not in ["JPEG", "PNG", "WEBP"]:
            raise ValueError("Неподдерживаемый формат изображения")
        
    except Exception:
        captcha_base64 = generate_captcha(request)

        return templates.TemplateResponse(
            request=request,
            name="index.html",
            context={
                "error": "Ошибка: загруженный файл не является изображением!",
                "captcha_image": captcha_base64
            }
        )

    img = Image.open(BytesIO(contents))

    original_base64 = base64.b64encode(
        contents
    ).decode("utf-8")

    img = img.convert("RGB")

    comparison_images = {}
    comparison_graphs = {}

    if filter_method == "median":
        filtered_img = apply_median_filter(img, filter_strength)

    elif filter_method == "gaussian":
        filtered_img = apply_gaussian_filter(img, filter_strength)

    elif filter_method == "mean":
        filtered_img = apply_mean_filter(img, filter_strength)

    elif filter_method == "compare":
        methods = {
            "Медианный фильтр": apply_median_filter(img, filter_strength),
            "Гауссовский фильтр": apply_gaussian_filter(img, filter_strength),
            "Усредняющий фильтр": apply_mean_filter(img, filter_strength)
        }

        filtered_img = methods["Медианный фильтр"]

        for method_name, method_image in methods.items():

            # Сохраняем обработанное изображение
            comparison_output = BytesIO()
            method_image.save(comparison_output, format="PNG")

            comparison_images[method_name] = base64.b64encode(
                comparison_output.getvalue()
            ).decode("utf-8")

            # Создаём графики для текущего метода
            graph_base64, noise_graph_base64 = generate_graphs(
                img,
                method_image
            )

            comparison_graphs[method_name] = {
                "graph": graph_base64,
                "noise_graph": noise_graph_base64
            }

    image_array = np.array(filtered_img.convert("RGB"))

    original_array = np.array(img.convert("RGB"))

    noise_array = np.abs(
        original_array.astype(np.int16) -
        image_array.astype(np.int16)
    )

    noise_values = noise_array.mean(axis=2)

    plt.figure(figsize=(8, 5))

    plt.hist(
        noise_values.ravel(),
        bins=256,
        range=(0, 256),
        color="purple",
        alpha=0.7
    )

    plt.title("Распределение изменений изображения")
    plt.xlabel("Величина изменения пикселя")
    plt.ylabel("Количество пикселей")
    plt.grid()

    noise_output = BytesIO()

    plt.savefig(noise_output, format="PNG")
    plt.close()

    noise_output.seek(0)

    noise_graph_base64 = base64.b64encode(
        noise_output.getvalue()
    ).decode("utf-8")

    plt.figure(figsize=(8, 5))

    colors = ["red", "green", "blue"]

    for i, color in enumerate(colors):
        plt.hist(
            image_array[:, :, i].ravel(),
            bins=256,
            range=(0, 256),
            color=color,
            alpha=0.4,
            label=color
        )

    plt.title("Распределение цветов изображения")
    plt.xlabel("Значение цвета")
    plt.ylabel("Количество пикселей")
    plt.legend()
    plt.grid()

    # Сохраняем график в буфер
    graph_output = BytesIO()

    plt.savefig(graph_output, format="PNG")
    plt.close()

    graph_output.seek(0)

    # Преобразуем график в Base64
    graph_base64 = base64.b64encode(
        graph_output.getvalue()
    ).decode("utf-8")

    output = BytesIO()
    filtered_img.save(output, format="PNG")

    image_base64 = base64.b64encode(
        output.getvalue()
    ).decode("utf-8")

    captcha_base64 = generate_captcha(request)

    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "original_image": original_base64,
            "original_media_type": image.content_type or "image/png",
            "result_image": image_base64,
            "filter_strength": filter_strength,
            "graph_image": graph_base64,
            "noise_graph": noise_graph_base64,
            "captcha_image": captcha_base64,
            "comparison_images": comparison_images,
            "comparison_graphs": comparison_graphs
        }
    )