# UWB Vercel path fix

Overwrite web/lib/passive-api.mjs and web/lib/passive-js.mjs. No other files need to change. Keep web/passive_geometry.json, web/weights/js/model.json, web/weights/js/manifest.json and web/vercel.json.

The old code assumes process.cwd() is web/. Vercel runs from /var/task in the reported deployment while the module is under /var/task/web/lib. The new code resolves all three assets relative to import.meta.url and uses literal file URLs to aid file tracing. The existing includeFiles configuration is preserved.

Vercel project: root web, framework Other, output public. Push changes and redeploy; then open /api/track and check ready:true.

Local verification: Node 22.16.0, API info from repository root, web root and unrelated working directory, GET handler with uploaded measured-provenance weights, POST empty observations, two existing PF tests. Model SHA-256 matched the manifest. Actual Vercel deployment and physical measurements were not tested.
