import os
import glob
import json
import cv2
import pymupdf
import ollama
from indic_transliteration import sanscript
from indic_transliteration.sanscript import transliterate

INPUT_DIR = "F:\\ConvertedPDFs\\Input\\"   # Drop any number of PDFs here!
OUTPUT_ROOT = "F:\\ConvertedPDFs\\output_books"
OCR_MODEL = "qwen2.5vl:7b"
MAX_PAGES = 5  # Set to None to process every page of every PDF

os.makedirs(INPUT_DIR, exist_ok=True)
os.makedirs(OUTPUT_ROOT, exist_ok=True)

pdf_files = sorted(glob.glob(os.path.join(INPUT_DIR, "*.pdf")))
if not pdf_files:
    print(f"Place one or more PDFs inside '{INPUT_DIR}\\' and re-run.")
    exit()

for pdf_path in pdf_files:
    book_name = os.path.splitext(os.path.basename(pdf_path))[0]
    work_dir = os.path.join(OUTPUT_ROOT, book_name)
    pages_dir = os.path.join(work_dir, "cleaned_pages")
    data_file = os.path.join(work_dir, "book_data.json")
    os.makedirs(pages_dir, exist_ok=True)

    data = json.load(open(data_file, encoding="utf-8")) if os.path.exists(data_file) else {}
    doc = pymupdf.open(pdf_path)
    total = len(doc) if MAX_PAGES is None else min(len(doc), MAX_PAGES)
    print(f"\n=== Processing Book: {book_name} ({total} pages) ===")

    for i in range(total):
        key = f"page_{i+1:04d}"
        img_path = os.path.join(pages_dir, f"{key}.png")

        if not os.path.exists(img_path):
            pix = doc.load_page(i).get_pixmap(dpi=250)
            if i == 0:
                # Save Page 1 in full color so original cover artwork/borders are retained
                pix.save(img_path)
            else:
                tmp = os.path.join(pages_dir, f"tmp_{key}.png")
                pix.save(tmp)
                img = cv2.imread(tmp, cv2.IMREAD_GRAYSCALE)
                denoised = cv2.fastNlMeansDenoising(img, None, h=12)
                enhanced = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(8, 8)).apply(denoised)
                cv2.imwrite(img_path, enhanced)
                os.remove(tmp)
            print(f"  Prepared {key}")

        if data.get(key, {}).get("ocr_done"):
            continue

        print(f"  Vision OCR on {key}...")
        if i == 0:
            prompt = (
                "This is the COVER PAGE of a book. Extract all title, subtitle, author, "
                "and publisher text visible on the cover (whether Sanskrit, Hindi, or English). "
                "Return valid JSON with keys: "
                '"cover_title" (main title), "cover_subtitle" (subtitle/genre), "cover_author" (author/editor/publisher).'
            )
        else:
            prompt = (
                "Transcribe this scanned book page accurately. Separate Sanskrit verses from Hindi/English prose. "
                "Ignore page numbers and running headers. Mark illegible syllables as [?]. "
                "Return valid JSON with keys: "
                '"sanskrit_verses" (list of strings, each string one complete Sanskrit verse in Devanagari; empty list if none), '
                '"prose_text" (any Hindi or English commentary/intro text on the page; empty string if none).'
            )

        res = ollama.chat(
            model=OCR_MODEL,
            messages=[{"role": "user", "content": prompt, "images": [img_path]}],
            format="json",
            options={"temperature": 0.1, "num_ctx": 8192},
        )
        parsed = json.loads(res["message"]["content"])

        if i == 0:
            data[key] = {
                "is_cover": True,
                "cover_image": os.path.abspath(img_path),
                "cover_title": parsed.get("cover_title", book_name),
                "cover_subtitle": parsed.get("cover_subtitle", ""),
                "cover_author": parsed.get("cover_author", ""),
                "ocr_done": True,
            }
        else:
            verses = parsed.get("sanskrit_verses", [])
            verse_objs = []
            for v in verses:
                if v.strip():
                    verse_objs.append({
                        "devanagari": v.strip(),
                        "telugu_lipi": transliterate(v.strip(), sanscript.DEVANAGARI, sanscript.TELUGU),
                    })
            data[key] = {
                "is_cover": False,
                "verses": verse_objs,
                "prose_text": parsed.get("prose_text", "").strip(),
                "ocr_done": True,
            }

        with open(data_file, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

ollama.generate(model=OCR_MODEL, prompt="", keep_alive=0)
print("\nStep 1 Complete for all books!")
