import type { NextFunction, Request, Response } from 'express';
import { getDatabase, type StockPilotDatabase } from '../db/database.ts';
import {
  CSRF_COOKIE_NAME,
  SESSION_COOKIE_NAME,
  verifySessionToken,
} from '../services/authService.ts';

export interface AuthUserContext {
  uid: string;
  email: string;
  sessionId: string;
}

export interface AuthRequest extends Request {
  user?: AuthUserContext;
  authViaCookie?: boolean;
}

function parseCookies(cookieHeader: string | undefined): Record<string, string> {
  if (!cookieHeader) return {};
  const out: Record<string, string> = {};
  for (const part of cookieHeader.split(';')) {
    const idx = part.indexOf('=');
    if (idx <= 0) continue;
    const key = part.slice(0, idx).trim();
    const val = part.slice(idx + 1).trim();
    if (key) {
      try {
        out[key] = decodeURIComponent(val);
      } catch {
        out[key] = val;
      }
    }
  }
  return out;
}

const MUTATING_METHODS = new Set(['POST', 'PUT', 'PATCH', 'DELETE']);

export function createRequireAuth(resolveDb: () => Promise<StockPilotDatabase> = getDatabase) {
  return async (req: AuthRequest, res: Response, next: NextFunction): Promise<void> => {
    const authHeader = req.headers.authorization;
    const cookies = parseCookies(req.headers.cookie);
    let token = '';
    let viaCookie = false;

    if (authHeader && authHeader.startsWith('Bearer ')) {
      token = authHeader.slice('Bearer '.length).trim();
    } else if (cookies[SESSION_COOKIE_NAME]) {
      token = cookies[SESSION_COOKIE_NAME];
      viaCookie = true;
    }

    if (!token) {
      res.status(401).json({ error: 'Unauthorized: Authentication required.' });
      return;
    }

    if (viaCookie && MUTATING_METHODS.has(req.method.toUpperCase())) {
      const csrfCookie = cookies[CSRF_COOKIE_NAME];
      const csrfHeader = req.get('x-csrf-token') ?? '';
      if (!csrfCookie || !csrfHeader || csrfCookie !== csrfHeader) {
        res.status(403).json({ error: 'Forbidden: Missing or invalid CSRF token.' });
        return;
      }
    }

    try {
      const db = await resolveDb();
      const verified = await verifySessionToken(db, token);
      if (!verified) {
        res.status(401).json({ error: 'Unauthorized: Invalid, expired, or revoked session.' });
        return;
      }
      req.user = {
        uid: verified.userId,
        email: verified.email,
        sessionId: verified.sessionId,
      };
      req.authViaCookie = viaCookie;
      next();
    } catch (error) {
      console.error('Auth verification error:', error instanceof Error ? error.message : 'failed');
      res.status(401).json({ error: 'Unauthorized: Session validation failed.' });
    }
  };
}

export const requireAuth = createRequireAuth();

// Lightweight sliding-window rate limiter per user/IP
const rateStore = new Map<string, number[]>();

export function rateLimit(maxRequests: number, windowMs: number) {
  return (req: AuthRequest, res: Response, next: NextFunction): void => {
    const key = `${req.path}:${req.user?.uid ?? req.ip ?? 'anonymous'}`;
    const now = Date.now();
    const history = (rateStore.get(key) ?? []).filter((ts) => now - ts < windowMs);
    if (history.length >= maxRequests) {
      res.status(429).json({
        error: 'Rate limit exceeded. Please wait briefly before retrying.',
      });
      return;
    }
    history.push(now);
    rateStore.set(key, history);
    if (rateStore.size > 500) {
      for (const [k, stamps] of rateStore.entries()) {
        if (stamps.every((ts) => now - ts >= windowMs)) {
          rateStore.delete(k);
        }
      }
    }
    next();
  };
}
