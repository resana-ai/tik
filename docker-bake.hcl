# docker buildx bake: every image of the product, multi-arch, with SBOM and provenance.
# Native CI exports each Next image by digest before assigning the joint version tag.
variable "NATIVE_BY_DIGEST" { default = "false" }
variable "TAG" { default = "dev" }
variable "REGISTRY" { default = "ghcr.io/resana-ai/tik" }
variable "MIRROR" { default = "docker.io" }
# the CA of a TLS-intercepting proxy, mounted as the optional build secret `ca` (empty: none)
variable "BUILD_CA_FILE" { default = "deploy/docker/no-ca.pem" }

group "default" { targets = ["api", "checks", "web", "portal"] }

target "_python" {
  dockerfile = "deploy/docker/python.Dockerfile"
  platforms  = ["linux/amd64", "linux/arm64"]
  attest     = ["type=provenance,mode=max", "type=sbom"]
  args       = { MIRROR = MIRROR }
  secret     = ["id=ca,src=${BUILD_CA_FILE}"]
}

target "_next" {
  dockerfile = "deploy/docker/next.Dockerfile"
  platforms  = ["linux/amd64", "linux/arm64"]
  attest     = ["type=provenance,mode=max", "type=sbom"]
  args       = { MIRROR = MIRROR }
  secret     = ["id=ca,src=${BUILD_CA_FILE}"]
}

# tik-api: REST /v1, MCP /mcp/, did:web, the outbox relay, the consumers and the jobs (python -m tik_api[...])
target "api" {
  inherits = ["_python"]
  args     = { APP = "api" }
  tags     = ["${REGISTRY}/api:${TAG}"]
}

# tik-checks: provider adapters, documents, employment and the referee loop (python -m tik_checks)
target "checks" {
  inherits = ["_python"]
  args     = { APP = "checks" }
  tags     = ["${REGISTRY}/checks:${TAG}"]
}

# tik-web: the employer panel, the wallet and the verify pages (tik.resana.ai)
target "web" {
  inherits = ["_next"]
  args     = { APP = "web" }
  tags     = NATIVE_BY_DIGEST == "true" ? [] : ["${REGISTRY}/web:${TAG}"]
}

# tik-portal: consent, details, referee and HR forms (portal.tik.resana.ai)
target "portal" {
  inherits = ["_next"]
  args     = { APP = "portal" }
  tags     = NATIVE_BY_DIGEST == "true" ? [] : ["${REGISTRY}/portal:${TAG}"]
}
