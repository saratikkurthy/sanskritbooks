import os
import json
import base64
import cv2
import pymupdf
import ollama
from indic_transliteration import sanscript
from indic_transliteration.sanscript import transliterate
from playwright.sync_api import sync_playwright

# ================= CONFIGURATION =================
INPUT_PDF = "source_scan.pdf"
WORK_DIR = "output_book"
PAGES_DIR = os.path.join(WORK_DIR, "cleaned_pages")
IMAGES_DIR = os.path.join(WORK_DIR, "illustrations")
DATA_FILE = os.path.join(WORK_DIR, "book_data.json")
FINAL_PDF = os.path.join(WORK_DIR, "Final_Telugu_Sanskrit_Book.pdf")

# Select Genre: "purana", "upanishad", or "kavya"
BOOK_GENRE = "purana"

# Local Ollama Models (Fits easily in 64 GB RAM)
OCR_MODEL = "qwen2.5vl:7b"
TRANSLATION_MODEL = "gemma2:27b"  # Or switch to "qwen3:8b" for faster runs

# Test on first 3 pages first! Change to None to run the entire book.
MAX_PAGES_TO_PROCESS = 3

# Generate 1 illustration every N pages
ILLUSTRATE_EVERY_N_PAGES = 5

# Optional: Set True + add OPENAI_API_KEY env var for fast ~$2.50 cloud art,
# or leave False to export all prompts to image_prompts.txt for free local ComfyUI/Flux generation.
USE_OPENAI_IMAGE_API = False
# =================================================

GENRE_PROFILES = {
    "purana": {
        "telugu_style": (
            "Write in traditional, devotional, and lucid literary Telugu (Granthika-Vyavaharika blend) "
            "suitable for Puranic storytelling. Preserve sacred epithets and narrative flow."
        ),
        "art_style": (
            "Classical Indian Puranic miniature and Mysore/Tanjore painting style, rich temple gold accents, "
            "celestial lighting, traditional iconography, serene spiritual atmosphere, no text in image."
        ),
    },
    "upanishad": {
        "telugu_style": (
            "Write in precise, contemplative, philosophical Telugu suitable for Vedantic and Upanishadic discourse. "
            "Keep key Sanskrit philosophical terms (like Brahman, Atman, Prana) clear in Telugu script with exact meaning."
        ),
        "art_style": (
            "Meditative ancient Indian forest hermitage (Ashrama) aesthetic, soft dawn sunlight through banyan trees, "
            "sage and disciple contemplation, subtle cosmic symbolism, painterly watercolor and ink, no text in image."
        ),
    },
    "kavya": {
        "telugu_style": (
            "Write in graceful, poetic, and expressive literary Telugu (Sahitya shaili) that captures "
            "the rasa (emotional essence), metaphors (alankara), and aesthetic beauty of classical Sanskrit Kavya."
        ),
        "art_style": (
            "Lush classical Sanskrit Kavya fine art, romanticized ancient Indian palace gardens, monsoon clouds, "
            "lotus ponds, expressive classical Indian figures, rich poetic color palette, no text in image."
        ),
    },
}


def setup_dirs():
    os.makedirs(PAGES_DIR, exist_ok=True)
    os.makedirs(IMAGES_DIR, exist_ok=True)


def load_data():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_data(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


# ---------------- STAGE 1: FADED SCAN CLEANUP ----------------
def extract_and_clean_pages():
    print("Stage 1: Extracting and enhancing faded scan pages...")
    doc = pymupdf.open(INPUT_PDF)
    total = len(doc) if MAX_PAGES_TO_PROCESS is None else min(len(doc), MAX_PAGES_TO_PROCESS)
    cleaned_paths = []

    for i in range(total):
        out_path = os.path.join(PAGES_DIR, f"page_{i+1:04d}.png")
        cleaned_paths.append(out_path)
        if os.path.exists(out_path):
            continue

        # Render at 250 DPI for crisp Devanagari matras
        page = doc.load_page(i)
        pix = page.get_pixmap(dpi=250)
        temp_path = os.path.join(PAGES_DIR, f"temp_{i+1:04d}.png")
        pix.save(temp_path)

        # OpenCV cleanup for faded ink & yellowed paper bleed-through
        img = cv2.imread(temp_path, cv2.IMREAD_GRAYSCALE)
        denoised = cv2.fastNlMeansDenoising(img, None, h=12, templateWindowSize=7, searchWindowSize=21)
        clahe = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8))
        enhanced = clahe.apply(denoised)
        cv2.imwrite(out_path, enhanced)
        os.remove(temp_path)
        print(f"  Cleaned page {i+1}/{total}")

    return cleaned_paths


