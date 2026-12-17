
import os

from copy import deepcopy

from .settings import *


DATABASES = deepcopy(DATABASES)

DATABASES["default"]["TEST"] = {
    **DATABASES["default"].get("TEST", {}),
    "NAME": os.environ["YEMNAK_CONCURRENCY_TEST_DB"],
}
