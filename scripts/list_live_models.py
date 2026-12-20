"""Lists the models your API key can use with the Live API (bidiGenerateContent).
Run: python -m scripts.list_live_models
Then put one of the names (without the 'models/' prefix) into GEMINI_LIVE_MODEL in .env
"""
from app import config

client = config.make_client()
found = False
for model in client.models.list():
    actions = model.supported_actions or []
    if "bidiGenerateContent" in actions:
        found = True
        print(model.name.removeprefix("models/"))
if not found:
    print("No model carried the Live tag (this filter is unreliable). Use: python -m scripts.probe_live_models")
