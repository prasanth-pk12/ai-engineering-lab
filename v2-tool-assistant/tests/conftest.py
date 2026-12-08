import httpx
import pytest

from mock_cloud.server import FAULTS, app
from vmtools import tools
from vmtools.cloud import CloudClient


@pytest.fixture(autouse=True)
def mock_cloud_client():
    """Point the tools at the mock cloud app in-process, so tests need no network and no containers."""
    FAULTS.update(mode="none", delay_s=0.0)
    tools.configure(CloudClient("http://mock", transport=httpx.ASGITransport(app=app)))
    yield
    tools.configure(None)
    FAULTS.update(mode="none", delay_s=0.0)
