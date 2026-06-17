# SignalPay API

Payment authorization and capture API for SignalPay operations.

This service owns payment reads and captures while preserving compatibility with the shared contracts in `nnennandukwe/signalpay-contracts`.

## Service boundaries

- Session tokens are verified through the shared SignalPay contracts client.
- Payment responses follow the OpenAPI contract published by `signalpay-contracts`.
- Capture requests require an `Idempotency-Key` header.
- Capture events preserve the shared payment event shape consumed by settlement workers.
- Deployment uses the shared image publishing workflow output `image_digest`.

## Local validation

```bash
uv run pytest -q
```

## Running locally

```bash
uv run uvicorn signalpay_api.app:app --reload
```
