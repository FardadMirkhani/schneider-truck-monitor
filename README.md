# Schneider truck monitor

Checks schneider.com used trucks (newest 100 Freightliners) on a schedule and texts an alert through EZ Texting
for each new listing that is a Freightliner, 72" sleeper (not 48" flat top), under 420,000 miles, and listed as White.

Color comes from the listing's own "Color" spec on its detail page, not from the photo.

Secrets (Settings > Secrets and variables > Actions): `EZ_USER`, `EZ_PASS` (same EZ Texting login as the daily-weather repo), `ALERT_PHONE` (e.g. 5551234567; comma-separate several).
If the EZ Texting API login is locked, it falls back to sending through the EZ Texting website..
`seen.json` holds every listing already checked; delete an entry to get re-alerted.
