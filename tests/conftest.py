import pytest
@pytest.fixture(autouse=True)
def _auto(enable_custom_integrations): yield
