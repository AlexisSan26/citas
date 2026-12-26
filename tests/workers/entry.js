import { onRequest as pagina } from "../../functions/[slug].js";
import { onRequest as manifiesto } from "../../functions/[slug]/manifest.webmanifest.js";

export default {
    async fetch(request, env) {
        // Solo datos sintéticos. Se conserva fetch nativo para probar RequestRedirect.
        const contexto = {
            request,
            params: { slug: "salon" },
            env: { ...env, ASSETS: {
                fetch: async url => {
                    if (String(url.url || url).endsWith("/manifest.webmanifest")) {
                        return Response.json({ name: "Genérico", icons: [] });
                    }
                    return new Response("<html><head><title>Citas</title></head><body></body></html>",
                        { headers: { "Content-Type": "text/html" } });
                }
            } },
            next: () => new Response("estático")
        };
        return new URL(request.url).pathname.endsWith("manifest.webmanifest")
            ? manifiesto(contexto) : pagina(contexto);
    }
};
