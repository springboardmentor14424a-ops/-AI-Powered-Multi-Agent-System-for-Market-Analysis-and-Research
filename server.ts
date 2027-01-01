import http from 'node:http';
import https from 'node:https';
import path from 'node:path';
import dotenv from 'dotenv';
import express from 'express';
import { createServer as createViteServer } from 'vite';
import { createApiApp } from './server/app.ts';

dotenv.config();

const PORT = Number(process.env.PORT ?? 3000);
const isProduction = [process.env.APP_ENV, process.env.NODE_ENV]
  .some((value) => ['production', 'prod'].includes((value ?? '').trim().toLowerCase()));
const FASTAPI_URL = process.env.FASTAPI_URL?.trim();

function createFastApiProxyMiddleware(targetOrigin: string): express.RequestHandler {
  return (req, res) => {
    const target = new URL(req.originalUrl, targetOrigin);
    const transport = target.protocol === 'https:' ? https : http;
    const headers: Record<string, string | string[] | undefined> = { ...req.headers };
    delete headers.host;

    const proxyReq = transport.request(
      target,
      {
        method: req.method,
        headers,
      },
      (proxyRes) => {
        res.status(proxyRes.statusCode ?? 502);
        for (const [k, v] of Object.entries(proxyRes.headers)) {
          if (v !== undefined) res.setHeader(k, v);
        }
        proxyRes.pipe(res);
      },
    );

    proxyReq.on('error', (err) => {
      console.error('FastAPI proxy error:', err.message);
      if (!res.headersSent) {
        res.status(502).json({ error: 'Upstream FastAPI backend unavailable.' });
      }
    });

    req.pipe(proxyReq);
  };
}

async function isFastApiReachable(targetOrigin: string): Promise<boolean> {
  try {
    const healthUrl = new URL('/api/v1/health', targetOrigin).toString();
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 1500);
    const resp = await fetch(healthUrl, { signal: controller.signal });
    clearTimeout(timer);
    if (!resp.ok) return false;
    const data = (await resp.json()) as { service?: string };
    return data?.service === 'stockpilot-fastapi';
  } catch {
    return false;
  }
}

async function startServer() {
  let app: express.Express;

  if (isProduction && !FASTAPI_URL) {
    throw new Error(
      'Production requires FASTAPI_URL. The legacy Express API fallback is disabled in production.',
    );
  }

  if (FASTAPI_URL && (await isFastApiReachable(FASTAPI_URL))) {
    app = express();
    app.set('trust proxy', 1);
    app.use('/api', createFastApiProxyMiddleware(FASTAPI_URL));
    console.log(`StockPilot gateway proxying /api/* to FastAPI backend at ${FASTAPI_URL}`);
  } else {
    if (isProduction) {
      throw new Error(
        'Configured FastAPI backend is unreachable or failed its StockPilot health check. Refusing to start the production gateway.',
      );
    }
    if (FASTAPI_URL) {
      console.warn(
        `FASTAPI_URL (${FASTAPI_URL}) did not respond as StockPilot FastAPI; using built-in Express /api/v1 runtime in development.`,
      );
    }
    const built = await createApiApp();
    app = built.app;
  }

  // Mount Vite Dev Middleware or Static Production Build
  if (!isProduction) {
    const vite = await createViteServer({
      server: { middlewareMode: true },
      appType: 'spa',
    });
    app.use(vite.middlewares);
  } else {
    const distDir = path.resolve(process.cwd(), 'dist');
    app.use(express.static(distDir));
    app.get('*', (_req, res) => {
      res.sendFile(path.join(distDir, 'index.html'));
    });
  }

  app.listen(PORT, '0.0.0.0', () => {
    console.log(`StockPilot server listening on http://0.0.0.0:${PORT}`);
  });
}

startServer().catch((err) => {
  console.error('Failed to start StockPilot server:', err);
  process.exit(1);
});
