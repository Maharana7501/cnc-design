# CNC Daily Designs

Har roz 4 naye 2D CNC designs (jaali panel, mandala, border, corner bracket) apne aap bante hain:
DXF + SVG + AI (Illustrator) + PNG preview. Website (`index.html`) sab designs download ke saath dikhati hai.

## Ek baar ka setup (10 minute)

1. GitHub pe naya repository banao, naam jaise `cnc-designs` (Public rakho, taaki free hosting chale).
2. Is zip ki saari files us repo mein upload karo: **Add file → Upload files** → sab drag karo
   (`.github` folder bhi zaroori hai) → **Commit changes**.
3. Repo mein **Settings → Actions → General → Workflow permissions → "Read and write permissions"** chuno → Save.
4. **Actions** tab → "Daily CNC designs" → **Run workflow** dabao. 1 minute mein aaj ke designs aa jayenge.
5. Website live karo (free):
   - **Cloudflare Pages** ya **Netlify** → "Import from GitHub" → yahi repo → build command khaali, output folder `/` → Deploy.
   - Ya GitHub hi: **Settings → Pages → Deploy from branch → main / root**.
6. Apna domain (.com/.in) Cloudflare/Netlify mein jod do.

Uske baad har subah ~5:47 baje naye designs khud repo mein aate hain aur website apne aap update hoti hai.

## Settings badalna

`.github/workflows/daily-designs.yml` mein:
- `--count 4` → roz kitne designs
- `--tool 6` → end mill diameter (mm). Koi bhi hole isse chhota nahi banega.
- `--web 6` → holes ke beech kam se kam lakdi (mm)

Apne laptop pe chalana ho: `pip install -r generator/requirements.txt` phir `python generator/generate.py`.

## Files ke baare mein

- **DXF**: mm units, layer `OUTLINE` = bahar ka profile cut, `JAALI_CUT` = andar ke holes. Sab lines closed.
  ArtCAM, Aspire, Vectric, Fusion, LightBurn mein seedha khulti hai.
- **SVG**: mm size ke saath, sirf lines (fill nahi), CAM import ke liye.
- **AI**: PDF-based Illustrator file. Illustrator aur CorelDRAW dono mein khulti hai.
- **PNG**: website ke liye preview.
