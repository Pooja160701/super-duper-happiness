import pytest
from pydantic import ValidationError
from regulasense.config import Settings


def test_production_rejects_dev_auth():
    with pytest.raises(ValidationError):
        Settings(app_env="production", dev_auth_enabled=True)


def test_production_requires_oidc():
    with pytest.raises(ValidationError):
        Settings(app_env="production", dev_auth_enabled=False)
