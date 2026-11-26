import os
import json
from playwright.sync_api import sync_playwright

WORK_DIR = "output_book"
DATA_FILE = os.path.join(WORK_DIR, "book_data.json")
IMAGES_DIR = os.path.join(WORK_DIR, "illustrations")
HTML_FILE = os.path.join(WORK_DIR, "book_preview.html")
FINAL_PDF = os.path.join(WORK_DIR, "Final_Telugu_Sanskrit_Book.pdf")

os.makedirs(IMAGES_DIR, exist_ok=True)

with open(DATA_FILE, encoding="utf-8") as f:
    data = json.load(f)


def format_text(val):
    if isinstance(val, list):
        val = "<br/>".join(str(item) for item in val)
    elif val is None:
        val = ""
    else:
        val = str(val)
    return val.replace("\\n", "<br/>").replace("\n", "<br/>")


blocks = []

for key in sorted(data.keys()):
    e = data[key]
    art = os.path.join(IMAGES_DIR, f"{key}_art.png")
    img_path = os.path.abspath(art).replace("\\", "/")
    img_html = f'<div class="art"><img src="file:///{img_path}"/></div>' if os.path.exists(art) else ""

    dev = format_text(e.get("devanagari"))
    tel = format_text(e.get("telugu_lipi"))
    mean = format_text(e.get("telugu_translation"))
    summ = format_text(e.get("telugu_summary"))

    blocks.append(f"""
    <div class="page">
      <h4>{key.upper()}</h4>{img_html}
      <div class="dev">{dev}</div>
      <div class="tel">{tel}</div>
      <p><b>భావార్థం:</b><br/>{mean}</p>
      <div class="sum"><b>సారాంశం:</b> {summ}</div>
    </div>""")

html = f"""<!DOCTYPE html><html><head><meta charset="utf-8"/><style>
body {{ font-family: 'Noto Serif Telugu', serif; line-height: 1.65; }}
.page {{ page-break-after: always; }}
.art {{ text-align: center; margin: 10px 0; }}
.art img {{ max-width: 80%; max-height: 250px; border: 1px solid #c9a227; }}
.dev {{ font-family: 'Noto Serif Devanagari', serif; font-size: 13.5pt; background: #fdf9f3; padding: 10px; border-left: 3px solid #b8860b; margin-bottom: 8px; }}
.tel {{ font-size: 13pt; background: #f4f9fc; padding: 10px; border-left: 3px solid #2b6cb0; margin-bottom: 12px; }}
.sum {{ background: #f5f5f5; padding: 8px 12px; border: 1px solid #ddd; }}
</style></head><body>{''.join(blocks)}</body></html>"""

with open(HTML_FILE, "w", encoding="utf-8") as f:
    f.write(html)

with sync_playwright() as p:
    b = p.chromium.launch()
    page = b.new_page()
    page.goto("file:///" + os.path.abspath(HTML_FILE).replace("\\", "/"))
    page.pdf(
        path=FINAL_PDF,
        format="A4",
        print_background=True,
        margin={"top": "18mm", "bottom": "18mm", "left": "16mm", "right": "16mm"},
    )
    b.close()

print("Saved:", FINAL_PDF)
