# Parali Bazaar frontend

Use Node.js 20.19+ or 22.12+.

```sh
npm ci
npm run dev
npm run build
```

The landing page is at `/`, the farmer dashboard at `/farmer`, and the industry dashboard at `/owner`. Configure your production host to serve `index.html` on client-side routes.

## Demo

With no API URL, both dashboards use sample data. Create listings and requirements, send an offer from the industry dashboard, accept it from the farmer dashboard, and complete it from the industry dashboard. Demo records are stored in this browser. Photo assessments use example results and photo files stay in the browser. Impact totals change after completion.

## Connect FastAPI

Set `VITE_API_URL` in `.env.local` to your FastAPI base URL and restart Vite. For a production build, set the variable before building. Configure FastAPI CORS for the frontend origin when they are on separate origins.

`src/api.js` contains the HTTP contract. The architecture document specified routes but omitted exact Pydantic schemas, so confirm request and response fields against FastAPI's OpenAPI schema before deployment. Create responses should return an ID. Matches may be arrays or use a `matches` or `recommendations` wrapper. Photo analysis sends multipart `file`, `harvest_date`, and `storage_conditions`. The listing request carries the resulting `quality_report` and `image_reference`.

For incoming offers across devices, the UI expects `GET /orders?farmer_id=…` or `GET /orders?owner_id=…` returning an array or an `orders` wrapper. This read endpoint is additional to the architecture's documented create and status endpoints. The dashboard caches responses and locally created profiles and listings in the current browser. Cross-device profile and listing restoration needs backend reads for the signed-in user's records. Production authorization and enforcement of order transitions belong on the backend.

The impact endpoint should provide `total_residue_collected` in tonnes, `total_farmer_earnings` in INR, `farmers_connected`, and optional `estimated_emissions_avoided` in tonnes CO₂e plus `assumptions`. The UI displays an unavailable estimate when the API does not supply one.
