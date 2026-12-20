# Receipts web

The question page for the Receipts API.

```bash
echo "NEXT_PUBLIC_API_URL=http://localhost:8000" > .env.local
npm install
npm run dev
```

Start the API too, from `../api`: `python3 -m uvicorn main:app --reload`.

On Vercel, set Root Directory to `web` and `NEXT_PUBLIC_API_URL` to the Cloud Run URL. The site's domain must be in `ALLOWED_ORIGINS` in `api/main.py`.
