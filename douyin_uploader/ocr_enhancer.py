import re
import os
from typing import List, Tuple, Optional

try:
    import pytesseract
    from PIL import Image
    TESSERACT_AVAILABLE = True
except Exception:
    pytesseract = None
    Image = None
    TESSERACT_AVAILABLE = False

try:
    import cv2
    import numpy as np
    CV2_AVAILABLE = True
except Exception:
    cv2 = None
    np = None
    CV2_AVAILABLE = False

try:
    from rapidocr_onnxruntime import RapidOCR
    RAPIDOCR_AVAILABLE = True
    rapid_ocr_engine = RapidOCR()
except Exception:
    RAPIDOCR_AVAILABLE = False
    rapid_ocr_engine = None


def _ocr_tesseract_basic(image_path: str) -> str:
    if not TESSERACT_AVAILABLE:
        return ""
    try:
        img = Image.open(image_path)
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        w, h = img.size
        img2x = img.resize((max(1, w * 2), max(1, h * 2)))
        gray2x = img2x.convert("L")
        bin2x = gray2x.point(lambda x: 0 if x < 160 else 255, "1")
        candidates = []
        candidates.append(pytesseract.image_to_string(img2x, lang="chi_sim+eng", config="--psm 6"))
        candidates.append(pytesseract.image_to_string(gray2x, lang="chi_sim+eng", config="--psm 6"))
        candidates.append(pytesseract.image_to_string(bin2x, lang="chi_sim+eng", config="--psm 6"))
        candidates.append(pytesseract.image_to_string(bin2x, lang="chi_sim+eng", config="--psm 11"))
        best = ""
        best_score = 0
        for t in candidates:
            if not t:
                continue
            cn = re.findall(r"[\u4e00-\u9fff]+", t)
            score = len("".join(cn))
            if score > best_score:
                best_score = score
                best = t
        return best or ""
    except Exception:
        return ""


def _ocr_tesseract_plain(image_path: str) -> str:
    text = _ocr_tesseract_basic(image_path)
    if not text:
        return ""
    cleaned = re.findall(r"[\u4e00-\u9fffA-Za-z0-9.%]+", text)
    return " ".join(cleaned)


