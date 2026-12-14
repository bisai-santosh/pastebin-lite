
import os
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")
TEST_MODE = os.getenv("TEST_MODE", "0") == "1"
