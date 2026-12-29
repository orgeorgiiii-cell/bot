# UPGEN Telegram Publisher

A protected HTTP service for publishing explicitly approved posts to `@UPGENSchool`.

## Required Railway variables

- `TELEGRAM_BOT_TOKEN` — bot token from BotFather (set only in Railway Variables; never commit it).
- `UPGEN_PUBLISH_SECRET` — a long random secret used by the approved-content sender.
- `TELEGRAM_CHANNEL_ID` — defaults to `@UPGENSchool`.
- `DATABASE_PATH` — optional; use a Railway volume for persistence, e.g. `/app/data/upgen.sqlite3`.

The bot must be an administrator of `@UPGENSchool` with permission to post messages.

## Endpoints

- `GET /` — basic service status.
- `GET /health` — configuration status (does not reveal secret values).
- `POST /publish` — publishes a post only when `approved: true` and the `X-UPGEN-SECRET` header matches `UPGEN_PUBLISH_SECRET`.

Example request:

```json
{
  "post_id": "upgen-welcome-001",
  "text": "Текст утверждённой публикации",
  "approved": true
}
```

The service is idempotent: retrying the same `post_id` and content will not publish a second copy. Reusing the same `post_id` with different text is rejected.

## Important

This is a publisher endpoint, not a content approval interface. The sender must only call `/publish` after approval in the UPGEN ChatGPT workflow. Keep the publish secret private. Never put tokens or secrets in GitHub.
