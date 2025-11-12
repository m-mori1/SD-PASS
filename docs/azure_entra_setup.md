# Azure Entra Authentication Setup

This guide explains how to connect SD-PASS to Azure Entra ID (formerly Azure AD). It covers both the Azure Portal configuration and the application-side setup so that local development and production environments behave consistently.

---

## 1. Configure Azure Portal

### 1.1 Register the application
1. Sign in to the Azure Portal with an account that has admin rights.
2. Navigate to **Azure Active Directory → App registrations → New registration**.
3. Choose a display name (for example `SD-PASS`). The default account type (single tenant) is fine.
4. Add a redirect URI: choose **Web** and enter `http://localhost:8000/auth/callback`.
5. Click **Register**.

> When preparing production you will add something like `https://<prod-domain>/auth/callback` as an additional redirect URI.

### 1.2 Issue a client secret
1. Open the newly created app → **Certificates & secrets → New client secret**.
2. Describe the secret, set an expiration, and click **Add**.
3. Copy the generated value immediately and store it securely (for example in `.env`). The value cannot be retrieved after you leave the page.

### 1.3 API permissions
The default delegated permission `User.Read` is sufficient for the current implementation. Add further scopes only if extra profile data is required.

### 1.4 Record identifiers
From the **Overview** tab copy:
- **Directory (tenant) ID** → `AZURE_TENANT_ID`
- **Application (client) ID** → `AZURE_CLIENT_ID`

---

## 2. Prepare the Flask application

### 2.1 Install dependencies
Create/activate the virtual environment and install packages from `requirements.txt`:

```powershell
(.venv) PS> pip install -r requirements.txt
```

This file includes `Flask`, `Flask-SQLAlchemy`, `Flask-Migrate`, `SQLAlchemy`, `msal`, `pyodbc`, and `python-dotenv`.

### 2.2 Configure environment variables
Add the following keys to `.env` (production values should live in a secure secret store):

```ini
AZURE_TENANT_ID=<directory (tenant) ID>
AZURE_CLIENT_ID=<application (client) ID>
AZURE_CLIENT_SECRET=<client secret value>
AZURE_REDIRECT_URI=http://localhost:8000/auth/callback
FLASK_SECRET_KEY=<random 32+ character string>
```

For production update `AZURE_REDIRECT_URI` to the public HTTPS URL and set a dedicated `FLASK_SECRET_KEY`.

### 2.3 Run and verify
1. Start the server: `(.venv) PS> python app.py`
2. Browsing to `http://localhost:8000/` now redirects to the Azure sign-in page.
3. After a successful sign-in, `session["user"]` contains `name`, `preferred_username`, and `oid`; the header shows the current user.
4. Visiting `/auth/signout` clears the session and, if `AZURE_TENANT_ID` is set, signs out from Azure as well.

If authentication fails, double-check `.env`, ensure the redirect URI matches the value registered in Azure, and read the Flask error log for details.

---

## 3. Authorization hints

- `session["user"]["oid"]`: Azure AD object ID (useful for linking to system owners or approval routes).
- `session["user"]["email"]` / `preferred_username`: email address for matching with approval masters or department masters.
- To perform group-based authorization, extend `SCOPES` with [`GroupMember.Read.All`, etc.] and call Microsoft Graph (requires admin consent).

---

## 4. Deployment checklist

| Item | Confirmation |
| --- | --- |
| Azure app registration | Production redirect URI registered |
| Client secret | Production secret issued and stored securely (Key Vault, password manager, etc.) |
| Network | Application server can reach Azure login endpoints outbound |
| HTTPS | Production site served over HTTPS and `AZURE_REDIRECT_URI` uses https:// |
| Session key | `FLASK_SECRET_KEY` set to a strong value |

With these steps complete, SD-PASS can use Azure Entra ID for authentication and you can safely expand the workflow (approval features, role checks, group lookups, etc.) on top of this foundation.
