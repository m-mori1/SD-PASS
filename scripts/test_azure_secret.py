import os
from pathlib import Path

from dotenv import load_dotenv
import msal

BASE_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BASE_DIR / '.env')

CLIENT_ID = os.environ.get("AZURE_CLIENT_ID", "")
TENANT_ID = os.environ.get("AZURE_TENANT_ID", "")
CLIENT_SECRET = os.environ.get("AZURE_CLIENT_SECRET", "")
SCOPES = ["https://graph.microsoft.com/.default"]

if not all([CLIENT_ID, TENANT_ID, CLIENT_SECRET]):
    raise SystemExit("AZURE_* 環境変数が不足しています。")

app = msal.ConfidentialClientApplication(
    CLIENT_ID,
    authority=f"https://login.microsoftonline.com/{TENANT_ID}",
    client_credential=CLIENT_SECRET,
)

result = app.acquire_token_for_client(scopes=SCOPES)
print(result)
