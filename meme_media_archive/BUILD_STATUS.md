# Build status

The GitHub Actions workflow is configured to run one active acquisition at a time. The latest build reads the corrected script, records missing-licence candidates for manual review, and emits an archive with the actual counts. The 10,000-image figure is a target, not a result until ARCHIVE_STATS.json is produced.
