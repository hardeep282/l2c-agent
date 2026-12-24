"""Runs before every test: no test may ever reach a real LLM, whatever .env says."""
import os

os.environ["LLM_LIVE"] = "0"            # load_dotenv never overwrites a setting that already exists
os.environ["ANTHROPIC_API_KEY"] = ""
