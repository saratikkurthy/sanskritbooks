import os
import glob
import json
from playwright.sync_api import sync_playwright

OUTPUT_ROOT = "F:\\ConvertedPDFs\\output_books\\"

for book_dir in sorted(glob.glob(os.path.join(OUTPUT_ROOT, "*"))):
    data_file = os.path.join(book_dir, "book_data.json")
    if not os.path.exists(data_file):
        continue

    book_name = os.path.basename(book_dir)
    images_dir = os.path.join(book_dir, "illustrations")
    html_file = os.path.join(book_dir, "book_preview.html")
    final_pdf = os.path.join(book_dir, f"{book_name}_Telugu.pdf")
    os.makedirs(images_dir, exist_ok=True)

    data = json.load(open(data_file, encoding="utf-8"))
    cover_entry = data.get("page_0001", {})
    toc_items = []
    blocks = []

    sec_num = 0
    for key in sorted(data.keys()):
        e = data[key]
        if e.get("is_cover"):
            continue

        sec_num += 1
        title = e.get("section_title") or f"విభాగము {sec_num}"
        anchor = f"sec_{sec_num:04d}"
        toc_items.append(
            f'<li><a href="#{anchor}"><span><b>{sec_num}.</b> {title}</span>'
            f'<span class="toc-ref">{key.replace("_", " ").upper()}</span></a></li>'
        )

        art = os.path.join(images_dir, f"{key}_art.png")
        img_html = (
            f'<div class="art"><img src="file:///{os.path.abspath(art).replace(chr(92), "/")}"/></div>'
            if os.path.exists(art) else ""
        )

        verses_html = []
        for v_idx, v in enumerate(e.get("verses", []), start=1):
            dev = v.get("devanagari", "").replace("\n", "<br/>")
            tel = v.get("telugu_lipi", "").replace("\n", "<br/>")
            wbw = v.get("word_by_word", "").replace("\n", "<br/>")
            bhava = v.get("bhavartham", "").replace("\n", "<br/>")
            vsumm = v.get("verse_summary", "")

            verses_html.append(f"""
            <div class="verse-card">
              <div class="v-badge">శ్లోకము {v_idx}</div>
              <div class="dev">{dev}</div>
              <div class="tel">{tel}</div>
              <div class="wbw"><b>ప్రతిపదార్థం:</b> {wbw}</div>
              <div class="mean"><b>భావార్థం:</b> {bhava}</div>
              <div class="sum"><b>సారాంశం:</b> {vsumm}</div>
            </div>""")

        prose_html = ""
        if e.get("telugu_prose"):
            prose_html = f'<div class="prose-box">{e["telugu_prose"].replace(chr(10), "<br/>")}</div>'

        blocks.append(f"""
        <div class="page" id="{anchor}">
          <div class="sec-head">
            <span class="sec-title">{sec_num}. {title}</span>
            <span class="sec-tag">{key.replace("_", " ").upper()}</span>
          </div>
          {img_html}
          {''.join(verses_html)}
          {prose_html}
        </div>""")

    # Cover Page: Uses original scanned cover image as backdrop with translated Telugu typography card
    cover_bg = ""
    if cover_entry.get("cover_image") and os.path.exists(cover_entry["cover_image"]):
        bg_uri = "file:///" + cover_entry["cover_image"].replace("\\", "/")
        cover_bg = f'<img class="orig-cover" src="{bg_uri}"/>'

    c_title = cover_entry.get("telugu_cover_title") or book_name
    c_sub = cover_entry.get("telugu_cover_subtitle") or ""
    c_auth = cover_entry.get("telugu_cover_author") or ""

    html = f"""<!DOCTYPE html><html><head><meta charset="utf-8"/><style>
      @page {{ size: A4; margin: 18mm 15mm 20mm 15mm; }}
      @page :first {{ margin: 10mm; }}
      body {{ font-family: 'Noto Serif Telugu', serif; color: #1c1917; line-height: 1.65; margin: 0; }}

      .cover {{
        page-break-after: always; position: relative; height: 270mm;
        border: 3px double #b45309; background: #fffbeb;
        display: flex; flex-direction: column; justify-content: space-between;
        align-items: center; text-align: center; padding: 16mm; box-sizing: border-box;
      }}
      .orig-cover {{ max-width: 82%; max-height: 155mm; border: 2px solid #92400e; border-radius: 6px; }}
      .cover-banner {{
        background: rgba(255, 251, 235, 0.96); border: 1.5px solid #d97706;
        padding: 14px 20px; border-radius: 8px; width: 92%;
      }}
      .c-title {{ font-size: 24pt; font-weight: bold; color: #7c2d12; margin-bottom: 6px; }}
      .c-sub {{ font-size: 12pt; color: #44403c; margin-bottom: 6px; }}
      .c-auth {{ font-size: 11pt; color: #92400e; font-weight: bold; }}

      .toc-page {{ page-break-after: always; }}
      .toc-heading {{ text-align: center; font-size: 19pt; color: #7c2d12; border-bottom: 2px solid #b45309; padding-bottom: 6px; margin-bottom: 14px; }}
      .toc-list {{ list-style: none; padding: 0; }}
      .toc-list li {{ border-bottom: 1px dotted #cbd5e1; padding: 5px 0; font-size: 11pt; }}
      .toc-list a {{ text-decoration: none; color: #1e293b; display: flex; justify-content: space-between; }}
      .toc-ref {{ color: #64748b; font-size: 9pt; }}

      .page {{ page-break-after: always; }}
      .sec-head {{ display: flex; justify-content: space-between; border-bottom: 1.5px solid #d97706; padding-bottom: 4px; margin-bottom: 12px; }}
      .sec-title {{ font-size: 13pt; font-weight: bold; color: #7c2d12; }}
      .sec-tag {{ font-size: 9pt; color: #78716c; }}
      .art {{ text-align: center; margin: 8px 0 12px 0; }}
      .art img {{ max-width: 80%; max-height: 230px; border: 1px solid #c9a227; border-radius: 4px; }}

      .verse-card {{ border: 1px solid #e7e5e4; border-radius: 6px; padding: 10px 12px; margin-bottom: 14px; background: #ffffff; }}
      .v-badge {{ font-size: 9.5pt; font-weight: bold; color: #92400e; margin-bottom: 6px; }}
      .dev {{ font-family: 'Noto Serif Devanagari', serif; font-size: 13pt; background: #fdf9f3; padding: 8px 10px; border-left: 3px solid #b8860b; margin-bottom: 6px; }}
      .tel {{ font-size: 12.5pt; background: #f4f9fc; padding: 8px 10px; border-left: 3px solid #2b6cb0; margin-bottom: 8px; }}
      .wbw {{ font-size: 10.5pt; color: #334155; background: #f8fafc; padding: 7px 10px; border-radius: 4px; margin-bottom: 6px; }}
      .mean {{ font-size: 11.5pt; text-align: justify; margin-bottom: 6px; }}
      .sum {{ font-size: 10.5pt; background: #fefce8; padding: 6px 10px; border-left: 3px solid #ca8a04; }}
      .prose-box {{ font-size: 11.5pt; text-align: justify; padding: 8px 4px; }}
    </style></head><body>

      <div class="cover">
        <div class="cover-banner">
          <div class="c-title">{c_title}</div>
          <div class="c-sub">{c_sub}</div>
        </div>
        {cover_bg}
        <div class="cover-banner">
          <div class="c-auth">{c_auth}</div>
        </div>
      </div>

      <div class="toc-page">
        <div class="toc-heading">విషయ సూచిక (Table of Contents)</div>
        <ul class="toc-list">{''.join(toc_items)}</ul>
      </div>

      {''.join(blocks)}
    </body></html>"""

    with open(html_file, "w", encoding="utf-8") as f:
        f.write(html)

    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page()
        page.goto("file:///" + os.path.abspath(html_file).replace("\\", "/"))
        page.pdf(
            path=final_pdf,
            format="A4",
            print_background=True,
            display_header_footer=True,
            header_template='<span></span>',
            footer_template='<div style="font-size:9px; color:#666; width:100%; text-align:center;">పుట <span class="pageNumber"></span> / <span class="totalPages"></span></div>',
            margin={"top": "18mm", "bottom": "20mm", "left": "15mm", "right": "15mm"},
        )
        b.close()
    print(f"Generated: {final_pdf}")
