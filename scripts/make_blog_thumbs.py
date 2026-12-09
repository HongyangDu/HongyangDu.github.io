"""Build the small images the blog pages show, so visitors never download the originals up front.

For every post in _blog/ this writes:
  * images/thumbs/<name>.jpg     square 320px tiles for the 3x3 grid on /blog/ (9 per post);
  * images/thumbs/md/<name>.jpg  medium copies (at most 1280x640) of every photo in the post,
                                 shown in the post's photo rows; the original opens on click;
  * _data/blog_thumbs.yml        post URL -> its 9 grid tiles (read by _pages/blog.html);
  * _data/blog_photos.yml        post URL -> every photo with its medium copy and size
                                 (read by _includes/blog-gallery.html).

Which 9 photos go in the grid on /blog/:
  * by default, 9 spread evenly across the post (first, last and 7 in between),
    so every trip in the year gets a tile;
  * to choose them yourself, list them in the post's front matter:
        grid:
          - /images/a.jpg
          - /images/b.jpg
          ...            (up to 9)

Run it from the repository root after adding or editing a post:
    python scripts/make_blog_thumbs.py
Needs Pillow (pip install pillow). Existing images are reused, so re-runs are fast.
"""
import os
import re

from PIL import Image, ImageOps

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
POSTS_DIR = os.path.join(ROOT, "_blog")
GRID_DATA = os.path.join(ROOT, "_data", "blog_thumbs.yml")
PHOTO_DATA = os.path.join(ROOT, "_data", "blog_photos.yml")

TILES = 9
TILE_SIZE = 320          # grid tile, square; shown at ~95px
MD_BOX = (1280, 640)     # medium copy fits inside this; rows are ~260px tall, so sharp on 2x screens
QUALITY = 80


def front_matter(text):
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n(.*)$", text, re.S)
    return (m.group(1), m.group(2)) if m else ("", text)


def post_url(fm, filename):
    m = re.search(r"^permalink:\s*(\S+)\s*$", fm, re.M)
    if m:
        return m.group(1)
    # _config.yml: blog collection permalink is /:collection/:path/
    return "/blog/" + os.path.splitext(filename)[0] + "/"


def manual_grid(fm):
    m = re.search(r"^grid:\s*\n((?:\s+-\s*.+\n?)+)", fm, re.M)
    if not m:
        return None
    return [re.sub(r"^\s*-\s*", "", line).strip().strip("'\"")
            for line in m.group(1).splitlines() if line.strip()]


def pick(images):
    if len(images) <= TILES:
        return images
    last = len(images) - 1
    return [images[round(i * last / (TILES - 1))] for i in range(TILES)]


def source_path(src):
    return os.path.join(ROOT, *src.lstrip("/").split("/"))


def out_path(src, folder):
    """/images/trip/a.png -> images/<folder>/trip/a-png.jpg (keeps names unique across extensions)."""
    rel = src.lstrip("/")
    rel = rel[len("images/"):] if rel.startswith("images/") else rel
    stem, ext = os.path.splitext(rel)
    if ext.lower() not in (".jpg", ".jpeg"):
        stem += "-" + ext.lstrip(".").lower()
    return "images/" + folder + "/" + stem + ".jpg"


def render(src, folder, make):
    """Write (or reuse) one derived image; return (site path, width, height)."""
    full = source_path(src)
    out_rel = out_path(src, folder)
    out = os.path.join(ROOT, *out_rel.split("/"))
    if not os.path.isfile(out) or os.path.getmtime(out) < os.path.getmtime(full):
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with Image.open(full) as im:
            im = ImageOps.exif_transpose(im)          # phone photos: apply rotation, then drop EXIF
            im = make(im.convert("RGB"))
            im.save(out, "JPEG", quality=QUALITY, optimize=True, progressive=True)
    with Image.open(out) as im:
        w, h = im.size
    return "/" + out_rel, w, h


def tile(im):
    return ImageOps.fit(im, (TILE_SIZE, TILE_SIZE), Image.LANCZOS)


def medium(im):
    im = im.copy()
    im.thumbnail(MD_BOX, Image.LANCZOS)               # only ever shrinks
    return im


def main():
    grids, photos, missing = [], [], []
    for name in sorted(os.listdir(POSTS_DIR), reverse=True):
        if not name.endswith((".md", ".markdown", ".html")):
            continue
        with open(os.path.join(POSTS_DIR, name), encoding="utf-8") as f:
            fm, body = front_matter(f.read())
        url = post_url(fm, name)
        images = list(dict.fromkeys(re.findall(r"""<img[^>]*?src=['"]([^'"]+)['"]""", body)))
        images = [s for s in images if "://" not in s]          # local photos only
        found = [s for s in images if os.path.isfile(source_path(s))]
        missing += [f"{name}: {s}" for s in images if s not in found]

        chosen = [s for s in (manual_grid(fm) or pick(found)) if os.path.isfile(source_path(s))]
        grids.append((url, [render(s, "thumbs", tile)[0] for s in chosen[:TILES]]))
        photos.append((url, [(s,) + render(s, "thumbs/md", medium) for s in found]))
        print(f"{name}: {len(found)} photos, {min(len(chosen), TILES)} grid tiles")

    with open(GRID_DATA, "w", encoding="utf-8", newline="\n") as f:
        f.write("# Generated by scripts/make_blog_thumbs.py -- do not edit by hand.\n")
        f.write("# post URL -> thumbnails for its 3x3 grid on /blog/\n")
        for url, thumbs in grids:
            f.write(f'"{url}":\n')
            for t in thumbs:
                f.write(f"  - {t}\n")

    with open(PHOTO_DATA, "w", encoding="utf-8", newline="\n") as f:
        f.write("# Generated by scripts/make_blog_thumbs.py -- do not edit by hand.\n")
        f.write("# post URL -> each photo: original, medium copy shown on the page, and its size\n")
        for url, items in photos:
            f.write(f'"{url}":\n')
            for src, md, w, h in items:
                f.write(f'  - {{src: "{src}", md: "{md}", w: {w}, h: {h}}}\n')

    print("wrote _data/blog_thumbs.yml and _data/blog_photos.yml")
    if missing:
        print("\nWARNING: these images are referenced by posts but not found in the repo:")
        print("\n".join("  " + m for m in missing))


if __name__ == "__main__":
    main()
