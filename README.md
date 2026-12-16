# Schneider truck monitor

Checks schneider.com used trucks (newest 100 Freightliners) on a schedule and texts an alert through EZ Texting
for each new listing that is a Freightliner, 72" sleeper (not 48" flat top), under 420,000 miles, and listed as White.

Color comes from the listing's own "Color" spec on its detail page, not from the photo.

Secrets (Settings > Secrets and variables > Actions): `EZTEXTING_USERNAME`, `EZTEXTING_PASSWORD`, `ALERT_PHONE` (11 digits, e.g. 15551234567; comma-separate several).
`seen.json` holds every listing already checked; delete an entry to get re-alerted.
