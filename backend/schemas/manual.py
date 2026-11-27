from pydantic import BaseModel, Field
from typing import List
from uuid import UUID

class ForceAnswerRequest(BaseModel):
    working_dir: str
    student_id: str
    question: int
    given_answers: str
    page: int | None = None

class ForceAnswersRequest(BaseModel):
    working_dir: str
    student_id: str
    answers_list: List[str]  # e.g. ["AC", "B", "", "D"]

class CompleteManualReviewRequest(BaseModel):
    working_dir: str
    student_id: str

class ScanAnalysisRequest(BaseModel):
    working_dir: str

class AssignPageRequest(BaseModel):
    working_dir: str
    batch: UUID
    number: int = Field(ge=1)
    student_id: str = Field(min_length=1)
    page: int = Field(ge=1)
    rotate: bool = False

class RotateScanRequest(BaseModel):
    working_dir: str
    student_id: str
    page: int