# ---------------- STAGE 2: VISION OCR (DEVANAGARI) ----------------
def run_vision_ocr(cleaned_paths, data):
    print(f"\nStage 2: Running Faded Scan OCR via {OCR_MODEL}...")
    ocr_prompt = (
        "You are an expert Sanskrit scholar transcribing an old scanned book page. "
        "Extract ONLY the Sanskrit verses/text in accurate Unicode Devanagari script. "
        "Ignore page numbers, running headers, and marginal smudges. "
        "Preserve verse numbers (e.g., ॥ १ ॥) and dandas (।, ॥). "
        "If any syllable is completely illegible due to damage, mark it as [?]. "
        "Output ONLY the clean Devanagari text with no commentary."
    )

    for idx, img_path in enumerate(cleaned_paths, start=1):
        key = f"page_{idx:04d}"
        if key in data and data[key].get("devanagari"):
            continue

        print(f"  OCR processing {key}...")
        response = ollama.chat(
            model=OCR_MODEL,
            messages=[
                {
                    "role": "user",
                    "content": ocr_prompt,
                    "images": [img_path],
                }
            ],
            options={"temperature": 0.1},
        )
        dev_text = response["message"]["content"].strip()
        data.setdefault(key, {})["devanagari"] = dev_text
        save_data(data)

    # Unload OCR model from RAM before loading 27B translator
    ollama.generate(model=OCR_MODEL, prompt="", keep_alive=0)


# ---------------- STAGE 3: DETERMINISTIC TELUGU LIPI ----------------
def convert_to_telugu_script(data):
    print("\nStage 3: Converting Devanagari to Telugu Lipi (100% lossless)...")
    for key, entry in data.items():
        if entry.get("devanagari") and not entry.get("telugu_lipi"):
            entry["telugu_lipi"] = transliterate(
                entry["devanagari"], sanscript.DEVANAGARI, sanscript.TELUGU
            )
    save_data(data)


# ---------------- STAGE 4: TELUGU TRANSLATION & SUMMARY ----------------
def translate_and_summarize(data):
    print(f"\nStage 4: Generating Telugu translation & summaries via {TRANSLATION_MODEL}...")
    profile = GENRE_PROFILES.get(BOOK_GENRE.lower(), GENRE_PROFILES["purana"])

    for idx, key in enumerate(sorted(data.keys()), start=1):
        entry = data[key]
        if not entry.get("devanagari") or entry.get("telugu_translation"):
            continue

        print(f"  Translating {key} ({BOOK_GENRE})...")
        prompt = f"""You are a master Sanskrit-to-Telugu scholar specializing in {BOOK_GENRE.upper()} literature.
{profile['telugu_style']}

Analyze the following Sanskrit passage (given in both Devanagari and Telugu script):

Devanagari:
{entry['devanagari']}

Telugu Script:
{entry['telugu_lipi']}

Return your response strictly in valid JSON with these three keys:
1. "telugu_translation": Verse-by-verse / paragraph-by-paragraph accurate meaning (Bhavartham) in rich Telugu.
2. "telugu_summary": A concise 2-3 sentence summary (Saramsam) of this page's message in Telugu.
3. "illustration_prompt": A vivid, detailed English visual scene description depicting the situation on this page for an artist. Style: {profile['art_style']}
"""
        response = ollama.chat(
            model=TRANSLATION_MODEL,
            messages=[{"role": "user", "content": prompt}],
            format="json",
            options={"temperature": 0.3, "num_ctx": 8192},
        )
        try:
            parsed = json.loads(response["message"]["content"])
            entry["telugu_translation"] = parsed.get("telugu_translation", "")
            entry["telugu_summary"] = parsed.get("telugu_summary", "")
            entry["illustration_prompt"] = parsed.get("illustration_prompt", "")
            save_data(data)
        except json.JSONDecodeError:
            print(f"  Warning: JSON parse retry needed on {key}")

    ollama.generate(model=TRANSLATION_MODEL, prompt="", keep_alive=0)


