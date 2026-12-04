export const PASSWORD_RULES: [string, (p: string) => boolean][] = [
  ["At least 8 characters", (p) => p.length >= 8],
  ["A lowercase letter", (p) => /[a-z]/.test(p)],
  ["An uppercase letter", (p) => /[A-Z]/.test(p)],
  ["A number", (p) => /\d/.test(p)],
  ["A special character (! @ # $ %)", (p) => /[^A-Za-z0-9\s]/.test(p)],
];

export function validatePasswordStrength(password: string): string | undefined {
  if (!PASSWORD_RULES.every(([, ok]) => ok(password))) {
    return "Password does not meet the security requirements below.";
  }
  if (new TextEncoder().encode(password).length > 72) {
    return "Password must be at most 72 bytes long.";
  }
  return undefined;
}
