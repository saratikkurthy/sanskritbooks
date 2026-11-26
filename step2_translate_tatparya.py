import os
import glob
import json
import ollama

OUTPUT_ROOT = "F:\\ConvertedPDFs\\output_books\\"
TRANSLATION_MODEL = "gemma2:27b"  # Or "qwen3:8b" for faster runs

for book_dir in sorted(glob.glob(os.path.join(OUTPUT_ROOT, "*"))):
    data_file = os.path.join(book_dir, "book_data.json")
    if not os.path.exists(data_file):
        continue

    data = json.load(open(data_file, encoding="utf-8"))
    prompts_file = os.path.join(book_dir, "image_prompts.txt")
    print(f"\n=== Translating Book: {os.path.basename(book_dir)} ===")

    for key in sorted(data.keys()):
        entry = data[key]
        if entry.get("translated_done"):
            continue

        # 1. Translate Cover Page text into Telugu
        if entry.get("is_cover"):
            print(f"  Translating Cover Page ({key})...")
            prompt = (
                "Translate these book cover details from Sanskrit/Hindi/English into dignified literary Telugu. "
                f"Title: {entry.get('cover_title', '')}\n"
                f"Subtitle: {entry.get('cover_subtitle', '')}\n"
                f"Author/Publisher: {entry.get('cover_author', '')}\n"
                'Return valid JSON with keys: "telugu_cover_title", "telugu_cover_subtitle", "telugu_cover_author".'
            )
            res = ollama.chat(
                model=TRANSLATION_MODEL,
                messages=[{"role": "user", "content": prompt}],
                format="json",
                options={"temperature": 0.2, "num_ctx": 4096},
            )
            entry.update(json.loads(res["message"]["content"]))
            entry["translated_done"] = True

        # 2. Translate Verses (Pratipadartham + Bhavartham + Summary) & Hindi/English Prose
        else:
            print(f"  Translating {key}...")
            verses_input = "\n\n".join(
                [f"Verse {idx+1}:\nDevanagari: {v['devanagari']}\nTelugu Lipi: {v['telugu_lipi']}"
                 for idx, v in enumerate(entry.get("verses", []))]
            )
            prose_input = entry.get("prose_text", "")

            prompt = f"""You are a master Sanskrit, Hindi, English, and Telugu scholar.
Auto-detect the genre (Purana, Upanishad, Kavya, Stotra, or general treatise) and match the appropriate literary Telugu style.

Sanskrit Verses on this page:
{verses_input if verses_input else "None"}

Hindi/English Prose on this page:
{prose_input if prose_input else "None"}

Return valid JSON with these exact keys:
1. "section_title": Short 4-7 word Telugu heading summarizing this page/section for the Table of Contents.
2. "verses_translated": A JSON list matching each Sanskrit verse in order, where each item has:
   - "word_by_word": Detailed Telugu word-by-word meaning (ప్రతిపదార్థం: Sanskrit word in Telugu script = Telugu meaning).
   - "bhavartham": Complete, lucid Telugu translation of the verse (భావార్థం).
   - "verse_summary": Concise 1-2 sentence summary of the verse's core message in Telugu (సారాంశం).
3. "telugu_prose": Accurate, natural literary Telugu translation of any Hindi/English prose on this page (empty string if none).
4. "illustration_prompt": Vivid English visual scene description depicting the situation on this page in classical Indian painting style (no text in image).
"""
            res = ollama.chat(
                model=TRANSLATION_MODEL,
                messages=[{"role": "user", "content": prompt}],
                format="json",
                options={"temperature": 0.3, "num_ctx": 8192},
            )
            parsed = json.loads(res["message"]["content"])
            entry["section_title"] = parsed.get("section_title", "")
            entry["telugu_prose"] = parsed.get("telugu_prose", "")
            entry["illustration_prompt"] = parsed.get("illustration_prompt", "")

            trans_list = parsed.get("verses_translated", [])
            for idx, v in enumerate(entry.get("verses", [])):
                if idx < len(trans_list):
                    v["word_by_word"] = trans_list[idx].get("word_by_word", "")
                    v["bhavartham"] = trans_list[idx].get("bhavartham", "")
                    v["verse_summary"] = trans_list[idx].get("verse_summary", "")

            entry["translated_done"] = True

        with open(data_file, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    with open(prompts_file, "w", encoding="utf-8") as pf:
        for k, v in sorted(data.items()):
            if not v.get("is_cover") and v.get("illustration_prompt"):
                pf.write(f"=== {k} ===\n{v['illustration_prompt']}\n\n")

ollama.generate(model=TRANSLATION_MODEL, prompt="", keep_alive=0)
print("\nStep 2 Complete for all books!")
