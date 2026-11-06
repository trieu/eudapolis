"""Data-access operations for administering user profiles."""

from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from backend.models.game_state_archive import GameStateArchive
from backend.models.leaderboard_sharing import LeaderboardSharing
from backend.models.city_map_progress import CityMapProgress
from backend.models.simulation_run import SimulationRun
from backend.models.user_profile import PROFILE_ROLE_NORMAL, PROFILE_STATUS_ACTIVE, UserProfile
from backend.models.user_session import UserSession


class ProfileDAO:
    """Provide transactional profile-management operations."""

    def __init__(self, db: Session):
        self._db = db

    def get_by_id(self, profile_id: str) -> UserProfile | None:
        """Return a profile by UUID, or ``None`` when it does not exist."""
        normalized_profile_id = self._normalize_profile_id(profile_id)
        return self._db.scalar(
            select(UserProfile).where(UserProfile.id == normalized_profile_id)
        )

    def upsert_by_login_email(
        self,
        login_email: str,
        *,
        display_name: str,
        email: str,
        password_hash: str,
        profile_role: int | None = None,
    ) -> UserProfile:
        """Create or update a profile identified by its unique login email."""
        if not isinstance(login_email, str) or not login_email:
            raise ValueError("login_email must be a non-empty string")
        if not isinstance(password_hash, str) or not password_hash:
            raise ValueError("password_hash must be a non-empty string")
        if profile_role is not None and profile_role not in (1, 2, 3):
            raise ValueError("profile_role must be 1, 2, or 3")

        profile = self._db.scalar(
            select(UserProfile).where(UserProfile.login_email == login_email)
        )
        if profile is None:
            profile = UserProfile(
                login_email=login_email,
                profile_role=profile_role or PROFILE_ROLE_NORMAL,
                profile_status=PROFILE_STATUS_ACTIVE,
            )
            self._db.add(profile)

        profile.display_name = display_name
        profile.email = email
        profile.password_hash = password_hash
        profile.profile_status = PROFILE_STATUS_ACTIVE
        if profile_role is not None:
            profile.profile_role = profile_role
        self._db.commit()
        self._db.refresh(profile)
        return profile

    def delete_by_id(self, profile_id: str) -> bool:
        """Delete a profile and all profile-owned data in one transaction."""
        normalized_profile_id = self._normalize_profile_id(profile_id)

        self._db.execute(
            delete(UserSession).where(UserSession.profile_id == normalized_profile_id)
        )
        self._db.execute(
            delete(GameStateArchive).where(
                GameStateArchive.profile_id == normalized_profile_id
            )
        )
        self._db.execute(delete(LeaderboardSharing).where(LeaderboardSharing.profile_id == normalized_profile_id))
        self._db.execute(
            delete(CityMapProgress).where(CityMapProgress.profile_id == normalized_profile_id)
        )
        self._db.execute(
            delete(SimulationRun).where(
                SimulationRun.profile_id == normalized_profile_id
            )
        )
        deleted = self._db.execute(
            delete(UserProfile).where(UserProfile.id == normalized_profile_id)
        ).rowcount
        self._db.commit()
        return deleted == 1

    @staticmethod
    def _normalize_profile_id(profile_id: str) -> str:
        """Validate and normalize a profile UUID before querying the database."""
        if not isinstance(profile_id, str):
            raise TypeError("profile_id must be a string")
        try:
            return str(UUID(profile_id))
        except ValueError as error:
            raise ValueError("profile_id must be a valid UUID") from error