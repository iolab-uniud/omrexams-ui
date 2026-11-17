from pydantic import BaseModel, ConfigDict, Field
from typing import Optional, List, Dict, Union, Literal

class DataMarker(BaseModel):
    skip_until: Optional[str] = None
    on_column: Optional[int] = 0
    skip_rows: Optional[int] = 0

class ExcelFields(BaseModel):
    id: str
    name: str
    surname: str
    email: Optional[str] = None

class ConfigExcel(BaseModel):
    data_marker: Optional[DataMarker] = None
    fields: ExcelFields
    encoding: Optional[str] = None

class ConfigQuestion(BaseModel):
    source: str = Field(alias="from")
    draw: int
    range: Optional[List[Union[int, str, None]]] = None

class StudentFilter(BaseModel):
    column: str
    operator: Literal["equals", "contains", "not_empty", "empty"]
    value: Optional[str] = None

class ConfigExam(BaseModel):
    name: Optional[str] = None
    language: Optional[str] = None
    shuffle_questions: Optional[bool] = False
    shuffle_answers: Optional[bool] = True
    max_questions: Optional[int] = None  # Using None instead of False for Pydantic clarity
    max_open_questions: Optional[int] = None
    max_total_questions: Optional[int] = Field(default=None, gt=0)
    page_limits: Optional[int] = None
    separate_open_questions: Optional[bool] = False
    qr_eclevel: Optional[str] = 'H'
    grading_scale: Optional[Union[str, List[float]]] = None

class ConfigChoices(BaseModel):
    circled: Optional[bool] = False
    usesf: Optional[bool] = False
    oneparchoices: Optional[bool] = False

class ProfileExam(BaseModel):
    model_config = ConfigDict(extra="forbid")
    max_questions: Optional[int] = None
    max_open_questions: Optional[int] = None
    max_total_questions: Optional[int] = Field(default=None, gt=0)
    page_limits: Optional[int] = None
    shuffle_questions: Optional[bool] = None
    shuffle_answers: Optional[bool] = None
    separate_open_questions: Optional[bool] = None

class GenerationProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    exam: Optional[ProfileExam] = None
    questions: Optional[List[ConfigQuestion]] = None
    dyslexia: Optional[bool] = None
    easyreading: Optional[bool] = None

class ProfileCondition(StudentFilter):
    model_config = ConfigDict(extra="forbid")
    profile: str = Field(min_length=1)

class ProfileSelector(BaseModel):
    model_config = ConfigDict(extra="forbid")
    column: Optional[str] = Field(default=None, min_length=1)
    default: str
    non_empty: Optional[str] = None
    mapping: Dict[str, str] = Field(default_factory=dict)
    rules: Optional[List[ProfileCondition]] = None

class GenerateConfig(BaseModel):
    exam: ConfigExam
    seed: int = Field(default=42, strict=True)
    choices: Optional[ConfigChoices] = None
    paper: Optional[str] = "A4"
    packages: Optional[Dict[str, str]] = {}
    commands: Optional[Dict[str, str]] = {}
    dyslexia: Optional[bool] = False
    easyreading: Optional[bool] = False
    header: Optional[str] = None
    footer: Optional[str] = None
    preamble: Optional[str] = None
    excel: Optional[ConfigExcel] = None
    questions: Optional[List[ConfigQuestion]] = None
    profiles: Optional[Dict[str, GenerationProfile]] = None
    profile_selector: Optional[ProfileSelector] = None

class PackageMetadata(BaseModel):
    description: Optional[str] = Field(default=None, max_length=4000)
    course: Optional[str] = Field(default=None, max_length=500)
    author: Optional[str] = Field(default=None, max_length=500)
    notes: Optional[str] = Field(default=None, max_length=4000)

class PackageExportRequest(BaseModel):
    config: GenerateConfig
    metadata: PackageMetadata = Field(default_factory=PackageMetadata)

class GenerateRequest(BaseModel):
    config: GenerateConfig
    save_config: bool = False
    config_output_name: Optional[str] = None
    
    # Runtime settings (not saved in config.yaml)
    date: str
    is_anonymous: bool
    num_anonymous_exams: Optional[int] = None
    selected_student_file: Optional[str] = None  # relative path in data/students/
    student_filter: Optional[StudentFilter] = None
    output_prefix: str
    split: Optional[int] = None
    seed: Optional[int] = Field(default=None, strict=True)
    folded: Optional[bool] = True
    rotated: Optional[bool] = False
    dyslexia_count: Optional[int] = None
    clean_working_dir: bool = False
    check_overfull: bool = False
