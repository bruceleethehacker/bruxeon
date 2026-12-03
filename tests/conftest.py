import pytest

from bruxeon.core import KdfParams

# Cheap Argon2 settings so the suite runs in seconds. Production default is 256 MiB.
FAST_KDF = KdfParams(iterations=1, lanes=1, memory_kib=8 * 1024)


@pytest.fixture
def fast_kdf():
    return FAST_KDF
