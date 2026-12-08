"""Load and validate the content bank, with handy lookups."""
import json
from functools import lru_cache
from pathlib import Path
from typing import Optional

from .config import path
from .schema import ContentBank


def load_bank(file: Optional[Path] = None) -> ContentBank:
    """Read the JSON file and validate it. Raises pydantic.ValidationError on bad content."""
    f = Path(file) if file else path("content_file")
    return ContentBank.model_validate(json.loads(f.read_text(encoding="utf-8")))


class Content:
    """The validated bank plus dictionaries for fast lookups by id."""

    def __init__(self, bank: ContentBank):
        self.bank = bank
        self.sections = {s.id: s for s in bank.SECTIONS}
        self.items = {i.id: i for i in bank.ITEMS}
        self.misconceptions = bank.MISCONCEPTIONS
        self.tasks = {t.id: t for t in bank.TASKS}
        self.comps = list(bank.COMPS.keys())

    def comp_of(self, item_id: str) -> str:
        return self.sections[self.items[item_id].section].comp

    def level_of(self, item_id: str) -> int:
        return self.sections[self.items[item_id].section].level

    def items_for(self, section_id: str, role: Optional[str] = None):
        return [i for i in self.bank.ITEMS if i.section == section_id and (role is None or i.role == role)]


@lru_cache(maxsize=1)
def get_content() -> Content:
    return Content(load_bank())


if __name__ == "__main__":
    c = get_content()
    b = c.bank
    print(f"{len(b.SECTIONS)} sections, {len(b.ITEMS)} items, "
          f"{len(b.MISCONCEPTIONS)} misconceptions, {len(b.TASKS)} tasks")