# ---------------- STAGE 5: ILLUSTRATIONS ----------------
def handle_illustrations(data):
    print("\nStage 5: Preparing situational illustrations...")
    prompts_log = os.path.join(WORK_DIR, "image_prompts.txt")

    with open(prompts_log, "w", encoding="utf-8") as pf:
        for idx, key in enumerate(sorted(data.keys()), start=1):
            if idx % ILLUSTRATE_EVERY_N_PAGES != 1:
                continue
            entry = data[key]
            prompt = entry.get("illustration_prompt", "")
            if not prompt:
                continue

            img_file = os.path.join(IMAGES_DIR, f"{key}_art.png")
            pf.write(f"=== {key} -> {img_file} ===\n{prompt}\n\n")

            if USE_OPENAI_IMAGE_API and not os.path.exists(img_file):
                from openai import OpenAI
                client = OpenAI()
                res = client.images.generate(
                    model="gpt-image-2.6",
                    prompt=prompt,
                    size="1024x1024",
                )
                img_bytes = base64.b64decode(res.data.b64_json)
                with open(img_file, "wb") as f:
                    f.write(img_bytes)
                print(f"  Generated cloud illustration for {key}")

            if os.path.exists(img_file):
                entry["image_path"] = os.path.abspath(img_file)

    save_data(data)
    print(f"  Saved all scene prompts to {prompts_log}")


# ---------------- STAGE 6: MULTI-SCRIPT PDF COMPILATION ----------------
def build_pdf(data):
    print("\nStage 6: Compiling multi-script book PDF via Chromium...")
    sections_html = []
    for key in sorted(data.keys()):
        entry = data[key]
        
    img_block = ""
    if entry.get("image_path") and os.path.exists(entry["image_path"]):
        img_uri = "file:///" + entry["image_path"].replace("\\", "/")
    img_block = f''
    sections_html.append(f"""
    {key.replace('_', ' ').upper()}
    {img_block}
    {entry.get('devanagari', '').replace(chr(10), '')}
    {entry.get('telugu_lipi', '').replace(chr(10), '')}
    భావార్థం (Translation)
    {entry.get('telugu_translation', '').replace(chr(10), '')}

    సారాంశం (Summary): {entry.get('telugu_summary', '')}


    """)
    full_html = f"""




    body {{ font-family: 'Noto Serif Telugu', serif; color: #1a1a1a; line-height: 1.65; }}
    .page-section {{ page-break-after: always; }}
    .section-header {{ font-size: 10pt; color: #777; border-bottom: 1px solid #ccc; margin-bottom: 12px; }}
    .art-box {{ text-align: center; margin: 12px 0 16px 0; }}
    .art-box img {{ max-width: 82%; max-height: 260px; border-radius: 6px; border: 1px solid #d4af37; }}
    .devanagari {{
    font-family: 'Noto Serif Devanagari', serif;
    font-size: 13.5pt;
    color: #4a1c1c;
    background: #fdf9f3;
    padding: 10px 14px;
    border-left: 3px solid #b8860b;
    margin-bottom: 10px;
    }}
    .telugu-lipi {{
    font-family: 'Noto Serif Telugu', serif;
    font-size: 13pt;
    color: #1c3b4a;
    background: #f4f9fc;
    padding: 10px 14px;
    border-left: 3px solid #2b6cb0;
    margin-bottom: 14px;
    }}
    .box-title {{ font-weight: bold; font-size: 11.5pt; color: #8b0000; margin-bottom: 4px; }}
    .telugu-meaning {{ font-size: 11.5pt; text-align: justify; margin-bottom: 14px; }}
    .summary-box {{
    font-size: 10.5pt;
    background: #f7f7f7;
    padding: 10px 12px;
    border-radius: 4px;
    border: 1px solid #ddd;
    }}
    {''.join(sections_html)}
    """
    html_file = os.path.join(WORK_DIR, "book_preview.html")
    with open(html_file, "w", encoding="utf-8") as f:
        f.write(full_html)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto("file:///" + os.path.abspath(html_file).replace("\\", "/"), wait_until="networkidle")
        page.pdf(path=FINAL_PDF,format="A4", print_background=True,
                 margin={"top": "20mm", "bottom": "20mm", "left": "18mm", "right": "18mm"},)
        browser.close()
        print(f"Done! Book saved to: {FINAL_PDF}")
    if name == "main":
        setup_dirs()
        book_data = load_data()
        pages = extract_and_clean_pages()
        run_vision_ocr(pages, book_data)
        convert_to_telugu_script(book_data)
        translate_and_summarize(book_data)
        handle_illustrations(book_data)
        build_pdf(book_data)