# Protect scheduled YouTube uploads
Persist private upload visibility for native schedules so older workers cannot immediately publish them. Verify worker reload and regression coverage without contacting YouTube.

Completed. The API and worker now use private upload visibility. Confirmed worker restart after idle checks and covered the stored row and provider request in isolated PostgreSQL. No live posts modified.
