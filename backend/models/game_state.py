"""Validated client game-state models."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from backend.game_agents.simulation import GRID_CAPACITY, GRID_CELL_SIZE, GRID_HEIGHT, GRID_WIDTH, Placement


class StrictStateModel(BaseModel):
    """Base state model that rejects unknown fields."""

    model_config = ConfigDict(extra="forbid")


class StatePlacement(Placement):
    """A placement with strict field validation."""

    model_config = ConfigDict(extra="forbid")


class Note(StrictStateModel):
    """A saved lesson note."""

    lessonId: str = Field(min_length=1, max_length=80)
    x: str = Field(min_length=1, max_length=5000)


class QuizState(StrictStateModel):
    """The active lesson quiz state."""

    lessonId: str = Field(min_length=1, max_length=80)
    question: int = Field(ge=0, le=100)
    points: int = Field(ge=0, le=600)
    locked: bool
    selectedOption: int | None = Field(default=None, ge=0, le=100)


class QuizResult(StrictStateModel):
    """The completed lesson quiz result."""

    lessonId: str = Field(min_length=1, max_length=80)
    score: int = Field(ge=0, le=600)
    energyEarned: int | None = Field(default=None, ge=0, le=600)
    unlockedBuildings: list[str] = Field(max_length=108)


class CameraState(StrictStateModel):
    """The saved 3D camera state."""

    zoom: float = Field(ge=0.9, le=21, allow_inf_nan=False)
    yaw: float = Field(ge=-1000000, le=1000000, allow_inf_nan=False)
    pitch: float = Field(ge=0.28, le=1.34, allow_inf_nan=False)
    targetX: float = Field(allow_inf_nan=False)
    targetZ: float = Field(allow_inf_nan=False)
    mode: Literal["pan", "rotate"]


class GameState(StrictStateModel):
    """The complete persisted client game state."""

    schemaVersion: Literal[1] = 1
    catalogVersion: str = Field(min_length=1, max_length=80)
    placements: list[StatePlacement] = Field(max_length=900)
    cityMapId: str | None = Field(default=None, max_length=36)
    mastery: dict[str, int] = Field(default_factory=dict)
    lessonPath: list[str] = Field(default_factory=list, max_length=21)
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

    @model_validator(mode="after")
    def validate_default_grid(self):
        """Validate legacy states against the configured grid."""
        if self.cityMapId is None:
            if len(self.placements) > GRID_CAPACITY or any(
                item.x >= GRID_WIDTH or item.y >= GRID_HEIGHT for item in self.placements
            ):
                raise ValueError("Placement is outside the configured grid")
            if self.camera and (
                abs(self.camera.targetX) > GRID_WIDTH * GRID_CELL_SIZE / 2
                or abs(self.camera.targetZ) > GRID_HEIGHT * GRID_CELL_SIZE / 2
            ):
                raise ValueError("Camera is outside the configured grid")
        return self

    @field_validator("mastery")
    @classmethod
    def validate_mastery(cls, value):
        """Validate lesson mastery keys and scores."""
        if len(value) > 2000 or any(not key or len(key) > 80 or score < 0 or score > 6 for key, score in value.items()):
            raise ValueError("Invalid lesson mastery")
        return value

    @field_validator("lessonPath")
    @classmethod
    def validate_lesson_path(cls, value):
        """Validate saved lesson path identifiers."""
        if any(not key or len(key) > 80 for key in value):
            raise ValueError("Invalid lesson path")
        return value

    @field_validator("drafts")
    @classmethod
    def validate_drafts(cls, value):
        """Validate lesson draft keys and text sizes."""
        if len(value) > 2000 or any(not key or len(key) > 80 or len(text) > 5000 for key, text in value.items()):
            raise ValueError("Invalid lesson drafts")
        return value


class GameStateUpdate(StrictStateModel):
    """A versioned game-state update request."""

    revision: int = Field(ge=0, le=2147483646)
    state: GameState
