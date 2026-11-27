from pydantic import BaseModel
from typing import Optional, List, Literal

class SortRequest(BaseModel):
    working_dir: str
    paper: Literal["AUTO", "A4", "A3"] = "AUTO"
    clean_sorted: Optional[bool] = False
    selected_scans: List[str]
