from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PdfReadError


SOURCE_DIR = Path(__file__).resolve().parents[1] / "kb" / "sources"
TEXT_DIR = SOURCE_DIR / "text"


def main() -> int:
    failed = False
    for pdf_path in sorted(SOURCE_DIR.glob("*.pdf")):
        try:
            with pdf_path.open("rb") as pdf_file:
                if pdf_file.read(4) != b"%PDF":
                    raise ValueError("file does not start with %PDF")

            reader = PdfReader(str(pdf_path), strict=True)
            output_dir = TEXT_DIR / pdf_path.stem
            output_dir.mkdir(parents=True, exist_ok=True)
            empty_pages = []

            for page_number, page in enumerate(reader.pages, start=1):
                text = page.extract_text() or ""
                (output_dir / f"page-{page_number}.txt").write_text(
                    text, encoding="utf-8"
                )
                if not text.strip():
                    empty_pages.append(page_number)

            empty_report = ",".join(map(str, empty_pages)) or "none"
            print(
                f"{pdf_path.name}: pages={len(reader.pages)}, "
                f"empty_text_pages={empty_report}"
            )
        except (OSError, PdfReadError, ValueError) as exc:
            failed = True
            print(f"{pdf_path.name}: FAILED ({type(exc).__name__}: {exc})")

    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
