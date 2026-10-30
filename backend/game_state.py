from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from backend.simulation import Placement


class StrictStateModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class StatePlacement(Placement):
    model_config = ConfigDict(extra="forbid")


class Note(StrictStateModel):
    lessonId: str = Field(min_length=1, max_length=80)
    x: str = Field(min_length=1, max_length=5000)


class QuizState(StrictStateModel):
    lessonId: str = Field(min_length=1, max_length=80)
    question: int = Field(ge=0, le=100)
    points: int = Field(ge=0, le=600)
    locked: bool
    selectedOption: int | None = Field(default=None, ge=0, le=100)


class QuizResult(StrictStateModel):
    lessonId: str = Field(min_length=1, max_length=80)
    score: int = Field(ge=0, le=600)
    unlockedBuildings: list[str] = Field(max_length=108)


class CameraState(StrictStateModel):
    zoom: float = Field(ge=6.4, le=21, allow_inf_nan=False)
    yaw: float = Field(ge=-1000000, le=1000000, allow_inf_nan=False)
    pitch: float = Field(ge=0.28, le=1.34, allow_inf_nan=False)
    targetX: float = Field(ge=-7.08, le=7.08, allow_inf_nan=False)
    targetZ: float = Field(ge=-5.31, le=5.31, allow_inf_nan=False)
    mode: Literal["pan", "rotate"]


class GameState(StrictStateModel):
    schemaVersion: Literal[1] = 1
    catalogVersion: str = Field(min_length=1, max_length=80)
    placements: list[StatePlacement] = Field(max_length=108)
    mastery: dict[str, int] = Field(default_factory=dict)
    energy: int = Field(ge=0, le=2147483647)
    notes: list[Note] = Field(default_factory=list, max_length=2000)
    drafts: dict[str, str] = Field(default_factory=dict)
    selectedBuilding: str = Field(min_length=1, max_length=80)
    currentLesson: str | None = Field(default=None, max_length=80)
    quiz: QuizState | None = None
    quizResult: QuizResult | None = None
    lessonLevel: Literal["easy", "medium", "hard"] = "easy"
    lessonPage: int = Field(default=0, ge=0, le=100000)
    buildingCategory: str = Field(default="housing", min_length=1, max_length=80)
    camera: CameraState | None = None
    lastRunId: str | None = Field(default=None, max_length=36)
    previousSimulationScore: int | None = Field(default=None, ge=0, le=100)
    cityChangesSinceRun: int = Field(default=0, ge=0, le=2147483647)
    simulationAttemptCount: int = Field(default=0, ge=0, le=2147483647)

    @field_validator("mastery")
    @classmethod
    def validate_mastery(cls, value):
        if len(value) > 2000 or any(not key or len(key) > 80 or score < 0 or score > 6 for key, score in value.items()):
            raise ValueError("Invalid lesson mastery")
        return value

    @field_validator("drafts")
    @classmethod
    def validate_drafts(cls, value):
        if len(value) > 2000 or any(not key or len(key) > 80 or len(text) > 5000 for key, text in value.items()):
            raise ValueError("Invalid lesson drafts")
        return value


class GameStateUpdate(StrictStateModel):
    revision: int = Field(ge=0, le=2147483646)
    state: GameState
