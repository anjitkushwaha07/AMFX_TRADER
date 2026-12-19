# AMFX TRADER — local prototype
Python 3.10+; no external packages. Windows PowerShell:
```
$env:ADMIN_PASSWORD = 'choose-a-long-unique-password'
$env:EA_SECRET = 'choose-another-long-random-secret'
python server.py
```
Open http://localhost:8000 and http://localhost:8000/admin. Admin settings are JSON; use brand, tagline, about, offer, channel, support, admin, brokers (name/code/url/video), videos (YouTube IDs). Uploads and reviews persist in data/site.db. Back up this file while server is stopped. Never commit data or secrets. EA POST /api.php with action=check or report, account, secret, name, profit (report). Existing EA compatibility not verified. No EA binary included. Upload max 30 MB. Free Render ephemeral filesystem is not durable; production needs persistent storage, rate limiting, stronger authentication, validation and security review. Set HTTPS=1 behind HTTPS. Not production-ready. Customer page retains original design. Refresh customer page after changes.
