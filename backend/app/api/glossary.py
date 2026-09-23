"""GET /glossary - the vetted plain-language glossary in one language.

Static, per-language content (app/glossary): the browse screen and the
"about this test" panels read it once and cache it. Per-value explanations
(which need the value's verdict and printed range) live under
/reports/{id}/items/{item_id}/explanation.
"""

from fastapi import APIRouter, Depends, Query

from .. import glossary
from ..auth import current_user_id
from ..schemas import GlossaryEntryOut, GlossaryOut, Locale

router = APIRouter(tags=["glossary"])


def entry_out(e: glossary.Entry) -> GlossaryEntryOut:
    return GlossaryEntryOut(code=e.code, category=e.category, unit=e.unit,
                            name=e.name, what=e.what, why=e.why, high=e.high,
                            low=e.low, affects=e.affects,
                            sources=list(e.sources))


@router.get("/glossary", response_model=GlossaryOut)
async def get_glossary(
    locale: Locale = Query("en"),
    _: str = Depends(current_user_id),
) -> GlossaryOut:
    return GlossaryOut(version=glossary.VERSION, locale=locale,
                       entries=[entry_out(e) for e in glossary.entries(locale)])
