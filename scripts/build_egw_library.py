from pathlib import Path
import json
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "www/data/egw"

BOOKS = {
    "great-controversy": {
        "file": "great-controversy.txt",
        "title": "The Great Controversy",
        "gutenberg": "25833",
        "url": "https://www.gutenberg.org/ebooks/25833",
        "expected": 42,
        "kind": "numbered",
    },
    "education": {
        "file": "education.txt",
        "title": "Education",
        "gutenberg": "62102",
        "url": "https://www.gutenberg.org/ebooks/62102",
        "expected": 35,
        "kind": "education",
    },
    "patriarchs-and-prophets": {
        "file": "patriarchs-and-prophets.txt",
        "title": "Patriarchs and Prophets",
        "gutenberg": "79498",
        "url": "https://www.gutenberg.org/ebooks/79498",
        "expected": 73,
        "kind": "patriarchs",
    },
}


def read_lines(filename):
    path = SOURCE / filename
    if not path.exists():
        raise FileNotFoundError(f"Missing source: {path}")
    return path.read_text(
        encoding="utf-8-sig", errors="replace"
    ).splitlines()


def clean_text(lines):
    paragraphs = []
    current = []

    for line in lines:
        line = line.replace("_", "").strip()
        line = re.sub(r"[ \t]+", " ", line)

        if not line:
            if current:
                paragraphs.append(" ".join(current))
                current = []
            continue

        current.append(line)

    if current:
        paragraphs.append(" ".join(current))

    return "\n\n".join(paragraphs).strip()


def remove_illustrations(lines):
    """Remove Gutenberg illustration labels and duplicate caption lines."""
    result = []
    i = 0

    while i < len(lines):
        line = lines[i]

        if re.match(r"^\s*\[Illustration:", line, re.I):
            caption = line.strip()
            while "]" not in caption and i + 1 < len(lines):
                i += 1
                caption += " " + lines[i].strip()

            caption = re.sub(
                r"^\s*\[Illustration:\s*|\]\s*$",
                "",
                caption,
                flags=re.I,
            ).strip()

            i += 1
            while i < len(lines) and not lines[i].strip():
                i += 1

            if i < len(lines):
                next_line = re.sub(
                    r"\s+", " ", lines[i].strip()
                )
                expected = re.sub(r"\s+", " ", caption)
                if next_line.casefold() == expected.casefold():
                    i += 1

            continue

        result.append(line)
        i += 1

    return result


def find_numbered_headings(lines, expected):
    headings = []

    for index, line in enumerate(lines):
        s = line.strip()
        match = re.match(r"^(\d{1,2})\.\s+(.+?)\.?$", s)

        if not match or index < 300:
            continue

        number = int(match.group(1))
        title = match.group(2).strip()

        if not 1 <= number <= expected:
            continue
        if title != title.upper():
            continue

        headings.append((index, number, title))

    return headings


def build_great_controversy(meta):
    lines = read_lines(meta["file"])
    headings = find_numbered_headings(lines, meta["expected"])

    if [h[1] for h in headings] != list(range(1, 43)):
        raise ValueError(
            "Great Controversy: chapter headings are incomplete."
        )

    last_start = headings[-1][0]

    # The Scripture index follows the final chapter.
    index_start = next(
        (
            i for i in range(last_start + 1, len(lines))
            if re.match(r"^\s*APPENDIX\.?\s*$", lines[i], re.I)
        ),
        len(lines),
    )

    chapters = []

    for position, (start, number, title) in enumerate(headings):
        end = (
            headings[position + 1][0]
            if position + 1 < len(headings)
            else index_start
        )

        body_lines = remove_illustrations(lines[start + 1:end])
        body = clean_text(body_lines)
        body = remove_inline_illustrations(body)

        if not body:
            raise ValueError(f"Empty chapter: {number}")

        chapters.append({
            "number": number,
            "title": title,
            "text": body,
            "footnotes": [],
        })

    return chapters


def build_education(meta):
    lines = read_lines(meta["file"])

    contents_start = next(
        i for i, line in enumerate(lines)
        if "CONTENTS" in line.upper()
    )

    contents_end = next(
        i for i in range(contents_start + 1, len(lines))
        if "SCRIPTURAL INDEX" in lines[i].upper()
    )

    titles = []

    for line in lines[contents_start:contents_end]:
        match = re.match(
            r"^\s*_([^_]+?)_\s+_?\s*\d+\s*_?\s*$",
            line,
        )
        if match:
            title = match.group(1).strip()
            if title and title != title.upper():
                titles.append(title)

    if len(titles) != meta["expected"]:
        raise ValueError(
            f"Education: expected {meta['expected']} chapter titles; "
            f"found {len(titles)}."
        )

    lookup = {
        re.sub(r"\s+", " ", title).casefold(): (n, title)
        for n, title in enumerate(titles, 1)
    }

    headings = []

    for index, line in enumerate(lines):
        if index <= contents_end:
            continue

        cleaned = line.strip().strip("_").strip()
        key = re.sub(r"\s+", " ", cleaned).casefold()

        if key in lookup:
            number, title = lookup[key]
            headings.append((index, number, title))

    headings.sort()

    if [h[1] for h in headings] != list(range(1, 36)):
        raise ValueError(
            "Education: the 35 chapter headings do not match the contents."
        )

    # The Scripture index begins with the standalone heading Genesis.
    last_start = headings[-1][0]
    index_start = next(
        (
            i for i in range(last_start + 1, len(lines))
            if (
                lines[i].strip().strip("_").strip().casefold()
                == "scriptural index"
            )
        ),
        len(lines),
    )

    chapters = []

    for position, (start, number, title) in enumerate(headings):
        end = (
            headings[position + 1][0]
            if position + 1 < len(headings)
            else index_start
        )

        body = clean_text(lines[start + 1:end])
        body = remove_inline_illustrations(body)

        if not body:
            raise ValueError(f"Education chapter {number} is empty.")

        chapters.append({
            "number": number,
            "title": title,
            "text": body,
            "footnotes": [],
        })

    return chapters


