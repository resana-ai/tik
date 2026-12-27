# Tik release image pins

The chart keeps the current tag behavior by default. Each entry in `image.digests` replaces the tag for one repository. The allowed keys match the last path segment of each image produced by `.github/workflows/release.yml`.

`api`, `web`, `portal`, `checks`

The relay and consumer share the API image. The checks worker, portal and web application have separate images.

## Prepare and check a release

1. Verify the registry, release provenance and signatures. Set `image.registry` and `image.repository` in the release values to match the actual publishing repository. The workflow publishes under `ghcr.io/<owner>/<repository>/<image>`.
2. Record the verified manifest or multi-architecture index digest of each image under its own key in `image.digests`. Each value consists of `sha256:` followed by 64 lowercase hexadecimal characters. Keep the reviewed values and chart version together for rollback.
3. Set `image.requireDigests` to `true` in those release values. Run `helm dependency build --skip-refresh` from this directory so Helm picks up this release’s local library chart. Render offline with `helm template tik . --values "$RELEASE_VALUES" --set image.requireDigests=true` and review each workload, migration, scheduled job and smoke test. A missing required image fails the render.

Partial pins are supported when strict mode is off. Unpinned images use `image.tag` or the chart application version. The chart validates references for application images. It cannot check registry availability or establish provenance. The PostgreSQL operator and build images have separate settings.
