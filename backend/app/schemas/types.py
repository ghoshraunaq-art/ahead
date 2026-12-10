from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator

from app.core.time import normalize_persisted_datetime_for_response


UTCResponseDateTime = Annotated[
    datetime,
    AfterValidator(normalize_persisted_datetime_for_response),
]
