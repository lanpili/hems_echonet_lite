"""Verify the default branch installs through Home Assistant Marketplace."""

import json
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock
from zipfile import ZipFile

import pytest
from homeassistant.components.marketplace.repositories.base import RepositoryManifest
from homeassistant.components.marketplace.repositories.integration import (
    IntegrationRepository,
    _check_loadable_manifest,
)

ROOT = Path(__file__).resolve().parents[1]
REPOSITORY = "lanpili/hems_echonet_lite"
INTEGRATION = "custom_components/echonet_lite"


@pytest.mark.asyncio
async def test_marketplace_default_branch_install(hass, tmp_path):
    """An untagged default branch uses the repository archive."""
    metadata = json.loads((ROOT / "hacs.json").read_text())
    if metadata.get("zip_release"):
        pytest.skip("The packaging branch installs from a release ZIP.")
    archive = BytesIO()
    with ZipFile(archive, "w") as source:
        for file in (ROOT / INTEGRATION).rglob("*"):
            if file.is_file() and "__pycache__" not in file.parts:
                source.write(file, f"hems-main/{file.relative_to(ROOT).as_posix()}")
    download = AsyncMock(side_effect=[None, archive.getvalue()])
    marketplace = SimpleNamespace(
        core=SimpleNamespace(config_path=str(tmp_path)),
        hass=hass,
        async_download_file=download,
    )
    repository = IntegrationRepository(marketplace, REPOSITORY)
    repository.data.domain = "echonet_lite"
    repository.data.default_branch = "main"
    repository.data.last_commit = "a" * 40
    repository.content.path.local = repository.localpath
    repository.content.path.remote = INTEGRATION
    repository.repository_manifest = RepositoryManifest.from_dict(metadata)
    repository.ref = repository._branch_for_newest_commit(repository.data.last_commit)

    await repository._async_download_version("main")

    assert repository.validate.success
    assert [call.args[0].path for call in download.await_args_list] == [
        f"{REPOSITORY}/archive/refs/tags/main.zip",
        f"{REPOSITORY}/archive/refs/heads/main.zip",
    ]
    installed = Path(repository.localpath)
    _check_loadable_manifest(installed, "echonet_lite")
    assert (installed / "manifest.json").read_bytes() == (
        ROOT / INTEGRATION / "manifest.json"
    ).read_bytes()
