import os
import json
import ollama

WORK_DIR = "output_book"
DATA_FILE = os.path.join(WORK_DIR, "book_data.json")
PROMPTS_FILE = os.path.join(WORK_DIR, "image_prompts.txt")
TRANSLATION_MODEL = "gemma2:27b"  # Or "qwen3:8b"
BOOK_GENRE = "purana"  # "purana", "upanishad", or "kavya"

STYLES = {
    "purana": ("literary devotional Telugu (Granthika-Vyavaharika)", "Mysore/Tanjore classical Indian Puranic painting, no text"),
    "upanishad": ("precise philosophical Vedantic Telugu", "ancient Indian forest ashrama watercolor and ink, no text"),
    "kavya": ("poetic expressive Telugu (Sahitya shaili)", "classical Sanskrit Kavya fine art, palace garden, no text"),
}

tel_style, art_style = STYLES.get(BOOK_GENRE, STYLES["purana"])
data = json.load(open(DATA_FILE, encoding="utf-8"))

for key in sorted(data.keys()):
    entry = data[key]
    if entry.get("telugu_translation"):
        continue

    print(f"Translating {key}...")
    prompt = (
        f"You are a Sanskrit-to-Telugu scholar. Write in {tel_style}.\n"
        f"Devanagari:\n{entry['devanagari']}\n\nTelugu Lipi:\n{entry['telugu_lipi']}\n\n"
        f"Return valid JSON with keys: "
        f'"section_title" (short 4-7 word Telugu heading summarizing this section/adhyaya), '
        f'"telugu_translation" (verse-by-verse meaning in Telugu), '
        f'"telugu_summary" (2-sentence summary in Telugu), '
        f'"illustration_prompt" (English scene description in style: {art_style}).'
    )
    res = ollama.chat(
        model=TRANSLATION_MODEL,
        messages=[{"role": "user", "content": prompt}],
        format="json",
        options={"temperature": 0.3, "num_ctx": 8192},
    )
    parsed = json.loads(res["message"]["content"])
    entry.update(parsed)
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

with open(PROMPTS_FILE, "w", encoding="utf-8") as pf:
    for k, v in sorted(data.items()):
        pf.write(f"=== {k} ===\n{v.get('illustration_prompt', '')}\n\n")

ollama.generate(model=TRANSLATION_MODEL, prompt="", keep_alive=0)
print("Step 2 Complete!")
