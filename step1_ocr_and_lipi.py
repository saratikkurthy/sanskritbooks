import os
import json
import cv2
import pymupdf
import ollama
from indic_transliteration import sanscript
from indic_transliteration.sanscript import transliterate

INPUT_PDF = "C:\\Users\\ishar\\Downloads\\Telegram Desktop\\Gitagovinda_Vol 1.pdf"
WORK_DIR = "output_book"
PAGES_DIR = os.path.join(WORK_DIR, "cleaned_pages")
DATA_FILE = os.path.join(WORK_DIR, "book_data.json")
OCR_MODEL = "qwen2.5vl:7b"
MAX_PAGES = 20  # Change to None for full book

os.makedirs(PAGES_DIR, exist_ok=True)
data = json.load(open(DATA_FILE, encoding="utf-8")) if os.path.exists(DATA_FILE) else {}

doc = pymupdf.open(INPUT_PDF)
total = len(doc) if MAX_PAGES is None else min(len(doc), MAX_PAGES)

for i in range(total):
    key = f"page_{i+1:04d}"
    img_path = os.path.join(PAGES_DIR, f"{key}.png")

    if not os.path.exists(img_path):
        pix = doc.load_page(i).get_pixmap(dpi=250)
        tmp = os.path.join(PAGES_DIR, f"tmp_{key}.png")
        pix.save(tmp)
        img = cv2.imread(tmp, cv2.IMREAD_GRAYSCALE)
        denoised = cv2.fastNlMeansDenoising(img, None, h=12)
        enhanced = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8)).apply(denoised)
        cv2.imwrite(img_path, enhanced)
        os.remove(tmp)
        print(f"Cleaned {key}")

    if not data.get(key, {}).get("devanagari"):
        print(f"OCR {key}...")
        prompt = (
            "Transcribe ONLY the Sanskrit verses in accurate Unicode Devanagari. "
            "Ignore page numbers and headers. Preserve dandas and verse numbers. "
            "Mark illegible syllables as [?]. Output ONLY Devanagari text."
        )
        res = ollama.chat(
            model=OCR_MODEL,
            messages=[{"role": "user", "content": prompt, "images": [img_path]}],
            options={"temperature": 0.1, "num_ctx": 8192},
        )

        dev = res["message"]["content"].strip()
        tel = transliterate(dev, sanscript.DEVANAGARI, sanscript.TELUGU)
        data[key] = {"devanagari": dev, "telugu_lipi": tel}
        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

ollama.generate(model=OCR_MODEL, prompt="", keep_alive=0)
print("Step 1 Complete!")
