# Post-cutover image prune (1 GB VPS)

Run **only after** `./ops/health.sh` returns HTTP 200 for the new image.

## Keep

- The image digest currently used by the running `api` container
- The last-good rollback tag (contents of `.deploy-previous-tag` / prior `wandr-api:*` digest)

## Safe reclaim

```bash
# List images and note what is running
docker ps --format '{{.Image}} {{.Names}}'
docker images 'wandr-api'

# Remove a specific superseded tag/digest (example — use YOUR old id, not running/last-good)
# docker rmi wandr-api:<old-sha>

# Optional: dangling layers only (does not remove tagged rollback images)
docker image prune -f
```

## Do not

- Prune in the same step as cutover before smoke is green
- `docker image prune -a` while you still need the previous `wandr-api` digest for rollback
- `docker build` on the VPS to “replace” an image
