from pydantic import BaseModel, Field

from typing import Optional

class CalculateRequest(BaseModel):
    working_dir: str
    outputfile: str
    use_custom_weights: Optional[bool] = False
    weight_correct: Optional[float] = 1.0
    weight_wrong: Optional[float] = -0.33
    weight_missing: Optional[float] = 0.0
    python_formula: Optional[str] = Field(default=None, max_length=4096)

class ReportRequest(BaseModel):
    working_dir: str
    outputfile: str


class FillGradeRosterRequest(BaseModel):
    working_dir: str
    grades_file: str
    students_file: str
    sheet: str = Field(default="", max_length=31)
    id_header: str = Field(default="", max_length=128)
    grade_header: str = Field(default="Voto /30", min_length=1, max_length=128)
