"""Fixtures for unrelated tests that count authentication and treat requests."""

import pytest

from custom_components.petcube.api import PetcubeApi


@pytest.fixture
def stub_camera_reads(monkeypatch):
    """Keep camera polling separate from the config flow and button HTTP mocks."""

    async def details(self, session, camera):
        return camera

    async def settings(self, session, camera_id):
        return {}

    monkeypatch.setattr(PetcubeApi, "details", details)
    monkeypatch.setattr(PetcubeApi, "settings", settings)