def _preprocess_opencv(image_path: str) -> List[Tuple[str, str, any]]:
    if not CV2_AVAILABLE:
        return []
    try:
        img = cv2.imread(image_path)
        if img is None:
            return []
        results = []
        h, w = img.shape[:2]
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        blur = cv2.GaussianBlur(gray, (3, 3), 0)
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        enhanced = clahe.apply(blur)
        _, binary_fixed = cv2.threshold(enhanced, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        adaptive = cv2.adaptiveThreshold(
            enhanced, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 11, 2
        )
        kernel = np.ones((2, 2), np.uint8)
        dilated = cv2.dilate(adaptive, kernel, iterations=1)
        canny = cv2.Canny(enhanced, 50, 150)
        kernel3 = np.array([[-1, -1, -1], [-1, 9, -1], [-1, -1, -1]], dtype=np.float32)
        sharpened = cv2.filter2D(enhanced, -1, kernel3)
        resized = cv2.resize(enhanced, (w * 2, h * 2), interpolation=cv2.INTER_CUBIC)
        resized_binary = cv2.resize(binary_fixed, (w * 2, h * 2), interpolation=cv2.INTER_CUBIC)
        images_to_process = [
            ("original_gray", enhanced),
            ("otsu_binary", binary_fixed),
            ("adaptive", adaptive),
            ("dilated", dilated),
            ("sharpened", sharpened),
            ("resized", resized),
            ("resized_binary", resized_binary),
        ]
        for name, processed in images_to_process:
            pil_img = Image.fromarray(processed)
            results.append((name, "pil", pil_img))
        return results
    except Exception:
        return []


def _ocr_tesseract_enhanced(image_path: str) -> Tuple[str, str]:
    if not TESSERACT_AVAILABLE:
        return "", "tesseract_unavailable"
    try:
        img = Image.open(image_path)
        if img.mode not in ("RGB", "L"):
            img = img.convert("RGB")
        pil_images = []
        pil_images.append(("original", img))
        w, h = img.size
        img2x = img.resize((max(1, w * 2), max(1, h * 2)), Image.LANCZOS)
        gray2x = img2x.convert("L")
        bin2x = gray2x.point(lambda x: 0 if x < 160 else 255, "1")
        pil_images.append(("2x_upscaled", img2x))
        pil_images.append(("2x_gray", gray2x))
        pil_images.append(("2x_binary", bin2x))
        if CV2_AVAILABLE:
            cv2_preprocessed = _preprocess_opencv(image_path)
            pil_images.extend(cv2_preprocessed)
        psm_modes = ["6", "7", "8", "11", "13"]
        lang = "chi_sim+eng"
        candidates = []
        for name, source, img_data in pil_images:
            for psm in psm_modes:
                try:
                    if source == "pil":
                        text = pytesseract.image_to_string(img_data, lang=lang, config=f"--psm {psm}")
                    elif source == "cv2":
                        _, buffer = cv2.imencode('.png', img_data)
                        from io import BytesIO
                        pil_img = Image.open(BytesIO(buffer.tobytes()))
                        text = pytesseract.image_to_string(pil_img, lang=lang, config=f"--psm {psm}")
                    else:
                        continue
                    if text:
                        candidates.append((name, psm, text))
                except Exception:
                    continue
        best = ""
        best_score = 0
        best_info = ""
        for name, psm, t in candidates:
            if not t:
                continue
            cn = re.findall(r"[\u4e00-\u9fff]+", t)
            score = len("".join(cn))
            alpha_count = len(re.findall(r"[A-Za-z]", t))
            total_chars = len(re.findall(r"[\u4e00-\u9fffA-Za-z0-9]", t))
            english_ratio = alpha_count / total_chars if total_chars > 0 else 0
            final_score = score - (english_ratio * score * 0.3)
            if final_score > best_score:
                best_score = final_score
                best = t
                best_info = f"{name}_psm{psm}"
        return best or "", best_info
    except Exception as e:
        return "", f"error_{str(e)}"


def _ocr_rapidocr(image_path: str) -> Tuple[str, str]:
    if not RAPIDOCR_AVAILABLE:
        return "", "rapidocr_unavailable"
    try:
        result, elapse = rapid_ocr_engine(image_path)
        if not result:
            return "", "rapidocr_no_result"
        texts = []
        for line in result:
            text = line[1]
            if text:
                texts.append(text)
        full_text = "\n".join(texts)
        return full_text, f"rapidocr_{len(result)}_lines"
    except Exception as e:
        return "", f"rapidocr_error_{str(e)}"


def _select_best_result(results: List[Tuple[str, str, str]]) -> Tuple[str, str]:
    if not results:
        return "", "no_results"
    best = ""
    best_score = 0
    best_method = ""
    for method, info, text in results:
        if not text:
            continue
        cn = re.findall(r"[\u4e00-\u9fff]+", text)
        chinese_text = "".join(cn)
        score = len(chinese_text)
        alpha_count = len(re.findall(r"[A-Za-z]", text))
        total_chars = len(re.findall(r"[\u4e00-\u9fffA-Za-z0-9]", text))
        english_ratio = alpha_count / total_chars if total_chars > 0 else 0
        final_score = score - (english_ratio * score * 0.3)
        if score > 0 and english_ratio > 0.7:
            final_score = score * 0.2
        if final_score > best_score:
            best_score = final_score
            best = text
            best_method = f"{method}_{info}"
    return best, best_method


def extract_text(image_path: str, use_enhanced: bool = True) -> str:
    if not os.path.exists(image_path):
        return ""
    results = []
    tesseract_plain = _ocr_tesseract_plain(image_path)
    if tesseract_plain:
        results.append(("tesseract_plain", "basic", tesseract_plain))
    if use_enhanced:
        tesseract_enhanced, tesseract_info = _ocr_tesseract_enhanced(image_path)
        if tesseract_enhanced:
            results.append(("tesseract_enhanced", tesseract_info, tesseract_enhanced))
        rapid_text, rapid_info = _ocr_rapidocr(image_path)
        if rapid_text:
            results.append(("rapidocr", rapid_info, rapid_text))
    best_text, best_method = _select_best_result(results)
    return best_text


def extract_plain(image_path: str, use_enhanced: bool = True) -> str:
    text = extract_text(image_path, use_enhanced)
    if not text:
        return ""
    cleaned = re.findall(r"[\u4e00-\u9fffA-Za-z0-9.%℃厘米毫米米cmkg克斤码]+", text)
    return " ".join(cleaned)


if __name__ == "__main__":
    import sys
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

    print("=" * 60)
    print("OCR 增强版测试")
    print(f"Tesseract可用: {TESSERACT_AVAILABLE}")
    print(f"OpenCV可用: {CV2_AVAILABLE}")
    print(f"RapidOCR可用: {RAPIDOCR_AVAILABLE}")
    print("=" * 60)

    test_images = [
        r"E:\Uku\灵朗\7_item_162460035\main_1.jpeg",
        r"E:\Uku\灵朗\7_item_162460035\detail_1.jpeg",
    ]

    for img_path in test_images:
        if not os.path.exists(img_path):
            print(f"\n[跳过] 文件不存在: {img_path}")
            continue
        print(f"\n{'='*60}")
        print(f"图片: {img_path}")
        print("=" * 60)

        print("\n[1] 原始Tesseract (基础版):")
        basic = _ocr_tesseract_plain(img_path)
        print(f"    {basic[:100]}..." if len(basic) > 100 else f"    {basic}")

        print("\n[2] 增强版Tesseract + RapidOCR:")
        enhanced = extract_plain(img_path, use_enhanced=True)
        print(f"    {enhanced[:100]}..." if len(enhanced) > 100 else f"    {enhanced}")