def remove_inline_illustrations(text):
    """Remove Gutenberg illustration blocks wherever they occur."""
    return re.sub(
        r"\[Illustration:.*?\]",
        "",
        text,
        flags=re.IGNORECASE | re.DOTALL,
    )


def split_pat_props_footnotes(lines):
    """Separate numbered footnote blocks from the chapter body."""
    markers = []

    for i, line in enumerate(lines):
        match = re.match(r"^\s*Footnote\s+(\d+):\s*$", line, re.I)
        if match:
            markers.append((i, int(match.group(1))))

    if not markers:
        return clean_text(lines), []

    body = clean_text(lines[:markers[0][0]])
    body = remove_inline_illustrations(body)
    footnotes = []

    for position, (start, number) in enumerate(markers):
        end = (
            markers[position + 1][0]
            if position + 1 < len(markers)
            else len(lines)
        )

        note_text = clean_text(lines[start + 1:end])
        note_text = remove_inline_illustrations(note_text)

        if note_text:
            footnotes.append({
                "number": number,
                "text": note_text,
            })

    return body, footnotes


def build_patriarchs(meta):
    lines = read_lines(meta["file"])
    headings = []

    for index, line in enumerate(lines):
        match = re.match(
            r"^(.+?)[—-]\s*(\d{1,2})$",
            line.strip(),
        )

        if not match:
            continue

        title = match.group(1).strip()
        number = int(match.group(2))

        letters = re.sub(r"[^A-Za-z]", "", title)

        if (
            1 <= number <= meta["expected"]
            and letters
            and title == title.upper()
        ):
            headings.append((index, number, title))

    headings.sort()

    if [h[1] for h in headings] != list(range(1, 74)):
        raise ValueError(
            "Patriarchs and Prophets: expected all 73 chapters."
        )

    last_start = headings[-1][0]

    # Chapter 73 ends before the appendix.
    appendix_start = next(
        (
            i for i in range(last_start + 1, len(lines))
            if re.match(r"^\s*APPENDIX\s*$", lines[i], re.I)
        ),
        len(lines),
    )

    chapters = []

    for position, (start, number, title) in enumerate(headings):
        end = (
            headings[position + 1][0]
            if position + 1 < len(headings)
            else appendix_start
        )

        body, footnotes = split_pat_props_footnotes(
            lines[start + 1:end]
        )

        if not body:
            raise ValueError(
                f"Patriarchs and Prophets chapter {number} is empty."
            )

        chapters.append({
            "number": number,
            "title": title,
            "text": body,
            "footnotes": footnotes,
        })

    return chapters


def main():
    builders = {
        "numbered": build_great_controversy,
        "education": build_education,
        "patriarchs": build_patriarchs,
    }

    total = 0

    for book_id, meta in BOOKS.items():
        print(f"\nBuilding: {meta['title']}")

        chapters = builders[meta["kind"]](meta)

        data = {
            "id": book_id,
            "title": meta["title"],
            "author": "Ellen G. White",
            "source": f"Project Gutenberg eBook #{meta['gutenberg']}",
            "sourceUrl": meta["url"],
            "chapters": chapters,
        }

        destination = SOURCE / f"{book_id}.json"
        destination.write_text(
            json.dumps(
                data,
                ensure_ascii=False,
                separators=(",", ":"),
            ),
            encoding="utf-8",
        )

        footnote_count = sum(
            len(chapter["footnotes"]) for chapter in chapters
        )

        total += len(chapters)

        print(f"  Chapters:  {len(chapters)}")
        print(f"  Footnotes: {footnote_count}")
        print(f"  First:     {chapters[0]['title']}")
        print(f"  Last:      {chapters[-1]['title']}")
        print(f"  File size: {destination.stat().st_size:,} bytes")

    print("\n===================================")
    print(f"SUCCESS: {total} chapters generated.")
    print("===================================")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"\nBUILD FAILED: {error}", file=sys.stderr)
        sys.exit(1)
