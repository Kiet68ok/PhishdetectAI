# URLNet local integration

This directory is a **local-only** adapter for the supplied URLNet Portable
package. It replaces only independent URL analysis when selected. Email
analysis, including C3-Phish and its URL channel inside an email, is unchanged.

## Artifact handling

Extract the supplied package under `urlnet-service/artifacts/`. That folder is
ignored by Git and must contain `model_manifest.json`, the listed checkpoints,
encoders and preprocessing source. The gateway verifies every manifest hash at
startup. It never downloads models or opens submitted URL destinations.

URLNet's supplied `predict.py` installs an audit hook that blocks sockets. For
that reason it runs in one long-lived local worker subprocess; the FastAPI
gateway does not import it into the HTTP process. The worker loads the selected
model once on CPU.

## Isolated test stack

This is the recommended first run; it uses its own Compose project, PostgreSQL
volume, Redis and port `18020`, leaving the normal local stack on `18000`
unchanged.

```powershell
docker compose -p phishdetect-urlnet-test -f compose.urlnet.test.yaml up -d --build
Invoke-WebRequest http://127.0.0.1:18020/health
Invoke-WebRequest http://127.0.0.1:18020/api/url-engine
```

The test stack selects `URL_PROVIDER=urlnet`. It does not include a second C3
container and must not be used as an email/C3 regression environment.

## Selecting URLNet on the normal local stack

Only after approving a local `18000` restart, start the optional override:

```powershell
docker compose -f compose.yaml -f compose.urlnet.local.yaml up -d --build urlnet app
```

The normal compose file still defaults to `URL_PROVIDER=c3_url`; therefore the
override is reversible. To return the normal local app to C3 URL analysis,
recreate only `app` from `compose.yaml` without the override:

```powershell
docker compose -f compose.yaml up -d --no-deps app
```

Do not use this adapter for a VPS or production deployment without a separate
review of capacity, credentials, reverse-proxy policy and deployment assets.

## Result semantics

The exact supplied URLNet rule is binary: `flagged` is true when raw logit
margin is greater than the saved model threshold. The sigmoid value is retained
only as an explicitly-labelled display scale; it is not a calibrated phishing
probability. An unflagged result is not a guarantee of safety. URLNet has no
TreeSHAP/C3 cascade explanation, so the UI presents its raw margin and original
threshold rather than fabricated feature evidence.
