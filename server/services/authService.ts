import crypto from 'node:crypto';
import type { StockPilotDatabase } from '../db/database.ts';

// Runtime CSPRNG fallback prevents hardcoded JWT secrets if env var is omitted in dev
const RUNTIME_FALLBACK_JWT_SECRET = crypto.randomBytes(32).toString('hex');

const PLACEHOLDER_JWT_SECRETS = new Set([
  'replace_with_a_strong_random_secret_min_32_chars',
  'replace_with_a_random_32_plus_char_secret',
  'replace-with-a-random-secret-at-least-32-characters',
]);

function getJwtSecret(): string {
  const configured = process.env.JWT_SECRET_KEY?.trim();
  if (configured && configured.length >= 16 && !PLACEHOLDER_JWT_SECRETS.has(configured)) {
    return configured;
  }
  return RUNTIME_FALLBACK_JWT_SECRET;
}

export const SESSION_COOKIE_NAME = 'stockpilot_session';
export const CSRF_COOKIE_NAME = 'stockpilot_csrf';
const SESSION_TTL_SECONDS = 24 * 60 * 60;

export function normalizeEmail(raw: string): string {
  return raw.trim().toLowerCase();
}

export function hashPassword(password: string): string {
  const salt = crypto.randomBytes(16).toString('hex');
  const derived = crypto.scryptSync(password, salt, 64).toString('hex');
  return `scrypt$${salt}$${derived}`;
}

export function verifyPassword(password: string, storedHash: string): boolean {
  const parts = storedHash.split('$');
  if (parts.length !== 3 || parts[0] !== 'scrypt') {
    return false;
  }
  const [, salt, expectedHex] = parts;
  const expectedBuf = Buffer.from(expectedHex, 'hex');
  const actualBuf = crypto.scryptSync(password, salt, 64);
  if (expectedBuf.length !== actualBuf.length) {
    return false;
  }
  return crypto.timingSafeEqual(expectedBuf, actualBuf);
}

function base64UrlEncode(input: Buffer | string): string {
  return Buffer.from(input)
    .toString('base64')
    .replace(/\+/g, '-')
    .replace(/\//g, '_')
    .replace(/=+$/, '');
}

function base64UrlDecode(input: string): Buffer {
  const padded = input.replace(/-/g, '+').replace(/_/g, '/') + '==='.slice((input.length + 3) % 4);
  return Buffer.from(padded, 'base64');
}

export interface JwtClaims {
  sub: string;
  email: string;
  jti: string;
  iat: number;
  exp: number;
}

export function signJwt(claims: Omit<JwtClaims, 'iat' | 'exp'>, ttlSeconds = SESSION_TTL_SECONDS): string {
  const iat = Math.floor(Date.now() / 1000);
  const exp = iat + ttlSeconds;
  const fullClaims: JwtClaims = { ...claims, iat, exp };

  const headerSegment = base64UrlEncode(JSON.stringify({ alg: 'HS256', typ: 'JWT' }));
  const payloadSegment = base64UrlEncode(JSON.stringify(fullClaims));
  const signingInput = `${headerSegment}.${payloadSegment}`;
  const sig = crypto.createHmac('sha256', getJwtSecret()).update(signingInput).digest();
  return `${signingInput}.${base64UrlEncode(sig)}`;
}

export function verifyJwt(token: string): JwtClaims | null {
  try {
    const parts = token.split('.');
    if (parts.length !== 3) return null;
    const [headerB64, payloadB64, sigB64] = parts;
    const signingInput = `${headerB64}.${payloadB64}`;
    const expectedSig = crypto.createHmac('sha256', getJwtSecret()).update(signingInput).digest();
    const actualSig = base64UrlDecode(sigB64);

    if (expectedSig.length !== actualSig.length || !crypto.timingSafeEqual(expectedSig, actualSig)) {
      return null;
    }

    const header = JSON.parse(base64UrlDecode(headerB64).toString('utf8')) as { alg?: string };
    if (header.alg !== 'HS256') return null;

    const claims = JSON.parse(base64UrlDecode(payloadB64).toString('utf8')) as JwtClaims;
    const now = Math.floor(Date.now() / 1000);
    if (!claims.sub || !claims.jti || !claims.exp || claims.exp <= now) {
      return null;
    }
    return claims;
  } catch {
    return null;
  }
}

export async function registerLocalUser(
  db: StockPilotDatabase,
  params: { fullName: string; email: string; password: string },
) {
  const normalized = normalizeEmail(params.email);
  const existing = await db.findUserByEmail(normalized);
  if (existing) {
    return { ok: false as const, status: 409, error: 'An account with this email already exists.' };
  }

  const passwordHash = hashPassword(params.password);
  const user = await db.createUser({
    fullName: params.fullName.trim().slice(0, 120),
    normalizedEmail: normalized,
    passwordHash,
    authProvider: 'local',
  });

  const session = await issueSessionForUser(db, user.userId, user.normalizedEmail);
  const profile = await db.getUserProfile(user.userId);
  return { ok: true as const, user, profile: profile!, ...session };
}

export async function loginLocalUser(
  db: StockPilotDatabase,
  params: { email: string; password: string },
) {
  const normalized = normalizeEmail(params.email);
  const user = await db.findUserByEmail(normalized);

  // Constant-style safe error: never reveal whether the email exists
  if (!user || !user.isActive || !verifyPassword(params.password, user.passwordHash)) {
    return { ok: false as const, status: 401, error: 'Invalid email or password.' };
  }

  const session = await issueSessionForUser(db, user.userId, user.normalizedEmail);
  const profile = await db.getUserProfile(user.userId);
  return { ok: true as const, user, profile: profile!, ...session };
}


export async function issueSessionForUser(
  db: StockPilotDatabase,
  userId: string,
  email: string,
): Promise<{ accessToken: string; csrfToken: string; sessionId: string; expiresAt: string }> {
  const sessionId = `ses_${crypto.randomUUID().replace(/-/g, '')}`;
  const expiresAt = new Date(Date.now() + SESSION_TTL_SECONDS * 1000).toISOString();
  await db.createSession({ sessionId, userId, expiresAt });
  const accessToken = signJwt({ sub: userId, email, jti: sessionId }, SESSION_TTL_SECONDS);
  const csrfToken = crypto.randomBytes(24).toString('hex');
  return { accessToken, csrfToken, sessionId, expiresAt };
}

export async function verifySessionToken(
  db: StockPilotDatabase,
  token: string,
): Promise<{ userId: string; email: string; sessionId: string } | null> {
  const claims = verifyJwt(token);
  if (!claims) return null;

  const session = await db.getSession(claims.jti);
  if (!session || session.revokedAt !== null) {
    return null;
  }
  if (Date.parse(session.expiresAt) <= Date.now()) {
    return null;
  }

  const user = await db.findUserById(claims.sub);
  if (!user || !user.isActive) {
    return null;
  }

  return {
    userId: user.userId,
    email: user.normalizedEmail,
    sessionId: session.sessionId,
  };
}
